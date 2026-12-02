import hashlib
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen

from PIL import Image

from amane.plugin import ActorImagePushStatus


def _daily_backup(db_path: Path) -> None:
    prefix = f"{db_path.name}.amane-nas.autobak-"
    backup = db_path.with_name(prefix + datetime.now(UTC).strftime("%Y%m%d"))
    if backup.is_file():
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as output:
            if output.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("极影视头像数据库备份校验失败")
        return
    with TemporaryDirectory(dir=db_path.parent) as directory:
        staging = Path(directory) / backup.name
        with (
            closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(staging)) as output,
        ):
            source.backup(output)
            if output.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("极影视头像数据库备份校验失败")
        staging.replace(backup)
    backups = sorted(
        path for path in db_path.parent.glob(prefix + "*") if re.fullmatch(re.escape(prefix) + r"\d{8}", path.name)
    )
    for expired in backups[:-3]:
        expired.unlink()


def _jpeg(image: bytes) -> bytes:
    with Image.open(BytesIO(image)) as decoded, BytesIO() as output:
        if decoded.format == "JPEG" and decoded.mode == "RGB":
            decoded.verify()
            return image
        decoded.convert("RGB").save(output, "JPEG", quality=92)
        return output.getvalue()


def push_portrait(
    names: tuple[str, ...], image: bytes, db_path: Path, cache: Path, base_url: str, *, force: bool
) -> ActorImagePushStatus:
    db_path = db_path.resolve(strict=True)
    cache = cache.resolve(strict=True)
    if not db_path.is_file() or not cache.is_dir():
        raise ValueError("极影视数据库或静态目录不可用")
    try:
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=rw", uri=True, timeout=15)) as database, database:
            database.execute("BEGIN IMMEDIATE")
            parameters = ",".join("?" for _ in names)
            rows = database.execute(
                f"SELECT DISTINCT person_id, profile_path FROM zvideo_person WHERE name IN ({parameters})", names
            ).fetchall()
            if not rows:
                return ActorImagePushStatus.NOT_FOUND
            if len(rows) > 1:
                raise ValueError("极影视中存在多个同名人物，需确认身份")
            actor_id, current = rows[0]
            data = _jpeg(image)
            digest = hashlib.md5(data, usedforsecurity=False).hexdigest()
            relative = f"profile/{digest[:2]}/{digest}.jpg"
            url_path = f"/zvideo_static/{relative}"
            if current:
                managed = re.fullmatch(r"/zvideo_static/(profile/[0-9a-f]{2}/[0-9a-f]{32}\.jpg)", current)
                if current == url_path and (cache / relative).is_file():
                    return ActorImagePushStatus.SKIPPED
                if not force and (managed is None or (cache / managed[1]).is_file()):
                    return ActorImagePushStatus.SKIPPED
            _daily_backup(db_path)
            destination = (cache / relative).resolve()
            if not destination.is_relative_to(cache):
                raise ValueError("头像路径超出极影视静态目录")
            created = not destination.exists()
            if created:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=destination.parent) as directory:
                    staging = Path(directory) / destination.name
                    staging.write_bytes(data)
                    staging.chmod(0o644)
                    staging.replace(destination)
            elif destination.read_bytes() != data:
                raise ValueError("极影视缓存包含不同的同名头像")
            try:
                endpoint = urlsplit(base_url)
                prefix = endpoint.path.rstrip("/").removesuffix("/emby")
                static_url = urlunsplit((endpoint.scheme, endpoint.netloc, prefix + url_path, "", ""))
                with urlopen(static_url, timeout=5) as response:
                    if response.status != 200 or not response.headers.get_content_type().startswith("image/"):
                        raise ValueError("极影视未返回可读的头像")
                database.execute(
                    "UPDATE zvideo_person SET profile_path=?, updated_at=strftime('%s','now') WHERE person_id=?",
                    (url_path, actor_id),
                )
                database.commit()
            except OSError, ValueError, sqlite3.Error:
                if created:
                    destination.unlink(missing_ok=True)
                raise
    except sqlite3.Error as exc:
        raise ValueError("极影视数据库不可写或表结构不兼容") from exc
    return ActorImagePushStatus.UPDATED
