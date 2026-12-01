"""本机文件播放源：默认直连；需要时提供兼容转码流。"""

from __future__ import annotations

import asyncio
import atexit
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

try:  # 打包版同样提供这两个入口, 优先用作者 SDK 路径
    from amane.plugin import (  # type: ignore[import-not-found]
        FilePlaybackTarget,
        HlsLocator,
        HlsPlaybackTarget,
        HlsPlaylist,
        PlaybackOffer,
        PlaybackPlugin,
        PlaybackProvider,
        PlaybackQuery,
        PluginContext,
        UpstreamPlaybackTarget,
        SourceCapability,
        SourceDescriptor,
        SubtitleTrack,
    )
except ImportError:  # pragma: no cover
    from amane.plugins.api import (  # type: ignore[no-redef]
        FilePlaybackTarget,
        HlsLocator,
        HlsPlaybackTarget,
        HlsPlaylist,
        PlaybackOffer,
        PlaybackPlugin,
        PlaybackProvider,
        PlaybackQuery,
        PluginContext,
        SubtitleTrack,
        UpstreamPlaybackTarget,
    )
    from amane.plugins.models import (  # type: ignore[no-redef]
        SourceCapability,
        SourceDescriptor,
    )

SOURCE_ID = "nas.local"

CONTENT_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
}

TRANSCODE_EXTENSIONS = frozenset({
    ".mp4", ".m4v", ".webm", ".mkv", ".mov", ".ogv", ".avi",
    ".wmv", ".rmvb", ".rm", ".flv", ".ts", ".m2ts", ".mts",
    ".mpg", ".mpeg",
})
HLS_SEGMENT_SECONDS = 4
IDLE_SECONDS = 30
CACHE_SECONDS = 600
SEGMENT_RE = re.compile(r"^seg(\d{5,7})\.ts$")

SUBTITLE_SUFFIXES = (".srt", ".vtt")

#: 字幕文本编码尝试顺序 (gb18030 是 GBK 超集, 覆盖绝大多数中文外挂字幕).
ENCODING_CANDIDATES = ("utf-8-sig", "utf-8", "gb18030", "big5")

#: ``ABC.chs.srt`` 这类语言标记 → BCP-47 语言码.
LANGUAGE_HINTS: dict[str, str] = {
    "chs": "zh", "sc": "zh", "zh-cn": "zh", "zh-hans": "zh", "cn": "zh", "chi": "zh",
    "cht": "zh", "tc": "zh", "zh-tw": "zh", "zh-hant": "zh",
    "eng": "en", "en": "en",
    "jpn": "ja", "jp": "ja", "ja": "ja",
    "kor": "ko", "ko": "ko",
}

#: 字幕可能所在的子目录名 (大小写不敏感).
SUBTITLE_SUBDIRS = ("subs", "subtitles", "sub")

RESOLVE_TTL_SECONDS = 600.0


class PlaybackSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ffmpeg_path: str = Field(default="", description="FFmpeg 可执行文件的绝对路径。留空时从 PATH 查找。")

    def find_ffmpeg(self) -> str | None:
        if not self.ffmpeg_path.strip():
            return shutil.which("ffmpeg")
        executable = Path(self.ffmpeg_path.strip()).expanduser()
        return str(executable) if executable.is_absolute() and executable.is_file() else None


@dataclass
class TranscodeSession:
    name: str
    source: Path
    directory: Path
    process: subprocess.Popen | None = None
    touched: float = field(default_factory=time.monotonic)
    complete: bool = False
    error: str | None = None


