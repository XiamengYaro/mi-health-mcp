#!/bin/bash
# 公共变量与函数（fnOS 生命周期脚本共用）
APP_DIR="${TRIM_APPDEST}"
DATA_DIR="${TRIM_PKGVAR}"
ETC_DIR="${TRIM_PKGETC}"
LOG_FILE="${DATA_DIR}/app.log"
PID_FILE="${DATA_DIR}/app.pid"
VENV="${DATA_DIR}/venv"
VENV_MCP="${DATA_DIR}/venv-mcp"
PORT="${TRIM_SERVICE_PORT:-47631}"
SETTINGS="${ETC_DIR}/mihealthmcp.settings"

log_msg() { echo "$(date '+%Y-%m-%d %H:%M:%S') - $1" >> "$LOG_FILE"; }

# 把向导变量持久化（空值忽略）
save_settings() {
    mkdir -p "$ETC_DIR" 2>/dev/null
    local tok="${mi_token:-}" mirror="${mi_pip_mirror:-}"
    [ -z "$tok$mirror" ] && return 0
    {
        printf 'MI_TOKEN=%q\n' "$tok"
        printf 'PIP_MIRROR=%q\n' "$mirror"
    } > "$SETTINGS"
    chmod 600 "$SETTINGS" 2>/dev/null
}

# 读取持久化设置 / 向导变量（向导变量优先）
load_settings() {
    if [ -f "$SETTINGS" ]; then
        # shellcheck disable=SC1090
        . "$SETTINGS"
        export PIP_MIRROR="${PIP_MIRROR:-tsinghua}"
        [ -n "$MI_TOKEN" ] && export MI_SYNC_TOKEN="$MI_TOKEN"
    else
        export PIP_MIRROR="${mi_pip_mirror:-tsinghua}"
        [ -n "${mi_token:-}" ] && export MI_SYNC_TOKEN="$mi_token"
    fi
    [ -n "${mi_token:-}" ] && export MI_SYNC_TOKEN="$mi_token"
    [ -n "${mi_pip_mirror:-}" ] && export PIP_MIRROR="$mi_pip_mirror"
    return 0
}

# 依次尝试：所选源 → 清华 → 阿里云 → 官方
pip_install() {
    local chosen="$1"; shift
    local candidates=()
    case "$chosen" in
        aliyun) candidates=("https://mirrors.aliyun.com/pypi/simple" "https://pypi.tuna.tsinghua.edu.cn/simple" "https://pypi.org/simple") ;;
        official) candidates=("https://pypi.org/simple" "https://pypi.tuna.tsinghua.edu.cn/simple" "https://mirrors.aliyun.com/pypi/simple") ;;
        *) candidates=("https://pypi.tuna.tsinghua.edu.cn/simple" "https://mirrors.aliyun.com/pypi/simple" "https://pypi.org/simple") ;;
    esac
    local idx
    for idx in "${candidates[@]}"; do
        log_msg "pip install ($idx): $*"
        if "$@" -i "$idx" --timeout 60 --retries 2 >> "$LOG_FILE" 2>&1; then
            return 0
        fi
    done
    return 1
}

ensure_deps() {
    if [ -x "$VENV/bin/python" ] && [ -f "$DATA_DIR/.deps_ok" ] \
       && [ -x "$VENV_MCP/bin/python" ] && [ -f "$DATA_DIR/.deps_mcp_ok" ]; then
        return 0
    fi
    log_msg "installing python deps (mirror=${PIP_MIRROR:-tsinghua})..."
    if [ ! -x "$VENV/bin/python" ]; then
        python3 -m venv "$VENV" >> "$LOG_FILE" 2>&1 || return 1
    fi
    pip_install "${PIP_MIRROR:-tsinghua}" "$VENV/bin/pip" install -q -r "$APP_DIR/requirements.txt" || return 1
    touch "$DATA_DIR/.deps_ok"
    if [ ! -x "$VENV_MCP/bin/python" ]; then
        python3 -m venv "$VENV_MCP" >> "$LOG_FILE" 2>&1 || return 1
    fi
    pip_install "${PIP_MIRROR:-tsinghua}" "$VENV_MCP/bin/pip" install -q -r "$APP_DIR/requirements-mcp.txt" || return 1
    touch "$DATA_DIR/.deps_mcp_ok"
    return 0
}
