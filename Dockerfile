# Docker Hardened Images (free, but they need a login once): docker login dhi.io
FROM dhi.io/uv:0-debian13 AS uv

# Build stage: has a shell, runs as root
FROM dhi.io/python:3.12-debian13-dev AS build

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never

COPY --from=uv /usr/local/bin/uv /usr/local/bin/uv

WORKDIR /app

# Install dependencies first so changes to prompts/definitions don't invalidate this layer
COPY pyproject.toml README.md ./
COPY src ./src
RUN uv venv --python /usr/bin/python3.12 .venv && uv pip install ".[api,ui]"

RUN mkdir -p /dirs/input/confluence /dirs/data /dirs/output

# Runtime stage: no shell, no package manager, runs as user nonroot (65532)
FROM dhi.io/python:3.12-debian13

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BLOODHOUND_ROOT=/app \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app

COPY --from=build /app/.venv ./.venv
COPY prompt ./prompt
COPY definitions ./definitions
COPY .streamlit ./.streamlit
COPY --chmod=755 docker/start-ui.py /usr/local/bin/start-ui
COPY --from=build --chown=65532:65532 /dirs/ ./

EXPOSE 8000 8501
CMD ["bloodhound-f14-api", "--host", "0.0.0.0", "--port", "8000"]
