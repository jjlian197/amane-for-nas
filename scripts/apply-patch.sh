#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
用法: apply-patch.sh [选项] [Amane源码目录]

将 Amane for NAS 宿主补丁 (适配上游 Amane v0.33.0) 应用到指定 Amane 源码目录。

选项:
  --check      仅检查补丁是否可以干净应用，不修改文件
  --reverse    回滚已应用的宿主补丁
  --force      当检测到非 v0.33.0 版本时仍尝试继续
  -h, --help   显示此帮助信息

示例:
  ./scripts/apply-patch.sh /path/to/amane
  ./scripts/apply-patch.sh --check /path/to/amane
  ./scripts/apply-patch.sh --reverse /path/to/amane
EOF
}

MODE="apply"
FORCE=0
TARGET_DIR=""

while (($# > 0)); do
  case "$1" in
    --check)
      if [[ "$MODE" == "reverse" ]]; then
        echo "错误: --check 与 --reverse 不能同时使用" >&2
        exit 2
      fi
      MODE="check"
      shift
      ;;
    --reverse)
      if [[ "$MODE" == "check" ]]; then
        echo "错误: --check 与 --reverse 不能同时使用" >&2
        exit 2
      fi
      MODE="reverse"
      shift
      ;;
    --force)
      FORCE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "未知选项: $1" >&2
      usage >&2
      exit 2
      ;;
    *)
      if [[ -n "$TARGET_DIR" ]]; then
        echo "错误: 只能指定一个 Amane 源码目录" >&2
        exit 2
      fi
      TARGET_DIR="$1"
      shift
      ;;
  esac
done

TARGET_DIR="${TARGET_DIR:-.}"

if ! command -v git >/dev/null 2>&1; then
  echo "错误: 未找到 git 命令，请先安装 Git。" >&2
  exit 1
fi

if [[ ! -d "$TARGET_DIR" ]]; then
  echo "错误: 目标目录不存在: $TARGET_DIR" >&2
  exit 1
fi
TARGET_DIR="$(cd "$TARGET_DIR" && pwd)"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH_CANDIDATES=(
  "$SCRIPT_DIR/../patches/amane-v0.33.0-organize-plugin.patch"
  "$SCRIPT_DIR/patches/amane-v0.33.0-organize-plugin.patch"
  "$SCRIPT_DIR/amane-v0.33.0-organize-plugin.patch"
)

PATCH_FILE=""
for candidate in "${PATCH_CANDIDATES[@]}"; do
  if [[ -f "$candidate" ]]; then
    PATCH_FILE="$(cd "$(dirname "$candidate")" && pwd)/$(basename "$candidate")"
    break
  fi
done

if [[ -z "$PATCH_FILE" ]]; then
  echo "错误: 未找到补丁文件 amane-v0.33.0-organize-plugin.patch" >&2
  exit 1
fi

PYPROJECT="$TARGET_DIR/pyproject.toml"
if [[ ! -f "$PYPROJECT" ]] || ! grep -Eq '^[[:space:]]*name[[:space:]]*=[[:space:]]*"amane"' "$PYPROJECT"; then
  echo "错误: 目标目录不是有效的 Amane 源码目录 (缺少 pyproject.toml 或 name = \"amane\"): $TARGET_DIR" >&2
  exit 1
fi

AMANE_VERSION="$(sed -nE 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' "$PYPROJECT" | head -n 1)"
if [[ "$AMANE_VERSION" != "0.33.0" ]]; then
  if [[ "$FORCE" -ne 1 ]]; then
    echo "错误: 检测到 Amane 版本为 '${AMANE_VERSION:-unknown}'，本补丁目标版本为 '0.33.0'。" >&2
    echo "请先切换到上游 tag v0.33.0 (git checkout v0.33.0)，或若需使用旧版补丁请手动查看 patches/amane-v0.31.0-organize-plugin.patch；如确认强行尝试请加 --force。" >&2
    exit 1
  fi
  echo "警告: 检测到 Amane 版本为 '${AMANE_VERSION:-unknown}'（目标 v0.33.0），已启用 --force 继续执行。" >&2
fi

case "$MODE" in
  check)
    echo "[检查] 目标目录: $TARGET_DIR (Amane ${AMANE_VERSION:-unknown})"
    echo "[检查] 补丁文件: $PATCH_FILE"
    git -C "$TARGET_DIR" apply --check "$PATCH_FILE"
    echo "[成功] 补丁可干净应用到 ${TARGET_DIR}。"
    ;;
  reverse)
    echo "[回滚] 正在从 $TARGET_DIR 回滚补丁..."
    git -C "$TARGET_DIR" apply --reverse --check "$PATCH_FILE"
    git -C "$TARGET_DIR" apply --reverse "$PATCH_FILE"
    echo "[成功] 已回滚补丁。"
    ;;
  apply)
    echo "[应用] 目标目录: $TARGET_DIR (Amane ${AMANE_VERSION:-unknown})"
    echo "[应用] 补丁文件: $PATCH_FILE"
    git -C "$TARGET_DIR" apply --check "$PATCH_FILE"
    git -C "$TARGET_DIR" apply "$PATCH_FILE"
    echo "[成功] 宿主补丁已应用。下一步请重启/构建 Amane 服务与前端，并在「管理 → 插件」上传插件 ZIP。"
    ;;
esac
