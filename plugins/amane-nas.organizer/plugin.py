from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import ClassVar, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from amane.plugin import (
    ActorImagePushPlugin,
    ActorImagePushStatus,
    ActorSubscriptionSettings,
    NasResourceCatalog,
    OrganizeDestination,
    OrganizePlugin,
    OrganizeQuery,
    SourceCapability,
    SourceDescriptor,
)

from .sukebei import SukebeiReleaseSource
from .zvideo import push_portrait


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    library_id: int | None = Field(default=None, gt=0, description="下载区媒体库 ID")
    archive_dir: str = Field(default="", description="NAS 归档目录的绝对路径")
    group: str = Field(default="", description="归档目录下的分组名称")
    automatic_move_allowed: bool = Field(
        default=False, description="下载区仅接收已完成且不再由下载器或做种任务管理的文件时启用"
    )
    media_target: Literal["generic", "zvideo", "jellyfin"] = Field(default="generic", description="媒体服务器")
    zvideo_db: str = Field(default="", description="极影视数据库绝对路径")
    zvideo_static_root: str = Field(default="", description="极影视 zvideo_static 目录绝对路径")
    zvideo_url: str = Field(default="", description="Amane 可访问的极影视 HTTP 地址")
    downloader: Literal["transmission", "qbittorrent", "watch_folder"] = Field(
        default="transmission", description="演员订阅下载入口"
    )
    transmission_rpc_url: str = Field(
        default="", description="Transmission RPC 完整地址，例如 http://nas:9091/transmission/rpc"
    )
    transmission_download_dir: str = Field(
        default="", description="Transmission 所见的演员订阅专用下载目录，与 Amane 下载区媒体库根目录映射到同一位置"
    )
    transmission_username: str = Field(default="", description="Transmission RPC 用户名")
    transmission_password: SecretStr = Field(default=SecretStr(""), description="Transmission RPC 密码")
    qbittorrent_url: str = Field(default="", description="qBittorrent WebUI 基础地址，例如 http://nas:8080")
    qbittorrent_download_dir: str = Field(default="", description="qBittorrent 所见的专用下载目录绝对路径")
    qbittorrent_username: str = Field(default="", description="qBittorrent WebUI 用户名")
    qbittorrent_password: SecretStr = Field(default=SecretStr(""), description="qBittorrent WebUI 密码")
    torrent_watch_dir: str = Field(default="", description="供下载器监控 .torrent 的目录，用 Amane 所见的绝对路径")
    subscription_library_id: int | None = Field(
        default=None, gt=0, description="演员订阅专用媒体库 ID；留空则使用下载区媒体库"
    )
    subscription_max_gib: int = Field(default=30, gt=0, le=1024, description="演员订阅单个种子的容量上限（GiB）")

    @model_validator(mode="after")
    def validate_location(self) -> Settings:
        if (self.library_id is None) != (not self.archive_dir):
            raise ValueError("下载区媒体库与归档目录须同时配置")
        if self.archive_dir and not Path(self.archive_dir).is_absolute():
            raise ValueError("归档目录须使用绝对路径")
        if self.group and (self.group != safe_component(self.group) or self.group.startswith(".")):
            raise ValueError("分组须为单个有效目录名")
        endpoint, remote_dir = self._rpc_location()
        if endpoint or remote_dir:
            url = urlsplit(endpoint)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
            ):
                raise ValueError("下载器须使用不含凭据、查询参数或锚点的 HTTP(S) 地址")
            if not any(path(remote_dir).is_absolute() for path in (PurePosixPath, PureWindowsPath)):
                raise ValueError("下载器所见的下载目录须使用绝对路径")
        watch_dir = self.torrent_watch_dir if self.downloader == "watch_folder" else ""
        if watch_dir and not Path(watch_dir).is_absolute():
            raise ValueError("种子监控目录须使用 Amane 所见的绝对路径")
        if endpoint or watch_dir:
            if self.library_id is None:
                raise ValueError("演员订阅须配置 NAS 归档目录和下载区媒体库")
            if self.subscription_library_id in (None, self.library_id) and self.automatic_move_allowed:
                raise ValueError("共享下载区启用演员订阅时须关闭自动移动")
        zvideo = (self.zvideo_db, self.zvideo_static_root, self.zvideo_url)
        if self.media_target == "zvideo" and any(zvideo):
            if not all(zvideo):
                raise ValueError("极影视头像推送需要数据库、静态目录和 HTTP 地址")
            if not Path(self.zvideo_db).is_absolute() or not Path(self.zvideo_static_root).is_absolute():
                raise ValueError("极影视数据库和静态目录须使用绝对路径")
            url = urlsplit(self.zvideo_url)
            if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
                raise ValueError("极影视地址须使用不含凭据的 HTTP 或 HTTPS URL")
        return self

    def _rpc_location(self) -> tuple[str, str]:
        if self.downloader == "transmission":
            return self.transmission_rpc_url, self.transmission_download_dir
        if self.downloader == "qbittorrent":
            return self.qbittorrent_url, self.qbittorrent_download_dir
        return "", ""


