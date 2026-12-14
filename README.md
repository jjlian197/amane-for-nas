# Amane for NAS

用于 NAS 媒体归档的 Amane 插件，支持演员订阅、线上作品、查缺集、资源检索和下载完成后整理。

[下载 0.9.0 分发包（适配 Amane v0.33.0）](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.9.0)

分发包包含可上传的插件 ZIP、基于上游最新公开版 Amane `v0.33.0` 的宿主补丁、跨平台可执行应用脚本（`apply-patch.sh` / `apply-patch.ps1`）及安装说明。需要先给上游 Amane `v0.33.0` 源码应用宿主补丁，再在 Amane 的「管理 → 插件」上传插件 ZIP。

下载入口支持 Transmission RPC、qBittorrent Web API 和带完成回执的种子监控目录。

宿主补丁基于上游 Amane（`sqzw-x/amane`）。上游 GPL-3.0 许可证随 Release 附件提供。

## 快速应用补丁与打包

```bash
# 1. 拉取上游 Amane v0.33.0 源码
git clone --branch v0.33.0 https://github.com/sqzw-x/amane.git

# 2. 一键应用宿主补丁（macOS / Linux）
./scripts/apply-patch.sh /path/to/amane

# Windows PowerShell:
# .\scripts\apply-patch.ps1 C:\path\to\amane

# 3. 本地打包可上传插件 ZIP 与完整分发包（产物输出到 dist/）
./scripts/build-release.sh
```

支持 `--check` 预检与 `--reverse` 回滚。随后按上游 Amane 文档重新构建/启动后端与前端，并在「管理 → 插件」上传 `amane-nas-organizer-0.9.0.zip` 与 `amane-nas-playback-0.3.2.zip`。

## Amane for NAS 0.9.0 源码

- [整理插件源码与配置说明](plugins/amane-nas.organizer/)（`amane-nas.organizer` v0.9.0）
- [Amane v0.33.0 宿主补丁](patches/amane-v0.33.0-organize-plugin.patch)（当前推荐，适配公开版 v0.33.0）
- [跨平台补丁脚本与 Release 打包脚本](scripts/)
- [旧版 Amane v0.31.0 宿主补丁（兼容归档）](patches/amane-v0.31.0-organize-plugin.patch)
- [上游 Amane GPL-3.0 许可证](licenses/amane-upstream-GPL-3.0.txt)

这些文件和 [v0.9.0 分发包](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.9.0) 对应。补丁包含宿主侧的下载器适配、订阅任务和前端改动。

## 映流 · 本机与 NAS 播放

[插件源码与安装说明](plugins/nas.local/) · [下载映流 0.3.2](https://github.com/jjlian197/amane-for-nas/releases/tag/v0.9.0) · [历史独立版 0.3.2](https://github.com/jjlian197/amane-for-nas/releases/tag/playback-v0.3.2)

插件 ID 为 nas.local，支持已入库视频直连、FFmpeg HLS 兼容播放和外挂字幕。
