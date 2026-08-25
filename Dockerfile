# ===== 基础镜像 =====
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 防止 Python 写 .pyc 文件，启用无缓冲输出（便于 SSE 日志查看）
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 安装系统依赖（uvicorn 标准模式需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# 先复制依赖文件，利用 Docker 缓存
COPY requirements.txt .

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目源码
COPY . .

# 创建 checkpoint 目录
RUN mkdir -p checkpoints

# 暴露服务端口
EXPOSE 8001

# 启动 FastAPI 服务
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8001"]
