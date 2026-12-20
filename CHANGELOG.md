# 更新日志

## v1.2.1 — 2026-12-20

- 修复控制台左侧/底部导航点击后不切换视图（缺少导航点击事件，只能靠 URL 里的 `#hash` 切换）
- 其余同 v1.2.0（统一网关、自动令牌、新图标、动画签名包）

## v1.2.0 — 2026-12-20

**fnOS 上架适配**
- 接入飞牛**统一网关**：桌面入口 `/app/mihealthmcp`（Unix Socket `app.sock`），只信任网关转发的管理员身份，`allUsers=false` + 只读入口
- **首次安装自动生成访问令牌**（`MI_AUTO_TOKEN=1`），写入数据目录 `.env`；面板「设置」可查看/复制/轮换/清除
- 面板适配网关前缀，直连端口与网关两种入口共用一套页面；`/api/panel/data` 返回 `mcp_base`
- `platform` 改为 `x86`（实机验证架构）；manifest 增加「非官方」声明；版本号 1.2.0

**图标与视觉**
- 新图标：橙色渐变 + 白色心电脉冲（64 / 256），替换旧版黑底圆环
- 控制台新增 favicon 与侧栏品牌图标；`/icon.png` 静态路由

**工程**
- `scripts/build_fpk.sh` 支持 `FNPACK_SIGN=1` 签名打包；GitHub Actions 支持 `FNPACK_KEY`/`FNPACK_CERT` secrets 自动签名

## v1.1.0 — 2026-12-16

**控制台与令牌**
- 全新 Web 控制台：参考 wyydl 的暗色侧边栏布局（概览 / 扫码登录 / 数据 / 同步 / 接入 MCP / 设置），移动端自适应
- 令牌管理：`/api/token` 支持显示 / 复制 / 随机生成 / 清除，写入数据目录 `.env` 并热生效；**首次安装默认免令牌**
- 新增 `/api/panel/data` 聚合接口（今日 + 近 7 天 + 体重 + 运动 + 睡眠 + 状态）

**fnOS 打包**
- 安装向导：访问令牌（可选）、Python 依赖镜像源（清华 / 阿里云 / 官方，自动回退）
- 安装阶段预装 Python 依赖（`install_callback`），首次启用不再长时间等待
- `cmd/common.sh` 统一生命周期逻辑；配置变更后自动重启
- 应用版本 1.1.0

**MCP**
- `health_workouts(days=0, limit=100)`：`limit` 可配置（默认 100，最大 500），`days=0` 表示全部历史；运动类型中文映射（健走 / 室内跑步 / 骑行…）

## v1.0.0 — 2026-12-15

- 首次发布：小米运动健康数据 → MCP 服务（11 个工具）
- 扫码登录（后台子进程 + 二维码代理 + 自动换码）、JSON API、数据看板
- Docker（Dockerfile + docker-compose）与飞牛 fnOS 原生 fpk
- 内置定时同步（`MI_SYNC_INTERVAL_MIN`，默认 20 分钟）
