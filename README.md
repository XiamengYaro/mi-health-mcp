# mi-health-mcp

把 **小米运动健康 / Mi Fitness** 的个人数据包装成 **MCP 工具**，供 [Hermes Agent](https://github.com/)（以及任何 MCP 客户端）调用。

数据来自你自己的 `mi-sync` 服务（局域网 NAS 上的 HTTP API），**不经任何第三方云**：
体重、步数、卡路里、睡眠、心率、静息心率、血氧、压力、运动记录、饮食摄入、能量缺口、AI 周报。

---

## 架构

```
MCP 客户端（Hermes / Claude / Cursor …）
   │  stdio MCP（JSON-RPC 2.0）
   ▼
mcp_server.py  ← 本仓库
   │  HTTP + X-Auth-Token
   ▼
mi-sync（默认 http://127.0.0.1:18787）
   │  SQLite + 小米运动健康云端增量同步
   ▼
小米云 / 本地 intake 表（Chopstats 导入、拍照识别、手工记录）
```

本仓库只包含 **MCP 层**；`mi-sync`（取数、存储、AI 估算）是独立服务，需要先在旁边跑起来。

## 工具清单（11 个）

| 工具 | 说明 |
|---|---|
| `health_today()` | 今日快照 + 推导出的 `tdee_kcal` / `deficit_kcal` / `safe_max_deficit_kcal` |
| `health_days(days)` | 最近 N 天逐日汇总：步数、活动卡路里、摄入、睡眠、心率、静息心率、压力、体重 |
| `health_weights(days)` | 体重历史（日期 + kg + BMI），按时间升序 |
| `health_workouts(days)` | 运动记录：类型（中文映射）、时长、距离、平均/最大心率、消耗 |
| `health_sleep(days)` | 睡眠时长与分期；>12h 会标注"云端可能合并多段睡眠" |
| `health_insight(days, question)` | AI 周报 / 追问（由 mi-sync 侧调用模型） |
| `health_sync()` | 触发一次小米云增量同步（约 3–5 秒） |
| `food_estimate(text)` | 按文字估算一餐热量（模型 + 本地食物表兜底） |
| `log_meal(text, kcal?)` | 记一餐并写回今日摄入；不填 kcal 自动估算 |
| `log_weight(kg, date?)` | 记一次体重（默认今天） |
| `intake_list(date?)` | 某天的摄入明细 |

工具描述里内置了几条**防幻觉规则**：没记食物不许编造能量缺口；单日体重波动视为水分；
睡眠超 12 小时要提醒合并统计；未映射的运动类型要明确标注。

## 安装

要求 Python ≥ 3.12（`mcp==1.28.1` 服务端）。

```bash
python3.12 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `MI_SYNC_BASE` | `http://127.0.0.1:18787` | mi-sync HTTP 地址 |
| `MI_SYNC_TOKEN` | 从同目录 `.env` 读 `MI_SYNC_TOKEN=` | 接口令牌（也可直接用环境变量） |

`.env` 示例（不要提交到仓库）：

```ini
MI_SYNC_TOKEN=你的令牌
```

### 直接运行（stdio）

```bash
MI_SYNC_BASE=http://127.0.0.1:18787 ./venv/bin/python mcp_server.py
```

正常时会阻塞等待 stdin 的 JSON-RPC 消息，由 MCP 客户端托管。

## 接入 Hermes Agent

Hermes 原生支持 MCP（需先给它装 `mcp==1.28.1` extra）：

```bash
export PATH=$HOME/.hermes/hermes-agent/venv/bin:$PATH
hermes mcp add mi-health \
  --command /path/to/venv/bin/python \
  --args /path/to/mcp_server.py \
  --connect-timeout 30
```

> `hermes mcp add` 会先连服务器列出工具，再**交互式**问 "Enable all N tools?" —— 管道里喂 `y` 即可非交互：
> `printf "y\n" | hermes mcp add ...`

验证：

```bash
hermes mcp list
hermes mcp test mi-health
hermes -z "用 mi-health 工具查我今天的步数和静息心率"
```

修改配置后：新会话自动生效；gateway 里可发 `/reload-mcp`，或重启 `hermes-gateway`。

## 依赖的 mi-sync 接口

本服务只是薄封装，所有数据来自以下接口（`X-Auth-Token` 鉴权）：

- `GET /api/today`、`GET /api/intake?date=`、`GET /api/insight?days=&q=`
- `GET /api/records?domain=<steps|sleep|heart_rate_daily|stress_daily|weight|workouts|...>&limit=`
- `GET /api/sync?hot=1`
- `POST /api/food/estimate`、`POST /api/intake`、`POST /api/weight`

## 排查

| 现象 | 原因 / 解决 |
|---|---|
| 某个域（如心率日汇总、压力、体重）一直没新数据 | 定时同步如果只跑"热域"（`sync --only hot`），其他域不会更新。改成全量 `sync`；判断方法：看 mi-sync 的 `kv` 表 `last:<domain>` 时间戳 |
| 体重/静息心率在 App 里有、MCP 看不到 | 同上，先跑一次全量 `sync`（`python sync.py sync`） |
| `health_days` 报 `'<' not supported between 'NoneType' and 'str'` | 已在 `_day_of()` 里修复：没有 `date` 字段的记录用 `epoch_s` 推导日期，`None` 跳过 |
| 运动显示 `运动#N（未映射）` | 按小米 miwear 运动类型常量映射：2 健走、3 室内跑步、6 户外骑行… 未知代码保留原样 |
| Hermes 报 `requires the 'mcp' Python SDK` | 给 Hermes venv 装 `mcp==1.28.1`（它的 `[mcp]` extra） |
| `No module named 'mcp.server.fastmcp'` | mcp 2.x 改名为 `MCPServer`；本仓库面向 1.x，用独立 venv 装 `mcp==1.28.1` |

## 安全

- stdio 本地进程，不监听端口，不暴露公网。
- 只读 8 个工具 + 写入仅 `log_meal` / `log_weight` 两个（故意收窄）。
- 令牌来自 `.env`，**不要提交** `.env` 或任何含 `MI_SYNC_TOKEN` 的文件。
- 数据是个人健康数据；仅限本人自用，不要分享令牌、不要把服务暴露到公网。

## License

MIT — 见 [LICENSE](LICENSE)。
