# Amane for NAS

用于 NAS 媒体归档的 Amane 插件，支持演员订阅、线上作品、查缺集、资源检索和下载完成后整理。

[下载 0.8.0 分发包](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.8.0)

分发包包含插件 ZIP、宿主补丁及安装说明。需要先给 Amane v0.31.0 源码应用宿主补丁，再在 Amane 的「管理 → 插件」上传插件 ZIP。

下载入口支持 Transmission RPC、qBittorrent Web API 和带完成回执的种子监控目录。

宿主补丁基于上游 Amane。上游 GPL-3.0 许可证随 Release 附件提供。

## Amane for NAS 0.8.0 源码

- [整理插件源码与配置说明](plugins/amane-nas.organizer/)
- [Amane v0.31.0 宿主补丁](patches/amane-v0.31.0-organize-plugin.patch)
- [上游 Amane GPL-3.0 许可证](licenses/amane-upstream-GPL-3.0.txt)

这些文件和 [v0.8.0 分发包](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.8.0) 对应。补丁包含宿主侧的下载器适配、订阅任务和前端改动。

## 映流 · 本机与 NAS 播放

[插件源码与安装说明](plugins/nas.local/) · [下载映流 0.3.2](https://github.com/jjlian197/amane-for-nas/releases/tag/playback-v0.3.2)

插件 ID 为 nas.local，支持已入库视频直连、FFmpeg HLS 兼容播放和外挂字幕。
