#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
用法: build-release.sh [输出目录]

打包可上传的 Amane 插件 ZIP 与完整分发包：
  - amane-nas-organizer-0.9.0.zip
  - amane-nas-playback-0.3.2.zip
  - amane-for-nas-0.9.0-distribution.zip

默认输出目录为仓库根目录下的 dist/。
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if ! command -v zip >/dev/null 2>&1; then
  echo "错误: 未找到 zip 命令。" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_DIR="${1:-$REPO_ROOT/dist}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

ORGANIZER_VERSION="0.9.0"
PLAYBACK_VERSION="0.3.2"

ORGANIZER_ZIP="$OUT_DIR/amane-nas-organizer-${ORGANIZER_VERSION}.zip"
PLAYBACK_ZIP="$OUT_DIR/amane-nas-playback-${PLAYBACK_VERSION}.zip"
DIST_ZIP="$OUT_DIR/amane-for-nas-${ORGANIZER_VERSION}-distribution.zip"

STAGE_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$STAGE_DIR"
}
trap cleanup EXIT

# 1. 打包整理插件 ZIP (根目录仅含单个顶层目录 amane-nas.organizer/)
mkdir -p "$STAGE_DIR/organizer/amane-nas.organizer"
cp \
  "$REPO_ROOT/plugins/amane-nas.organizer/plugin.py" \
  "$REPO_ROOT/plugins/amane-nas.organizer/sukebei.py" \
  "$REPO_ROOT/plugins/amane-nas.organizer/zvideo.py" \
  "$REPO_ROOT/plugins/amane-nas.organizer/README.md" \
  "$STAGE_DIR/organizer/amane-nas.organizer/"

rm -f "$ORGANIZER_ZIP"
(cd "$STAGE_DIR/organizer" && zip -qr "$ORGANIZER_ZIP" "amane-nas.organizer")

# 2. 打包映流本机/NAS 播放插件 ZIP (根目录仅含单个顶层目录 nas.local/)
mkdir -p "$STAGE_DIR/playback/nas.local"
cp \
  "$REPO_ROOT/plugins/nas.local/plugin.py" \
  "$REPO_ROOT/plugins/nas.local/README.md" \
  "$STAGE_DIR/playback/nas.local/"

rm -f "$PLAYBACK_ZIP"
(cd "$STAGE_DIR/playback" && zip -qr "$PLAYBACK_ZIP" "nas.local")

# 3. 打包完整分发包 (包含双插件 ZIP、v0.33.0 宿主补丁、跨平台应用脚本、说明与许可证)
BUNDLE_ROOT="$STAGE_DIR/dist/amane-for-nas-${ORGANIZER_VERSION}"
mkdir -p "$BUNDLE_ROOT/patches" "$BUNDLE_ROOT/scripts" "$BUNDLE_ROOT/licenses"
cp "$ORGANIZER_ZIP" "$BUNDLE_ROOT/"
cp "$PLAYBACK_ZIP" "$BUNDLE_ROOT/"
cp "$REPO_ROOT/patches/amane-v0.33.0-organize-plugin.patch" "$BUNDLE_ROOT/patches/"
cp "$REPO_ROOT/scripts/apply-patch.sh" "$REPO_ROOT/scripts/apply-patch.ps1" "$BUNDLE_ROOT/scripts/"
chmod +x "$BUNDLE_ROOT/scripts/apply-patch.sh"
cp "$REPO_ROOT/README.md" "$BUNDLE_ROOT/"
cp "$REPO_ROOT/licenses/amane-upstream-GPL-3.0.txt" "$BUNDLE_ROOT/licenses/"

rm -f "$DIST_ZIP"
(cd "$STAGE_DIR/dist" && zip -qr "$DIST_ZIP" "amane-for-nas-${ORGANIZER_VERSION}")

echo "已生成分发产物:"
ls -lh "$ORGANIZER_ZIP" "$PLAYBACK_ZIP" "$DIST_ZIP"
if command -v shasum >/dev/null 2>&1; then
  echo ""
  echo "SHA-256:"
  shasum -a 256 "$ORGANIZER_ZIP" "$PLAYBACK_ZIP" "$DIST_ZIP"
elif command -v sha256sum >/dev/null 2>&1; then
  echo ""
  echo "SHA-256:"
  sha256sum "$ORGANIZER_ZIP" "$PLAYBACK_ZIP" "$DIST_ZIP"
fi
