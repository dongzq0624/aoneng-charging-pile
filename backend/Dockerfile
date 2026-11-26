# 后端 Dockerfile：FastAPI + Uvicorn（uv 管理依赖，与本地 dev 完全一致）
# dev / 生产均使用 MySQL，连接串通过环境变量 DATABASE_URL 注入（默认见 config.py）
FROM python:3.11-slim

# 安装 uv（官方镜像拷贝二进制）
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

WORKDIR /app

# 系统依赖：bcrypt / asyncmy 等可能需要编译
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libffi-dev && rm -rf /var/lib/apt/lists/*

# 先复制依赖描述，利用 Docker 层缓存
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra ai

COPY . .
RUN mkdir -p /app/uploads

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