class TranscodeManager:
    def __init__(self, data_dir: Path, ffmpeg: str) -> None:
        self.root = data_dir / "tx"
        self.ffmpeg = ffmpeg
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.sessions: dict[str, TranscodeSession] = {}
        self.active: TranscodeSession | None = None
        self.server: ThreadingHTTPServer | None = None
        self.port = 0
        atexit.register(self.close)
        threading.Thread(target=self._reaper, daemon=True, name="nas-transcode-reaper").start()

    def _ensure_server(self) -> None:
        if self.server is not None:
            return
        manager = self

        class SegmentHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parts = urlsplit(self.path).path.strip("/").split("/")
                if len(parts) != 3 or parts[0] != "tx" or not SEGMENT_RE.fullmatch(parts[2]):
                    self.send_error(404)
                    return
                with manager.lock:
                    session = manager.sessions.get(parts[1])
                    if session is None:
                        self.send_error(404)
                        return
                    session.touched = time.monotonic()
                    path = session.directory / parts[2]
                try:
                    size = path.stat().st_size
                    range_header = self.headers.get("Range")
                    start, end = 0, size - 1
                    if range_header:
                        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
                        if not match or (not match[1] and not match[2]):
                            self.send_error(416)
                            return
                        if match[1]:
                            start = int(match[1])
                            if match[2]:
                                end = min(int(match[2]), end)
                        else:
                            start = max(0, size - int(match[2]))
                        if start >= size or end < start:
                            self.send_error(416)
                            return
                    count = end - start + 1
                    self.send_response(206 if range_header else 200)
                    self.send_header("Content-Type", "video/mp2t")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(count))
                    if range_header:
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.end_headers()
                    with path.open("rb") as source:
                        source.seek(start)
                        while count:
                            chunk = source.read(min(count, 256 * 1024))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            count -= len(chunk)
                except FileNotFoundError:
                    self.send_error(404)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, _format: str, *_args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), SegmentHandler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True, name="nas-transcode-http").start()

    def prepare(self, name: str, source: Path) -> TranscodeSession:
        with self.lock:
            session = self.sessions.get(name)
            if session is not None and session.source == source:
                return session
            if session is not None and session is self.active:
                self._stop(session)
            session = TranscodeSession(name, source, self.root / name)
            self.sessions[name] = session
            return session

    def start(self, name: str, source: Path) -> TranscodeSession:
        with self.lock:
            self._ensure_server()
            session = self.sessions.get(name)
            if session and session.source == source and session.complete and session.directory.exists():
                session.touched = time.monotonic()
                return session
            if session and session.process and session.process.poll() is None:
                session.touched = time.monotonic()
                return session
            if self.active and self.active is not session:
                self._stop(self.active)
            directory = self.root / name
            if directory.exists():
                shutil.rmtree(directory)
            directory.mkdir(parents=True)
            if session is None or session.source != source:
                session = TranscodeSession(name, source, directory)
            else:
                session.complete = False
                session.error = None
                session.touched = time.monotonic()
            self.sessions[name] = session
            self.active = session
            self._launch(session, nvenc=True)
            return session

    def _launch(self, session: TranscodeSession, nvenc: bool) -> None:
        encoder = (["-c:v", "h264_nvenc", "-preset", "p4", "-b:v", "5M", "-maxrate", "7M",
                    "-bufsize", "10M"] if nvenc else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22"])
        command = [
            self.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error",
            "-readrate", "1.1", "-i", str(session.source), "-map", "0:v:0", "-map", "0:a:0?",
            *encoder, "-vf", "scale=w='min(1920,iw)':h=-2", "-force_key_frames",
            f"expr:gte(t,n_forced*{HLS_SEGMENT_SECONDS})",
            *(["-forced-idr", "1"] if nvenc else []),
            "-c:a", "aac", "-b:a", "160k",
            "-ac", "2", "-f", "hls", "-hls_time", str(HLS_SEGMENT_SECONDS),
            "-hls_playlist_type", "event", "-hls_flags", "independent_segments+temp_file",
            "-hls_segment_filename", str(session.directory / "seg%05d.ts"),
            str(session.directory / "index.m3u8"),
        ]
        log = (session.directory / "ffmpeg.log").open("ab")
        try:
            session.process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                               stdout=subprocess.DEVNULL, stderr=log,
                                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        finally:
            log.close()
        threading.Thread(target=self._watch, args=(session, nvenc, session.process),
                         daemon=True, name="nas-transcode-watch").start()

    def _watch(self, session: TranscodeSession, nvenc: bool, process: subprocess.Popen) -> None:
        code = process.wait()
        with self.lock:
            if session.process is not process:
                return
            session.process = None
            if code == 0:
                session.complete = True
                if self.active is session:
                    self.active = None
            elif nvenc and self.active is session:
                for old in session.directory.glob("seg*.ts"):
                    old.unlink(missing_ok=True)
                (session.directory / "index.m3u8").unlink(missing_ok=True)
                self._launch(session, nvenc=False)
            elif self.active is session:
                session.error = f"ffmpeg 退出码 {code}"
                self.active = None

    def _stop(self, session: TranscodeSession) -> None:
        process = session.process
        session.process = None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if self.active is session:
            self.active = None

    def _reaper(self) -> None:
        while True:
            time.sleep(5)
            self._reap_once()

    def _reap_once(self) -> None:
        with self.lock:
            if self.active and time.monotonic() - self.active.touched > IDLE_SECONDS:
                self._stop(self.active)
            for session in self.sessions.values():
                if session is not self.active and time.monotonic() - session.touched > CACHE_SECONDS:
                    if session.directory.exists():
                        shutil.rmtree(session.directory)
                    session.complete = False

    def close(self) -> None:
        with self.lock:
            if self.active:
                self._stop(self.active)
            if self.server:
                self.server.shutdown()
                self.server.server_close()
                self.server = None

    def playlist(self, session: TranscodeSession) -> HlsPlaylist:
        with self.lock:
            if not session.complete and session.process is None and session.error is None:
                self.start(session.name, session.source)
        deadline = time.monotonic() + 90
        path = session.directory / "index.m3u8"
        while time.monotonic() < deadline:
            with self.lock:
                session.touched = time.monotonic()
                error = session.error
                finished = session.complete or (session.process is None and self.active is not session)
            try:
                text = path.read_text(encoding="utf-8")
                if "#EXTINF:" in text:
                    # EVENT 清单会随着转码增长；从开头播放，保留真实分片时长。
                    text = text.replace("#EXTM3U\n", "#EXTM3U\n#EXT-X-START:TIME-OFFSET=0,PRECISE=YES\n", 1)
                    return HlsPlaylist(text=text,
                                       base_url=f"http://127.0.0.1:{self.port}/tx/{session.name}/")
            except FileNotFoundError:
                pass
            if error or finished:
                raise RuntimeError(error or "转码未生成播放清单")
            time.sleep(0.25)
        raise TimeoutError("等待转码清单超时")

    def segment(self, session: TranscodeSession, uri: str) -> UpstreamPlaybackTarget:
        with self.lock:
            if not session.complete and session.process is None and session.error is None:
                self.start(session.name, session.source)
        parsed = urlsplit(uri)
        expected = f"/tx/{session.name}/"
        if parsed.scheme != "http" or parsed.netloc != f"127.0.0.1:{self.port}" or not parsed.path.startswith(expected):
            raise ValueError("无效分片地址")
        filename = parsed.path[len(expected):]
        if not SEGMENT_RE.fullmatch(filename):
            raise ValueError("无效分片名称")
        deadline = time.monotonic() + 60
        path = session.directory / filename
        while time.monotonic() < deadline:
            with self.lock:
                session.touched = time.monotonic()
                error = session.error
                finished = session.complete or (session.process is None and self.active is not session)
            if path.is_file():
                return UpstreamPlaybackTarget(url=uri, content_type="video/mp2t")
            if error or finished:
                raise RuntimeError(error or "转码未生成请求的分片")
            time.sleep(0.25)
        raise TimeoutError("等待转码分片超时")


class TranscodeLocator(HlsLocator):
    def __init__(self, manager: TranscodeManager, session: TranscodeSession) -> None:
        self.manager = manager
        self.session = session

    async def load_playlist(self, query: PlaybackQuery) -> HlsPlaylist:
        return await asyncio.to_thread(self.manager.playlist, self.session)

    async def locate(self, query: PlaybackQuery, uri: str) -> UpstreamPlaybackTarget:
        return await asyncio.to_thread(self.manager.segment, self.session, uri)


def _content_type(path: Path) -> str | None:
    return CONTENT_TYPES.get(path.suffix.casefold())


def _stream_key(file_id: int, transcode: bool = False) -> str:
    """流的标识: 只进路径, 因此用文件 id 而不是文件名."""
    return f"{'tx' if transcode else 'f'}{file_id}"


def _file_by_key(query: PlaybackQuery, key: str | None):
    if key is None:
        return None
    for item in query.files:
        if key in (_stream_key(item.id), _stream_key(item.id, True)):
            return item
    return None


def _first_playable(query: PlaybackQuery):
    return next((item for item in query.files if Path(item.path).suffix.casefold() in TRANSCODE_EXTENSIONS), None)


def _decode_subtitle(raw: bytes) -> str:
    """按候选编码依次解码, 全部失败才退回 utf-8 replace."""
    for enc in ENCODING_CANDIDATES:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _language_of(name: str) -> str | None:
    """从 ``ABC.chs.srt`` 这类文件名里取语言码."""
    parts = name.casefold().split(".")
    for part in reversed(parts[:-1]):  # 去掉最后的 .srt/.vtt
        if part in LANGUAGE_HINTS:
            return LANGUAGE_HINTS[part]
    return None


def _iter_subtitle_candidates(video: Path) -> list[Path]:
    """找出与视频关联的所有字幕文件, 去重后按名称排序."""
    stem = video.stem
    parent = video.parent
    found: dict[str, Path] = {}

    def _add(p: Path) -> None:
        key = str(p).casefold()
        if key not in found and p.is_file():
            found[key] = p

    # 1. 同名字幕: ABC.mp4 -> ABC.srt / ABC.vtt
    for suffix in SUBTITLE_SUFFIXES:
        _add(parent / (stem + suffix))

    # 2. 带语言/分集标记: ABC.chs.srt / ABC.zh-CN.srt / ABC.CD1.srt
    try:
        for candidate in sorted(parent.glob(stem + ".*")):
            if candidate.suffix.casefold() in SUBTITLE_SUFFIXES:
                _add(candidate)
    except OSError:
        pass

    # 3. 字幕子目录
    try:
        children = {c.name.casefold(): c for c in parent.iterdir() if c.is_dir()}
    except OSError:
        children = {}
    for subdir_name in SUBTITLE_SUBDIRS:
        subdir = children.get(subdir_name)
        if subdir is None:
            continue
        for suffix in SUBTITLE_SUFFIXES:
            _add(subdir / (stem + suffix))
        try:
            for candidate in sorted(subdir.glob(stem + ".*")):
                if candidate.suffix.casefold() in SUBTITLE_SUFFIXES:
                    _add(candidate)
        except OSError:
            pass

    return [found[k] for k in sorted(found)]


def _subtitle_tracks(video: Path) -> tuple[SubtitleTrack, ...]:
    tracks: list[SubtitleTrack] = []
    for index, candidate in enumerate(_iter_subtitle_candidates(video)):
        tracks.append(
            SubtitleTrack(
                id=f"s{index}",
                label=candidate.name,
                language=_language_of(candidate.name),
            )
        )
    return tuple(tracks)


def _strip_ass_tags(line: str) -> str:
    """去掉 ``{\\an8}`` 这类 ASS 覆盖标签, 浏览器不认."""
    out: list[str] = []
    depth = 0
    for ch in line:
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth:
                depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _srt_to_vtt(text: str) -> str:
    """把 SRT 转成 WebVTT: 正则化时间戳, 去 BOM, 剥 ASS 标签."""
    body = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for line in body.split("\n"):
        stripped = line.strip()
        if "-->" in stripped:
            before, _, after = stripped.partition("-->")
            # SRT 用逗号作小数分隔, VTT 用点
            left = before.strip().replace(",", ".")
            right = after.strip().replace(",", ".")
            lines.append(f"{left} --> {right}")
        else:
            lines.append(_strip_ass_tags(line))
    return "WEBVTT\n\n" + "\n".join(lines)


class LocalFileProvider(PlaybackProvider):
    """日常播放直接读取已索引文件，兼容流仅在选中时转码。"""

    def __init__(self, context: PluginContext, ffmpeg: str | None) -> None:
        self.data_dir = context.data_dir
        self.ffmpeg = ffmpeg
        self.transcoder: TranscodeManager | None = None

    async def probe(self, query: PlaybackQuery) -> tuple[PlaybackOffer, ...]:
        if not query.files:
            return ()
        offers: list[PlaybackOffer] = []
        for item in query.files:
            path = Path(item.path)
            name = path.name
            if path.suffix.casefold() not in TRANSCODE_EXTENSIONS:
                offers.append(
                    PlaybackOffer(
                        key=_stream_key(item.id),
                        name=name,
                        content_type="application/octet-stream",
                        seekable=False,
                        unavailable="暂不支持此文件格式",
                    )
                )
                continue
            unavailable = None
            if not path.is_file():
                unavailable = "文件不在磁盘上"
            elif item.size is not None and item.size <= 0:
                unavailable = "文件为空"
            subtitles = _subtitle_tracks(path) if unavailable is None else ()
            content_type = _content_type(path)
            if content_type is not None:
                offers.append(PlaybackOffer(key=_stream_key(item.id), name=name,
                                            content_type=content_type, seekable=True,
                                            unavailable=unavailable, subtitles=subtitles))
            offers.append(PlaybackOffer(key=_stream_key(item.id, True),
                                        name=name + " · 兼容播放",
                                        content_type="application/vnd.apple.mpegurl",
                                        seekable=True, unavailable=unavailable or (
                                            "请安装 FFmpeg 或填写其可执行文件路径" if self.ffmpeg is None else None
                                        ),
                                        subtitles=subtitles))
        return tuple(offers)

    async def resolve(self, query: PlaybackQuery) -> FilePlaybackTarget | HlsPlaybackTarget | None:
        selected = _file_by_key(query, query.selected_key) if query.selected_key else _first_playable(query)
        if selected is None:
            return None
        path = Path(selected.path)
        if path.suffix.casefold() not in TRANSCODE_EXTENSIONS:
            return None
        direct_type = _content_type(path)
        key = query.selected_key or _stream_key(selected.id, direct_type is None)
        if key == _stream_key(selected.id) and direct_type is not None:
            return FilePlaybackTarget(path=path, content_type=direct_type,
                                      cache_ttl=RESOLVE_TTL_SECONDS)
        if key != _stream_key(selected.id, True) or self.ffmpeg is None:
            return None
        name = f"{query.metadata_id}_{selected.id}"
        if self.transcoder is None:
            self.transcoder = TranscodeManager(self.data_dir, self.ffmpeg)
        session = self.transcoder.prepare(name, path)
        return HlsPlaybackTarget(locator=TranscodeLocator(self.transcoder, session), cache_ttl=1.0)

    async def subtitle(self, query: PlaybackQuery, track_id: str) -> str | None:
        target = _file_by_key(query, query.selected_key) or _first_playable(query)
        if target is None:
            return None
        if not track_id.startswith("s") or not track_id[1:].isdigit():
            return None
        index = int(track_id[1:])
        candidates = _iter_subtitle_candidates(Path(target.path))
        if index >= len(candidates):
            return None
        candidate = candidates[index]
        raw = candidate.read_bytes()
        text = _decode_subtitle(raw)
        return text if candidate.suffix.casefold() == ".vtt" else _srt_to_vtt(text)


class Plugin(PlaybackPlugin):
    """本机文件播放源插件 (改进版)."""

    config_model = PlaybackSettings

    @classmethod
    def descriptor(cls) -> SourceDescriptor:
        return SourceDescriptor(
            id=SOURCE_ID,
            name="本机文件",
            version="0.3.1",
            api_version="1",
            capabilities=frozenset({SourceCapability.PLAYBACK}),
        )

    def build_playback(self, context: PluginContext, config: PlaybackSettings) -> PlaybackProvider:
        return LocalFileProvider(context, config.find_ffmpeg())
