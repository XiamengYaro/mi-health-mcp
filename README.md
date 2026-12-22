<div align="center">

# mi-health-mcp

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&labelColor=444444)
![MCP](https://img.shields.io/badge/MCP-1.28.1-6B4FBB?style=for-the-badge&labelColor=444444)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&labelColor=444444)
![fnOS](https://img.shields.io/badge/fnOS-fpk-FF612E?style=for-the-badge&labelColor=444444)
![License](https://img.shields.io/badge/license-MIT-444444?style=for-the-badge) <br />

[快速开始](#快速开始) |
[扫码登录与面板](#扫码登录与-web-面板) |
[工具总览](#工具总览) |
[架构](#架构) |
[飞牛-fnos](#飞牛-fnos-安装) |
[常见问题](#常见问题)

[开源许可](LICENSE)

</div>

> GitHub：[XiamengYaro/mi-health-mcp](https://github.com/XiamengYaro/mi-health-mcp) · Gitea 镜像：[git.xmcraft.cn/Xiameng/mi-health-mcp](https://git.xmcraft.cn/Xiameng/mi-health-mcp)

![控制台预览](panel_preview.png)

> 商店用 1920×1080 截图见 [docs/screenshots](docs/screenshots/)（概览 / 扫码登录 / 数据 / 同步 / 接入 MCP / 设置）。

**mi-health-mcp** 把**小米运动健康（Mi Fitness）**的个人数据打包成一个自托管的服务：**扫码登录小米账号 → 同步到本地 SQLite → 通过 MCP 工具交给 Hermes Agent / 任何 MCP 客户端**，同时自带 **Web 控制台**、**Docker 镜像**和**飞牛 fnOS 安装包**。

> **使用说明与免责声明**：本项目面向**本人自用**的个人健康数据。数据和会话只保存在你自己的机器上（`MI_SYNC_TOKEN` / `.mifit/session.json` 即账号级凭据），请勿暴露公网，也不要用于他人数据。

## 支持平台与环境

| 组件 | 版本 | 支持情况 | 说明 |
|---|---|---|---|
| 运行环境 | Python **3.12+** | ✓ 完整支持 | 服务与 MCP 各用一个 venv（依赖冲突见「常见问题」） |
| 数据源 | 小米运动健康账号 | ✓ 必需 | 通过 `mifit` 协议库直连小米云，扫码登录 |
| Hermes Agent | 任意支持 MCP 的版本 | ✓ 完整支持 | 需装 `[mcp]` extra，见「常见问题」 |
| **Docker** | 任意 compose v2 | ✓ 完整支持 | `docker compose up -d --build` |
| **飞牛 fnOS** | **≥ 1.1.3100**（需 python312 运行时） | ✓ 完整支持 | 原生应用，打包为 `.fpk`；桌面入口走**统一网关**（仅管理员），端口给 MCP/API |
| 其他 MCP 客户端 | 任意 stdio MCP 客户端 | △ 可选 | Claude Desktop / Cursor 等标准 stdio 接入 |

**✓ 完整支持**：核心功能依赖，按「快速开始」部署。

**△ 可选**：缺少时对应功能不可用，其余功能不受影响。

## 这是什么

**mi-health-mcp** 是给**你自己**的健康数据做的一套**本地数据底座 + MCP 工具**。数据从手环/体脂秤 → 小米云 → 你的 NAS，之后归你：

```
手环 / 体脂秤 ──蓝牙──► 小米运动健康 ──► 小米云
                                          │  扫码登录（mifit 协议）
                                          ▼
                              sync.py（Web 面板 + JSON API + 同步）
                                 │                    │
                                 ▼                    ▼
                            SQLite /data            MCP 工具（stdio）
                                                 Hermes / Claude / Cursor
```

### 为什么是一个服务 + 一个 MCP

- **登录态和数据库集中在一处**：扫码一次，Web 面板、MCP、API 共用同一份会话；多个客户端不用重复登录
- **MCP 只做薄封装**：`mcp_server.py` 只把 HTTP API 转成工具，换客户端不用改数据层
- **不暴露公网**：Web 面板与 API 都在局域网；MCP 走 stdio，令牌只在本机
- **防幻觉规则写进工具描述**：没记食物不许编缺口、单日体重波动是水分、睡眠超 12h 要提醒合并统计

---

## 快速开始

### 方式 A：Docker（推荐）

```bash
git clone https://github.com/XiamengYaro/mi-health-mcp.git
cd mi-health-mcp
docker compose up -d --build
```

打开 `http://<NAS的IP>:47631/` → 点「生成二维码」→ 用**已登录小米账号的「米家」App** 扫码并在手机上确认 → 看到「已登录」后点「全量同步」。

- 数据在 `./data`（SQLite + 小米会话），备份这一层即可
- 可选：在 `.env` 写 `MI_SYNC_TOKEN=一串随机字符` 开启接口令牌（默认局域网免令牌）
- MCP 接入：
  ```bash
  docker exec -i mi-health-mcp /opt/venv-mcp/bin/python /app/mcp_server.py
  ```

### 方式 B：飞牛 fnOS 安装包（.fpk）

```bash
# 在开发机打本地调试包（--nosign，不能上架）
FNPACK_BIN=/path/to/fnpack bash scripts/build_fpk.sh
# 产物：fnos/mihealthmcp.fpk
```

在飞牛「应用中心 → 手动安装」上传 `mihealthmcp.fpk`。安装后桌面出现「小米健康 MCP」图标，打开即是控制台；首次启动会自动创建 Python venv 并安装依赖（需能访问 pip 源）。

详见下方[飞牛 fnOS 安装](#飞牛-fnos-安装)。

### 方式 C：本地直接跑

```bash
cd mi-health-mcp
python3.12 -m venv venv && ./venv/bin/pip install -r app/requirements.txt
python3.12 -m venv venv-mcp && ./venv-mcp/bin/pip install -r app/requirements-mcp.txt

MI_SYNC_DB=./data/mi.db ./venv/bin/python app/sync.py serve --host 127.0.0.1 --port 47631
# 浏览器打开 http://127.0.0.1:47631/
```

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `MI_SYNC_DB` | `app/data/mi.db` | SQLite 路径 |
| `MI_SYNC_TOKEN` | 空 | 接口令牌；空 = 局域网免令牌。**首次安装不用填**：面板可一键生成并记住；已设置时在「设置」里可显示/复制 |
| `HOME` | 当前用户 | 小米会话存 `$HOME/.mifit/session.json` |
| `MI_AI_BASE` / `MI_AI_KEY` / `MI_AI_MODEL` / `MI_AI_VISION_MODEL` | 空 | OpenAI 兼容端点：AI 周报 / 估热量 / 拍照识别（可选） |
| `MI_SYNC_BASE` | `http://127.0.0.1:47631` | MCP 服务端访问 API 的地址 |
| `MI_SYNC_INTERVAL_MIN` | `20` | 内置定时同步间隔（分钟）；`0` 关闭。fnOS / Docker 不再需要外部 timer |
| `MI_SYNC_TOKEN` 等 | — | 也可写在 `MI_SYNC_DB` 同目录的 `.env`，服务启动时自动加载 |

### 接入 Hermes Agent

Hermes 原生支持 MCP（需先给它装 `mcp==1.28.1` extra）：

```bash
export PATH=$HOME/.hermes/hermes-agent/venv/bin:$PATH
hermes mcp add mi-health \
  --command /path/to/venv-mcp/bin/python \
  --args /path/to/app/mcp_server.py \
  --connect-timeout 30
```

> `hermes mcp add` 会先连服务器列出工具，再**交互式**问"启用哪些"——非交互时喂 `y`：
> `printf "y\n" | hermes mcp add mi-health ...`

验证：

```bash
hermes mcp list
hermes mcp test mi-health
hermes -z "用 mi-health 工具查我今天的步数和静息心率"
```

改配置后：新会话自动生效；gateway 里可发 `/reload-mcp`，或重启 `hermes-gateway`。

**其他 MCP 客户端**（Claude Desktop 等）按标准 stdio 配一份即可：

```json
{
  "mcpServers": {
    "mi-health": {
      "command": "/path/to/venv-mcp/bin/python",
      "args": ["/path/to/app/mcp_server.py"],
      "env": { "MI_SYNC_BASE": "http://127.0.0.1:47631", "MI_SYNC_TOKEN": "你的令牌" }
    }
  }
}
```

---

## 扫码登录与 Web 面板

> 界面参考 [wyydl](https://github.com/XiamengYaro/wyydl) 的暗色侧边栏风格重做：左侧导航（概览 / 扫码登录 / 数据 / 同步 / 接入 MCP / 设置）+ 顶部状态条。

打开 `http://<host>:47631/`（`/panel` 同）即是控制台：

| 区块 | 能做什么 |
|---|---|
| **扫码登录** | 点「生成二维码」→ 用**已登录小米账号的「米家」App** 扫码并在手机上确认（同样已登录该账号的小米账号 App / 系统扫一扫也可以）→ 状态变「已登录」。<br>⚠️ **必须用已登录该小米账号的米家**；小米运动健康 App 的「扫一扫」不识别此码；**不提供链接登录**；二维码约 2 分钟过期，**自动换新码**，不用手点 |
| **今日概览** | 步数 / 活动 / 摄入 / 缺口 / 睡眠 / 体重（与 MCP `health_today` 同源） |
| **同步** | 「全量同步」（含心率日汇总、压力、体重、运动，约 10s）与「热域同步」（约 4s）；下方列出每个数据域条数与最后同步时间 |
| **接入 MCP** | 一键复制现成的 `mcpServers` 配置（含当前地址与令牌）与工具清单 |
| **设置** | 访问令牌管理：显示 / 复制 / 随机生成 / 清除（写入数据目录 `.env`，热生效） |

- 页面本身是**静态壳**，不含数据；有令牌时在页面顶部输入一次（存浏览器 `localStorage`），之后自动带上
- 另外还保留了数据**看板**：`/dashboard`（心跳曲线、睡眠阶段时间线、7 天步数；同样需要令牌）

### 相关接口

```bash
POST /api/login/start     # 开始扫码登录（返回 state / login_url / qr_image）
GET  /api/login/status    # 轮询：starting → waiting → ok / failed / idle
GET  /api/login/qr        # 代理小米二维码图片（仅 account.xiaomi.com）
POST /api/login/cancel    # 取消
GET  /api/status          # 登录状态、上次同步、各域条数、AI 是否配置
GET  /api/ping            # 存活检查（免令牌；带 requires_token 标记）
```

> 登录会在后台启动 `sync.py login` 子进程；二维码过期后自动重启一次（直到成功或取消）。

---

## 工具总览

> 11 个 MCP 工具：**只读 8 个，写入仅 2 个**（`log_meal` / `log_weight`），另有一个摄入明细查询。

### 给 Agent（只读）

| 工具 | 说明 |
|---|---|
| `health_today()` | 今日完整快照：步数/距离、活动+静息卡路里、今日摄入、睡眠、心率血氧压力、体重、今日运动；并推导 `tdee_kcal`、`deficit_kcal`、`safe_max_deficit_kcal` |
| `health_days(days)` | 最近 N 天逐日汇总：步数、活动卡路里、摄入、睡眠、心率与静息心率、压力、体重。days 取 1–90 |
| `health_weights(days)` | 体重历史（日期 + kg + BMI），按时间升序 |
| `health_workouts(days=0, limit=100)` | 运动记录：中文类型映射、时长、距离、平均/最大心率、消耗。`days=0` 全部历史，`limit` 默认 100（最大 500） |
| `health_sleep(days)` | 睡眠时长与分期；>12 小时会标注"云端可能合并多段睡眠" |
| `health_insight(days, question)` | AI 周报 / 追问（由服务端调模型） |
| `health_sync()` | 触发一次小米云增量同步（约 3–5 秒），问"现在最新"前先调它 |
| `food_estimate(text)` | 按文字估算一餐热量（模型 + 本地食物表兜底） |

### 给 Agent（写入）

| 工具 | 说明 |
|---|---|
| `log_meal(text, kcal?)` | 记一餐并写入今日摄入；不填 kcal 自动估算 |
| `log_weight(kg, date?)` | 记一次体重（默认今天，同一天覆盖） |
| `intake_list(date?)` | 某天摄入明细（默认今天）：每条 kcal + 名称 + 来源 |

### 写进工具描述里的规则

| 规则 | 为什么 |
|---|---|
| 没记食物时 `intake.kcal=0`，**不许编造能量缺口** | 减脂 App 最容易骗人的地方 |
| 单日体重波动是水分，看 7 日均值 | 避免 Agent 对一天的涨跌大惊小怪 |
| 睡眠 >12h 要提醒"云端可能合并了小睡" | 服务端统计口径问题，不是抓取错误 |
| 未映射的运动代码标注 `运动#N（未映射）` | 不假装知道那是什么运动 |
| `health_today` 的 `derived` 明确给出安全上限（0.25×TDEE） | 缺口过大要提醒，而不是"越瘦越快" |

---

## 架构

```
mi-health-mcp/
├── app/                     # 运行时（服务 + MCP），Docker 与 fnOS 共用
│   ├── sync.py              # Web 面板 + JSON API + 小米云同步 + 扫码登录管理
│   ├── panel.py             # Web 控制台页面
│   ├── dashboard.py         # 数据看板（/dashboard）
│   ├── food_ai.py           # 文字/照片估热量（提示词移植自 Chopstats, MIT）
│   ├── mcp_server.py        # MCP 工具（stdio，FastMCP 1.x）
│   ├── requirements.txt     # mifit==0.4.0（服务）
│   ├── requirements-mcp.txt # mcp==1.28.1（MCP 服务端）
│   └── ui/                  # fnOS 桌面入口（config + 图标）
├── fnos/                    # fpk 打包根目录
│   ├── manifest             # appname/version/platform/install_dep_apps=python312…
│   ├── config/privilege     # run-as=package，专用用户 mihealthmcp
│   ├── config/resource      # 数据共享声明（本应用不占共享目录）
│   ├── cmd/                 # 9 个生命周期脚本（install/upgrade/uninstall/config + main）
│   ├── wizard/              # 安装向导（无字段）
│   ├── ICON.PNG / ICON_256.PNG
│   └── app/                 # 由 scripts/build_fpk.sh 从 app/ 复制
├── Dockerfile
├── docker-compose.yml
├── scripts/build_fpk.sh
└── README.md
```

> Docker 镜像里服务用系统 Python（`mifit` 会带 mcp 2.x），MCP 服务端单独装在 `/opt/venv-mcp`（mcp 1.28.1）——两者不能装进同一个环境，见 FAQ。

---

## 飞牛 fnOS 安装

按照[飞牛应用开放平台官方文档](https://developer.fnnas.com/docs/guide/)（应用框架 / Manifest / 环境变量 / 应用入口 / fnpack）实现，**原生应用**（不依赖 Docker 镜像仓库）。

### 包结构（按官方规范）

| 文件 | 作用 |
|---|---|
| `manifest` | `appname=mihealthmcp` · `version=1.0.0` · `platform=all` · `install_dep_apps=python312` · `service_port=47631` · `ctl_stop=true` · `os_min_version=1.1.3100` |
| `config/privilege` | `run-as: package`，专用用户 `mihealthmcp` |
| `config/resource` | 声明 `data-share`（本应用不占用共享目录，数据写在应用自己的 `var` 目录） |
| `app/ui/config` | 桌面入口：`type: iframe`、`protocol: http`、`port: 47631`、`url: /`、`allUsers: true` |
| `cmd/*`（9 个） | 安装前/后、升级前/后、卸载前/后、配置前/后 + `main`（start/stop/status） |
| `app/` | 运行文件（`sync.py` 等），打包时复制 |

### 生命周期脚本 `cmd/main`

- **start**：用 fnOS 的 `python312` 运行时在 `${TRIM_PKGVAR}/venv` 建虚拟环境，安装 `mifit`（服务）与 `${TRIM_PKGVAR}/venv-mcp` 里的 `mcp==1.28.1`（MCP）；随后启动
  `sync.py serve --host 0.0.0.0 --port ${TRIM_SERVICE_PORT}`，数据写到 `${TRIM_PKGVAR}/mi.db`，会话写到 `${TRIM_PKGVAR}/.mifit`（`HOME` 指向应用数据目录）
- **stop**：按 `${TRIM_PKGVAR}/app.pid` 先 TERM 再 KILL
- **status**：进程在 → `exit 0`；不在 → `exit 3`
- 首次启动需要联网装 pip 依赖；失败会把提示写到 `${TRIM_TEMP_LOGFILE}`（应用中心可见）

> 环境变量使用 `TRIM_APPDEST` / `TRIM_PKGVAR` / `TRIM_PKGETC` / `TRIM_SERVICE_PORT` / `TRIM_SYS_TIMEZONE`，不硬编码 `/var/apps/...`。

### 构建与安装

```bash
# 1) 下载官方 fnpack（macOS Apple Silicon 示例）
curl -LO https://static2.fnnas.com/fnpack/fnpack-1.3.4-darwin-arm64
chmod +x fnpack-1.3.4-darwin-arm64 && mv fnpack-1.3.4-darwin-arm64 fnpack

# 2) 打包（本地调试，--nosign）
FNPACK_BIN=$(pwd)/fnpack bash scripts/build_fpk.sh
# → fnos/mihealthmcp.fpk

# 3) 飞牛：应用中心 → 手动安装 → 上传 fpk
#    安装后桌面出现「小米健康 MCP」→ 打开即控制台 → 扫码登录 → 全量同步
```

上架需按官方[应用签名](https://developer.fnnas.com/docs/quick-started/app-signing/)申请开发者证书，使用 `fnpack build --key ... --cert ...` 签名；`--nosign` 包只能本机调试。

### 端口与令牌

- 服务监听 `0.0.0.0:47631`（manifest `service_port=47631`，启动前 fnOS 会检查端口占用）
- **安装向导**（`wizard/install` / `wizard/config`）：可填「访问令牌（可选，留空=免令牌）」与「Python 依赖镜像源」（清华 / 阿里云 / 官方，安装时自动回退）
- **首次安装的令牌**：默认不设令牌，打开面板即可用；需要保护时在面板「设置 → 随机生成并启用」，浏览器会记住，同时写入 `${TRIM_PKGVAR}/.env`，重启后仍生效（MCP 端填同一个值）
- 默认**局域网免令牌**；在应用设置里给 `MI_SYNC_TOKEN` 设一个值后，面板顶部输入一次令牌即可（接口同时接受 `X-Auth-Token` 请求头 / `?token=`）
- MCP 在飞牛上：`MI_SYNC_BASE=http://127.0.0.1:47631`（如果 Hermes 跑在同一台飞牛），`mcp_server.py` 用 `${TRIM_PKGVAR}/venv-mcp/bin/python` 跑

---

## 常见问题

<details>
<summary><b>飞牛安装后提示「端口被占用，无法启用」？</b></summary>

同一台机器上已经有一份手动部署的 `mi-sync`（例如旧的 systemd 服务）占着 47631。
二选一：停掉旧服务（`systemctl --user disable --now mi-sync.service` 等），或给 fpk 换端口：
改 `manifest` 的 `service_port` 与 `app/ui/config` 的 `port` 后重新打包。
如果你把旧数据迁到 fnOS 应用数据目录（`/vol6/@appdata/mihealthmcp/`：`mi.db`、`.mifit/session.json`、`.env`），
应用会直接沿用原来的登录和数据。
</details>

<details>
<summary><b>飞牛安装后应用起不来 / 一直「安装依赖」？</b></summary>

看 `${TRIM_PKGVAR}/app.log`（通常是 `pip` 访问不到源）。可在 `cmd/main` 里设置 `MI_PIP_INDEX_URL` 换镜像；首次启动需要能访问 PyPI（或清华源）。
另外 `manifest` 里 `install_dep_apps=python312` 依赖 fnOS 的 python312 运行时，系统版本需 ≥ `1.1.3100`。
</details>

<details>
<summary><b>扫码登录该用什么扫？</b></summary>

登录二维码是小米账号的二维码登录会话（`longPolling/login`）。**必须使用已登录你的小米账号的「米家」App 扫码**（同样已登录该账号的小米账号 App / 系统扫一扫也可以），然后在手机页面点确认。
- 「小米运动健康」App 的扫一扫不识别这种账号登录码；
- 未登录小米账号的扫码工具会跳到登录页或失败；
- **不提供链接登录**：在 PC / 未登录小米账号的浏览器打开登录链接会提示「非法请求 / 登录验证失败」，属小米风控限制，因此面板不再提供该入口。
</details>

<details>
<summary><b>扫码后没反应 / 二维码过期？</b></summary>

二维码约 2 分钟有效；页面会自动换新码（后台 `_login_pump` 检测到进程退出且无会话时重试）。若一直不成功，看服务日志：`journalctl --user -u mi-sync`（裸机）或 `${TRIM_PKGVAR}/app.log`（飞牛）。
登录成功标志是 `~/.mifit/session.json`（飞牛为 `${TRIM_PKGVAR}/.mifit/session.json`）出现。
</details>

<details>
<summary><b>某个域（心率日汇总 / 压力 / 体重）一直没新数据？</b></summary>

定时同步如果只跑"热域"（`sync --only hot`），其他域不更新；不是小米云的问题。
判断方法：看 `/api/status` 里各域 `last` 时间戳。面板上点「全量同步」即可回填；定时任务也应为全量。
</details>

<details>
<summary><b>Hermes 报 `requires the 'mcp' Python SDK`？</b></summary>

Hermes 的 `[mcp]` extra 没装。给它补上：

```bash
pip3 install --target ~/.hermes/hermes-agent/venv/lib/python3.11/site-packages \
  mcp==1.28.1 starlette==1.3.1
```

（版本按 Hermes 的 pyproject 锁定；装完重启 gateway 或发 `/reload-mcp`。）
</details>

<details>
<summary><b>`No module named 'mcp.server.fastmcp'`？</b></summary>

你用的是 mcp 2.x —— 它把 `FastMCP` 改名成了 `MCPServer`。本仓库的 MCP 服务端面向 1.x，
请单独用 venv 安装 `mcp==1.28.1`（`app/requirements-mcp.txt`）。服务端（`sync.py`）则用 `mifit` 的 venv。
</details>

<details>
<summary><b>`hermes mcp add` 卡住不动？</b></summary>

它会先连接服务器、列出工具，再交互式询问"启用哪些工具"。非交互环境下用管道喂 `y`：
`printf "y\n" | hermes mcp add mi-health ...`
</details>

<details>
<summary><b>`health_days` 报 `'<' not supported between 'NoneType' and 'str'`？</b></summary>

旧版对 `date` 为空的记录直接排序会炸。当前版本已在 `_day_of()` 里用 `epoch_s` 兜底并跳过空值。
若仍遇到，检查返回的记录是否缺少 `date` 与 `epoch_s`。
</details>

---

## 路线图

- [x] `v0.1` — 11 个 MCP 工具 + 日期兜底 + 运动类型中文映射 + 接入 Hermes
- [x] `v0.2` — **Web 控制台**（扫码登录 / 今日概览 / 全量·热域同步 / MCP 配置复制）
- [x] `v0.2` — **Docker**（Dockerfile + docker-compose）
- [x] `v0.2` — **飞牛 fnOS** 原生 fpk（manifest / privilege / resource / 9 个生命周期脚本 / 桌面入口 / 图标）
- [ ] 每日健康日报（Hermes cron 定时调 `health_today` + `health_insight`）
- [ ] 对话式记饭（"刚吃了碗牛肉面" → `log_meal` 自动估）
- [ ] 主动告警（连续 3 天睡眠 <6h、体重两周不动）
- [ ] 统一网关入口（`gatewayPrefix`/`gatewaySocket`）与多用户隔离

---

## 从这里继续

| 我想… | 去哪 |
|---|---|
| 看**服务端代码** | [app/sync.py](app/sync.py) |
| 看**控制台页面** | [app/panel.py](app/panel.py) |
| 看**MCP 工具** | [app/mcp_server.py](app/mcp_server.py) |
| 用 **Docker** 部署 | [Dockerfile](Dockerfile) · [docker-compose.yml](docker-compose.yml) |
| 打**飞牛包** | [scripts/build_fpk.sh](scripts/build_fpk.sh) · [fnos/manifest](fnos/manifest) |
| 接入 **Hermes** | 上面的「接入 Hermes Agent」 |
| **出问题了** | 上面「常见问题」 |

---

## 关于这份代码

本项目在开发过程中使用了 AI 编程助手辅助完成架构讨论、代码实现与问题排查。
**所有代码均经人工审核、测试与验收；产品方向与全部设计决策由项目作者（Xia_Meng_）确定。**

热量估算的证据优先级提示词与运动类型映射移植自 [Chopstats](https://github.com/akiyamakunka/chopstats)（MIT）。

---

<div align="center">

**mi-health-mcp** · MIT License · 由 Xia_Meng_ 为 Hermes Agent 打造

让 Agent 读得懂你的身体数据。

</div>
