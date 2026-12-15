<div align="center">

# mi-health-mcp

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&labelColor=444444)
![MCP](https://img.shields.io/badge/MCP-1.28.1-6B4FBB?style=for-the-badge&labelColor=444444)
![Hermes](https://img.shields.io/badge/Hermes-Agent-FF612E?style=for-the-badge&labelColor=444444)
![License](https://img.shields.io/badge/license-MIT-444444?style=for-the-badge) <br />

[快速开始](#快速开始) |
[支持平台与环境](#支持平台与环境) |
[工具总览](#工具总览) |
[架构](#架构) |
[常见问题](#常见问题)
  
[开源许可](LICENSE)

</div>

**mi-health-mcp** 把**小米运动健康（Mi Fitness）**的个人数据包装成 **MCP 工具**，让 Hermes Agent（以及任何 MCP 客户端）能直接查询和记录体重、步数、卡路里、睡眠、心率、压力、运动、饮食与能量缺口。

> **使用说明与免责声明**：本项目面向**本人自用**的个人健康数据。数据来自你自己的 `mi-sync` 服务，不上传任何第三方云、不监听端口；请不要把令牌或服务暴露到公网，也不要把本工具用于他人数据。

## 支持平台与环境

| 组件 | 版本 | 支持情况 | 说明 |
|---|---|---|---|
| 运行环境 | Python **3.12+** | ✓ 完整支持 | 建议独立 venv |
| MCP SDK | `mcp==1.28.1` | ✓ 完整支持 | 服务端用 FastMCP 1.x；mcp 2.x 已改名 `MCPServer`，不兼容 |
| `mi-sync`（数据源） | 任意（默认 `http://127.0.0.1:18787`） | ✓ 必需 | 提供花名册式 HTTP API + SQLite；`health_*` 工具全部依赖它 |
| Hermes Agent | 任意支持 MCP 的版本 | ✓ 完整支持 | 需安装 `[mcp]` extra，见「常见问题」 |
| 其他 MCP 客户端 | 任意 stdio MCP 客户端 | △ 可选 | Claude Desktop / Cursor 等按标准 stdio 接入即可 |

**✓ 完整支持**：核心功能依赖，按「快速开始」部署。

**△ 可选**：缺少时对应功能不可用，其余功能不受影响。

## 这是什么

**mi-health-mcp** 是「小米运动健康数据」与 **Hermes Agent** 之间的那一层 **MCP 工具**。它不采集数据、不存数据、不做同步——
这些都由旁边的 `mi-sync` 完成；它只负责把数据**组织成 Agent 会用的工具**，并在工具描述里写清「哪些数字不能编」。

```
Hermes / MCP 客户端
        │  stdio MCP（JSON-RPC 2.0）
        ▼
   mcp_server.py          ← 本仓库
        │  HTTP + X-Auth-Token
        ▼
   mi-sync（127.0.0.1:18787）
        │  SQLite + 小米云增量同步
        ▼
  小米云（步数/心率/血氧/睡眠/体重/运动/压力）
  + 本地 intake（Chopstats 导入 / 拍照识别 / 手工记录）
```

### 为什么用 MCP

Hermes 原生支持 MCP（`hermes mcp add/list/test/remove`），所以接入只需一行注册命令：

- **不改 Hermes 源码**：工具自动出现在 Agent 的工具列表里
- **不暴露公网端口**：stdio 本地进程，令牌只从本机 `.env` 读
- **不靠提示词约束**：工具描述里写死几条规则 —— 没记食物不许编缺口、单日体重波动是水分、睡眠超 12h 要提醒合并统计

---

## 快速开始

### 环境要求

| 组件 | 要求 |
|---|---|
| Python | **3.12+** |
| `mcp` | **1.28.1**（`requirements.txt` 已锁定） |
| `mi-sync` | 已在旁边运行，且 `GET /api/today` 可访问 |

### 第一步：起 `mi-sync`（数据源）

本仓库不含数据服务。`mi-sync` 在你的 NAS 上常驻，默认 `http://127.0.0.1:18787`：

```bash
curl -H "X-Auth-Token: <令牌>" http://127.0.0.1:18787/api/today | head
```

确认能拿到数据后再往下；`health_*` 工具只是它的薄封装。

### 第二步：装本服务

```bash
python3.12 -m venv venv
./venv/bin/pip install -r requirements.txt
```

写 `.env`（不要提交）：

```ini
MI_SYNC_BASE=http://127.0.0.1:18787
MI_SYNC_TOKEN=你的令牌
```

或者用环境变量覆盖。

### 第三步：接入 Hermes

```bash
export PATH=$HOME/.hermes/hermes-agent/venv/bin:$PATH
hermes mcp add mi-health \
  --command /path/to/venv/bin/python \
  --args /path/to/mcp_server.py \
  --connect-timeout 30
```

`hermes mcp add` 会先连接服务器列出工具，再**交互式**问"启用哪些"——非交互时喂 `y`：

```bash
printf "y\n" | hermes mcp add mi-health --command ... --args ...
```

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
      "command": "/path/to/venv/bin/python",
      "args": ["/path/to/mcp_server.py"],
      "env": { "MI_SYNC_BASE": "http://127.0.0.1:18787", "MI_SYNC_TOKEN": "你的令牌" }
    }
  }
}
```

---

## 工具总览

> 11 个工具：**只读 8 个，写入仅 2 个**（`log_meal` / `log_weight`），另有一个摄入明细查询。

### 给 Agent（只读）

| 工具 | 说明 |
|---|---|
| `health_today()` | 今日完整快照：步数/距离、活动+静息卡路里、今日摄入、睡眠、心率血氧压力、体重、今日运动；并推导 `tdee_kcal`、`deficit_kcal`、`safe_max_deficit_kcal` |
| `health_days(days)` | 最近 N 天逐日汇总：步数、活动卡路里、摄入、睡眠、心率与静息心率、压力、体重。days 取 1–90 |
| `health_weights(days)` | 体重历史（日期 + kg + BMI），按时间升序 |
| `health_workouts(days)` | 运动记录：中文类型映射、时长、距离、平均/最大心率、消耗 |
| `health_sleep(days)` | 睡眠时长与分期；>12 小时会标注"云端可能合并多段睡眠" |
| `health_insight(days, question)` | AI 周报 / 追问（由 `mi-sync` 侧调模型） |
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
├── mcp_server.py        MCP 服务端（FastMCP 1.x，stdio，11 个工具）
├── requirements.txt     mcp==1.28.1
├── README.md
└── LICENSE              MIT
```

运行时只做三件事：

1. 从环境变量 / `.env` 读 `MI_SYNC_BASE` 与 `MI_SYNC_TOKEN`
2. 把 11 个工具函数转成对 `mi-sync` 的 HTTP 请求（`/api/today`、`/api/records`、`/api/intake`、`/api/insight`、`/api/sync`、`/api/food/estimate`）
3. 把返回的 JSON 整理成 Agent 好读的文本（日期统一成 `YYYY-MM-DD`，运动类型映射成中文）

### 几个设计取舍

- **只读为主**：写入只有 `log_meal` / `log_weight`，不给 Agent 更大的权限
- **日期兜底**：部分记录只有 `epoch_s` 没有 `date`，`_day_of()` 统一推导，空值跳过（修过 `None < str` 排序崩溃）
- **运动类型**：按小米 miwear 运动类型常量映射（2 健走、3 室内跑步、6 户外骑行、1 户外跑步、4 登山…），未知才保留 `运动#N`
- **令牌不进仓库**：`.env` 在 `.gitignore` 里；仓库里没有任何密钥

---

## 常见问题

<details>
<summary><b>某个域（心率日汇总 / 压力 / 体重）一直没新数据？</b></summary>

大概率是 `mi-sync` 的定时同步只跑了"热域"（`sync --only hot`），其他域不更新；
不是小米云的问题，也不是本 MCP 的问题。判断方法：看 `mi-sync` 的 `kv` 表里 `last:<domain>` 时间戳。
手动跑一次全量 `sync` 即可回填，并把定时任务改成全量。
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

你用的是 mcp 2.x —— 它把 `FastMCP` 改名成了 `MCPServer`。本仓库面向 1.x，
请用独立 venv 安装 `mcp==1.28.1`（`requirements.txt` 已锁定）。
</details>

<details>
<summary><b>`hermes mcp add` 卡住不动？</b></summary>

它会先连接服务器、列出工具，再交互式询问"启用哪些工具"。非交互环境下用管道喂 `y`：
`printf "y\n" | hermes mcp add mi-health ...`
</details>

<details>
<summary><b>`health_days` 报 `'<' not supported between 'NoneType' and 'str'`？</b></summary>

旧版对 `date` 为空的记录直接排序会炸。当前版本已在 `_day_of()` 里用 `epoch_s` 兜底并跳过空值。
若仍遇到，检查 `mi-sync` 返回的记录是否缺少 `date` 与 `epoch_s`。
</details>

---

## 路线图

- [x] `v0.1` — 11 个 MCP 工具（今日/逐日/体重/运动/睡眠/周报/同步/估热量/记餐/记体重/摄入明细）
- [x] `v0.1` — 日期兜底、运动类型中文映射、防幻觉规则写进工具描述
- [x] `v0.1` — 接入 Hermes（`hermes mcp add`）并跑通真机问答
- [ ] 每日健康日报（Hermes cron 定时调 `health_today` + `health_insight`）
- [ ] 对话式记饭（"刚吃了碗牛肉面" → `log_meal` 自动估）
- [ ] 主动告警（连续 3 天睡眠 <6h、体重两周不动）

---

## 从这里继续

| 我想… | 去哪 |
|---|---|
| 看**服务端代码** | [mcp_server.py](mcp_server.py) |
| 看**依赖版本** | [requirements.txt](requirements.txt) |
| 接入 **Hermes** | 上面的「第三步：接入 Hermes」 |
| 查**工具字段含义** | 上面「工具总览」 |
| **出问题了** | 上面「常见问题」 |

---

## 关于这份代码

本项目在开发过程中使用了 AI 编程助手辅助完成架构讨论、代码实现与问题排查。
**所有代码均经人工审核、测试与验收；产品方向与全部设计决策由项目作者（Xia_Meng_）确定。**

---

<div align="center">

**mi-health-mcp** · MIT License · 由 Xia_Meng_ 为 Hermes Agent 打造

让 Agent 读得懂你的身体数据。

</div>
