#!/usr/bin/env bash
# 打包飞牛 fnOS 的 .fpk（本地调试用 --nosign；上架需按官方应用签名流程签名）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FNPACK_BIN="${FNPACK_BIN:-fnpack}"
if ! [ -x "$FNPACK_BIN" ] && command -v fnpack >/dev/null 2>&1; then
  FNPACK_BIN="$(command -v fnpack)"
fi

echo "== 同步 app/ → fnos/app/"
rm -rf "$ROOT/fnos/app"
mkdir -p "$ROOT/fnos/app"
cp -R "$ROOT/app/." "$ROOT/fnos/app/"
find "$ROOT/fnos/cmd" -type f -exec chmod +x {} +

cd "$ROOT/fnos"
if [ "${FNPACK_SIGN:-0}" = "1" ]; then
  echo "== fnpack build（签名）"
  "$FNPACK_BIN" build "$@"
else
  echo "== fnpack build --nosign（本地调试）"
  "$FNPACK_BIN" build --nosign "$@"
fi

echo "== 产物"
ls -lh "$ROOT/fnos"/*.fpk
