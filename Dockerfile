# 小米健康 MCP —— 服务（Web 面板 + API）与 MCP（stdio）同镜像
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    HOME=/data \
    MI_SYNC_DB=/data/mi.db \
    MI_SYNC_BASE=http://127.0.0.1:47631

RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 服务依赖（mifit，含 mcp 2.x）装到系统 python；MCP 服务端单独用 mcp 1.28.1 的 venv
COPY app/requirements.txt app/requirements-mcp.txt ./
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt \
 && python3 -m venv /opt/venv-mcp \
 && /opt/venv-mcp/bin/pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-mcp.txt

COPY app/ /app/

VOLUME ["/data"]
EXPOSE 47631

# 默认：Web 面板 + JSON API（http://<host>:47631/）
# MCP（给 Hermes 用）：docker exec -i <容器> /opt/venv-mcp/bin/python /app/mcp_server.py
CMD ["python", "/app/sync.py", "serve", "--host", "0.0.0.0", "--port", "47631"]
