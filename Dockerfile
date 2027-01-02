# 공개 서버 이미지(ADR 0035): FastAPI 가 화면과 API 를 한 주소로 준다. 올리고 바꾸는 방법은 deploy/README.md
FROM node:22-slim AS site
WORKDIR /src
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
# 브라우저에 보이는 공개용 키(ADR 0041). 없으면 로고 없이 동작한다
ARG NEXT_PUBLIC_LOGO_DEV_KEY
RUN NEXT_PUBLIC_API_BASE_URL=/ pnpm build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache --compile-bytecode
COPY backend/app/ app/
COPY --from=site /src/out/ site/

# yfinance 가 홈 폴더에 쿠키를 둔다. 배포 설정은 /tmp 만 쓸 수 있게 띄운다
ENV HOME=/tmp PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER nobody
EXPOSE 8000
# 캐시와 시세 호출 제한이 프로세스 안에 있어 프로세스를 늘리지 않는다.
# 앞단(Caddy, GCP 에서는 로드 밸런서)만 이 포트에 닿고 X-Forwarded-For 를 새로 쓰므로 그 값을 요청한 IP 로 믿는다
# GCP 로드 밸런서는 쉬는 연결을 600초 동안 다시 쓴다. 앱이 먼저 끊으면 그 순간 온 요청이 502 가 되므로 더 길게 둔다
CMD ["uvicorn", "--factory", "app.public:create_public_app", "--host", "0.0.0.0", "--forwarded-allow-ips", "*", "--no-access-log", "--timeout-keep-alive", "620"]
