# Amane for NAS

用于 NAS 媒体归档的 Amane 插件，支持演员订阅、线上作品、查缺集、资源检索和下载完成后整理。

[下载 0.8.0 分发包](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.8.0)

分发包包含插件 ZIP、宿主补丁及安装说明。需要先给 Amane v0.31.0 源码应用宿主补丁，再在 Amane 的「管理 → 插件」上传插件 ZIP。

下载入口支持 Transmission RPC、qBittorrent Web API 和带完成回执的种子监控目录。

宿主补丁基于上游 Amane。上游 GPL-3.0 许可证随 Release 附件提供。

## 本机与 NAS 文件播放插件

[插件源码与安装说明](plugins/nas.local/) · [下载播放插件 0.3.1](https://github.com/jjlian197/amane-for-nas/releases/tag/playback-v0.3.1)

插件 ID 为 nas.local，支持已入库视频直连、FFmpeg HLS 兼容播放和外挂字幕。
