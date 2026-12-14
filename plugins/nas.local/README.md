# 映流 · Amane 播放插件

插件 ID 为 `nas.local`。它从 Amane 已索引的媒体文件提供直连或 HLS 兼容播放，也能加载视频旁边的 SRT、WebVTT 字幕。

## 安装

1. 在 Amane（推荐基于 v0.33.0 并已应用宿主补丁，或兼容 v0.31.0+）的「管理 → 插件」上传 `amane-nas-playback-0.3.2.zip`（可从 Release 下载或运行 `./scripts/build-release.sh` 生成）。
2. 将 NAS 共享挂载到 Amane 进程可读的位置，并把该目录添加到媒体库。
3. 如需兼容播放，在运行 Amane 的系统上安装 FFmpeg。插件默认从 `PATH` 查找，也可在插件设置的 `ffmpeg_path` 填写 FFmpeg 可执行文件的绝对路径。
4. 打开已入库影片，在播放源中选择「映流」。若浏览器无法直接播放，可选「兼容播放」。

MP4、M4V 和 WebM 提供直连候选。MKV 等其他受支持容器使用兼容流。兼容流在选中后才启动 FFmpeg，输出 H.264/AAC，并在 NVENC 转码失败时回退到 CPU 编码。没有 FFmpeg 时，支持的文件仍可尝试直连。

0.3.2 将播放源更名为「映流」。沿用原有插件 ID 和 FFmpeg 设置。
