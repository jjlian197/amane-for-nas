"""Release discovery from the search page described in AV-REPRO-SOP."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urlencode

from aiolimiter import AsyncLimiter

from amane.plugin import (
    ActorReleaseCandidate,
    ActorReleaseSource,
    NasResourceItem,
    NasResourceSearch,
    RequestError,
    WebClient,
)

_ORIGIN = "https://sukebei.nyaa.si"
_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
)
_CODE = re.compile(r"([A-Z]{2,6})-0*(\d{2,5})")
_ARCHIVE_CODE = re.compile(r"^([A-Z]{2,6})[-_ ]?(\d{1,8})(?![A-Z0-9])")
_ROW = re.compile(r'<tr class="(?:default|success|danger)">(.*?)</tr>', re.DOTALL)
_ENTRY = re.compile(r'href="/view/(\d+)"[^>]*title="([^"]*)"')
_STATS = re.compile(
    r'<td class="text-center">(\d+)</td>\s*<td class="text-center">\d+</td>\s*'
    r'<td class="text-center">\d+</td>'
)
_SIZE = re.compile(r'<td class="text-center">(\d+(?:\.\d+)?) ([KMGT]iB)</td>')
_TIMESTAMP = re.compile(r'data-timestamp="(\d{1,10})"')
_DOWNLOAD = re.compile(r'href="/download/(\d+)\.torrent"')
_MAGNET = re.compile(r'href="(magnet:\?xt=urn:btih:(?:[0-9a-fA-F]{40}|[A-Z2-7]{32})(?:&[^"]*)?)"')
_MAX_SEARCH_BYTES = 4 * 1024**2


@dataclass(frozen=True, slots=True)
class _Row:
    item: NasResourceItem
    candidate: ActorReleaseCandidate | None
    torrent_url: str | None


def _parse(body: str) -> list[_Row]:
    rows = []
    for html in _ROW.findall(body):
        entry = _ENTRY.search(html)
        if entry is None:
            continue
        title = unescape(entry[2])
        code = _CODE.search(title.upper())
        ts = _TIMESTAMP.search(html)
        published_at = datetime.fromtimestamp(int(ts[1]), UTC) if ts is not None else None
        candidate = None
        if code is not None:
            prefix, digits = code.groups()
            candidate = ActorReleaseCandidate(f"{prefix}-{digits.zfill(3)}", prefix, int(digits), title, published_at)
        size = _SIZE.search(html)
        size_bytes = int(float(size[1]) * 1024 ** ("KMGT".index(size[2][0]) + 1)) if size else None
        stats = _STATS.search(html)
        download = _DOWNLOAD.search(html)
        magnet = _MAGNET.search(html)
        rows.append(
            _Row(
                NasResourceItem(
                    id=entry[1],
                    title=title,
                    number=candidate.number if candidate else None,
                    size_bytes=size_bytes,
                    seeders=int(stats[1]) if stats else 0,
                    published_at=published_at,
                    source_url=f"{_ORIGIN}/view/{entry[1]}",
                    magnet=unescape(magnet[1]) if magnet else None,
                ),
                candidate,
                f"{_ORIGIN}/download/{entry[1]}.torrent" if download and download[1] == entry[1] else None,
            )
        )
    return rows


def _rank(row: _Row) -> tuple[int, int]:
    return (-(row.item.seeders or 0), row.item.size_bytes if row.item.size_bytes is not None else 2**63 - 1)


class SukebeiReleaseSource(ActorReleaseSource, NasResourceSearch):
    def __init__(self) -> None:
        self._limiter = AsyncLimiter(1, 1)

    async def _search(self, web: WebClient, query: str, page: int = 1) -> list[_Row]:
        params = urlencode({"f": 0, "c": "0_0", "q": query, "s": "seeders", "o": "desc", "p": page})
        url = f"{_ORIGIN}/?{params}"
        for attempt in range(3):
            await self._limiter.acquire()
            try:
                response = await web.request(
                    "GET",
                    url,
                    headers={"User-Agent": _USER_AGENT},
                    allow_redirects=False,
                    max_attempts=1,
                    timeout=15,
                    stream=True,
                )
                body = bytearray()
                try:
                    async for chunk in response.aiter_content():
                        if len(body) + len(chunk) > _MAX_SEARCH_BYTES:
                            raise RequestError(url, "检索响应超过大小限制")
                        body.extend(chunk)
                finally:
                    await web._close(response)
                if len(body) < 500 or not (b"torrent-list" in body or b"No results found" in body):
                    raise RequestError(url, "检索未返回有效的搜索页")
                return _parse(body.decode("utf-8", errors="replace"))
            except RequestError:
                if attempt == 2:
                    raise
                await asyncio.sleep(2)
        return []

    async def search_actor(self, web: WebClient, name: str) -> list[ActorReleaseCandidate]:
        matches = [
            row.candidate
            for row in await self._search(web, name)
            if row.candidate is not None and name in row.item.title
        ]
        if not matches:
            raise ValueError("检索结果没有标题含该演员姓名的有效番号")
        return matches

    async def find_torrent(self, web: WebClient, number: str, max_bytes: int) -> str | None:
        for row in await self._versions(web, number):
            if row.torrent_url and (row.item.size_bytes is None or row.item.size_bytes <= max_bytes):
                return row.torrent_url
        return None

    def normalize_number(self, text: str) -> str | None:
        match = _ARCHIVE_CODE.match(text.strip().upper())
        return f"{match[1]}-{int(match[2]):03d}" if match else None

    async def _versions(self, web: WebClient, number: str) -> list[_Row]:
        number = self.normalize_number(number) or ""
        if not number:
            raise ValueError("请输入有效的番号，例如 ABC-123")
        return sorted((row for row in await self._search(web, number) if row.item.number == number), key=_rank)

    async def lookup(self, web: WebClient, number: str) -> list[NasResourceItem]:
        return [row.item for row in await self._versions(web, number)]

    async def actor_works(self, web: WebClient, name: str) -> list[NasResourceItem]:
        works: dict[str, _Row] = {}
        for page in (1, 2):
            for row in await self._search(web, name, page):
                number = row.item.number
                if number and name in row.item.title and (number not in works or _rank(row) < _rank(works[number])):
                    works[number] = row
        earliest = datetime.min.replace(tzinfo=UTC)
        return sorted(
            (row.item for row in works.values()), key=lambda item: item.published_at or earliest, reverse=True
        )

    async def theme(self, web: WebClient, query: str) -> list[NasResourceItem]:
        terms = list(dict.fromkeys(term.strip() for term in re.split(r"[,，、\n]", query) if term.strip()))
        if not 1 <= len(terms) <= 5:
            raise ValueError("请输入 1 到 5 个日文关键词")
        matches: dict[str, NasResourceItem] = {}
        for term in terms:
            for row in await self._search(web, term):
                if term in row.item.title:
                    matches.setdefault(row.item.id, row.item)
        return sorted(
            matches.values(),
            key=lambda item: (-(item.seeders or 0), item.published_at or datetime.min.replace(tzinfo=UTC)),
        )