def safe_component(text: str) -> str:
    return " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text).split()).strip(" .")


class Plugin(OrganizePlugin, ActorImagePushPlugin):
    config_model: ClassVar[type[BaseModel]] = Settings

    def __init__(self) -> None:
        self.release_source = SukebeiReleaseSource()

    @classmethod
    def descriptor(cls) -> SourceDescriptor:
        return SourceDescriptor(
            id="amane-nas.organizer",
            name="Amane for NAS",
            version="0.8.0",
            capabilities=frozenset({SourceCapability.ORGANIZE, SourceCapability.ACTOR_IMAGE_PUSH}),
        )

    def actor_subscription_settings(self, config: BaseModel) -> ActorSubscriptionSettings | None:
        if not isinstance(config, Settings) or config.library_id is None:
            return None
        endpoint, remote_dir = config._rpc_location()
        watch_dir = (
            Path(config.torrent_watch_dir) if config.downloader == "watch_folder" and config.torrent_watch_dir else None
        )
        if not endpoint and watch_dir is None:
            return None
        username, password = (
            (config.qbittorrent_username, config.qbittorrent_password)
            if config.downloader == "qbittorrent"
            else (config.transmission_username, config.transmission_password)
        )
        return ActorSubscriptionSettings(
            library_id=config.subscription_library_id or config.library_id,
            rpc_url=endpoint,
            download_dir=remote_dir,
            username=username,
            password=password,
            max_bytes=config.subscription_max_gib * 1024**3,
            source=self.release_source,
            downloader=config.downloader,
            watch_dir=watch_dir,
        )

    def nas_resource_catalog(self, config: BaseModel) -> NasResourceCatalog | None:
        if not isinstance(config, Settings):
            return None
        return NasResourceCatalog(self.release_source, Path(config.archive_dir) if config.archive_dir else None)

    def video_destination(self, query: OrganizeQuery, config: BaseModel) -> OrganizeDestination | None:
        if not isinstance(config, Settings):
            raise TypeError("整理插件配置类型无效")
        subscription = self.actor_subscription_settings(config)
        is_subscription_library = subscription is not None and subscription.library_id == query.library_id
        if config.library_id != query.library_id and not is_subscription_library:
            return None
        archive = Path(config.archive_dir).resolve()
        source_root = query.library_root.resolve()
        if not archive.is_dir() or archive.is_relative_to(source_root) or source_root.is_relative_to(archive):
            raise ValueError("NAS 归档目录须存在, 且须与下载区媒体库互不包含")
        number = safe_component(query.number)
        title = re.sub(rf"^{re.escape(query.number)}(?:\s+|$)", "", query.title.strip(), flags=re.IGNORECASE)
        title = safe_component(title).encode("utf-8")[:150].decode("utf-8", "ignore").rstrip(" .")
        if not number or not title:
            raise ValueError("聚合元数据缺少番号或标题")
        directory = f"{number} {title}"
        stem = directory if config.media_target == "jellyfin" else number
        if query.part is not None:
            stem += f"-cd{query.part}"
        return OrganizeDestination(
            archive / config.group / directory / (stem + query.source.suffix),
            named_artwork=config.media_target == "zvideo",
            automatic_move_allowed=config.automatic_move_allowed and not is_subscription_library,
        )

    def actor_image_push_enabled(self, config: BaseModel) -> bool:
        return isinstance(config, Settings) and config.media_target == "zvideo"

    def push_actor_image(
        self, names: tuple[str, ...], image: bytes, config: BaseModel, *, force: bool
    ) -> ActorImagePushStatus:
        if not isinstance(config, Settings) or not self.actor_image_push_enabled(config) or not config.zvideo_db:
            raise ValueError("极影视头像推送未配置")
        return push_portrait(
            names, image, Path(config.zvideo_db), Path(config.zvideo_static_root), config.zvideo_url, force=force
        )
