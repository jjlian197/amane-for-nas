# Amane 本机与 NAS 文件播放

插件 ID 为 `nas.local`。它从 Amane 已索引的媒体文件提供直连或 HLS 兼容播放，也能加载视频旁边的 SRT、WebVTT 字幕。

## 安装

1. 在 Amane v0.31.0 的「管理 → 插件」上传 `amane-nas-playback-0.3.1.zip`。
2. 将 NAS 共享挂载到 Amane 进程可读的位置，并把该目录添加到媒体库。
3. 如需兼容播放，在运行 Amane 的系统上安装 FFmpeg。插件默认从 `PATH` 查找，也可在插件设置的 `ffmpeg_path` 填写 FFmpeg 可执行文件的绝对路径。
4. 打开已入库影片，在播放源中选择「本机文件」。若浏览器无法直接播放，可选「兼容播放」。

MP4、M4V 和 WebM 提供直连候选。MKV 等其他受支持容器使用兼容流。兼容流在选中后才启动 FFmpeg，输出 H.264/AAC，并在 NVENC 转码失败时回退到 CPU 编码。没有 FFmpeg 时，支持的文件仍可尝试直连。

此发布版基于已使用的 0.3.0 插件。0.3.1 将 FFmpeg 的位置改为可配置，并使用原来的插件 ID。
