FROM oven/bun:1 AS frontend
WORKDIR /build
COPY frontend/ .
RUN bun install --frozen-lockfile && bun run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && useradd --system --uid 10001 --no-create-home walgit
COPY backend/ backend/
COPY scripts/verify_stage2.py scripts/verify_stage2.py
COPY --from=frontend /build/dist frontend/dist
USER 10001
EXPOSE 8348
CMD ["sh", "-c", "python backend/db.py && exec uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8348 --no-proxy-headers"]
