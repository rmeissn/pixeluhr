FROM ghcr.io/astral-sh/uv:python3.13-alpine
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_NO_DEV=1 DATA_DIR=/data PORT=8090
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY app app
COPY static static
COPY LICENSE ./
RUN adduser -D -u 1000 pixel && mkdir /data && chown pixel /data
USER pixel
VOLUME /data
CMD ["sh", "-c", "exec /srv/.venv/bin/uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT"]
