# syntax=docker/dockerfile:1
# 构建上下文为仓库根目录：docker build -f backend/Dockerfile .

# ---------- 构建前端 ----------
FROM node:20-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

# ---------- 运行后端（自带 Chromium，供 Playwright 抓取） ----------
FROM mcr.microsoft.com/playwright/python:v1.66.1-jammy

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai

WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
# main.py 以 parents[2] 定位前端产物，容器内即 /frontend/dist
COPY --from=frontend /build/dist /frontend/dist

RUN mkdir -p /app/data/snapshots /app/logs \
    && chmod +x /app/deploy/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/deploy/entrypoint.sh"]
