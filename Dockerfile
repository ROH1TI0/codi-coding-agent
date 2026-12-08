FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package*.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
RUN pip install --no-cache-dir uv==0.13.6 && uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY --from=ui /ui/dist /app/ui/dist
RUN useradd --uid 10001 --create-home codi && mkdir /data /workspaces && chown codi /data /workspaces
USER codi
CMD ["codi","--host","0.0.0.0","--port","8000"]
