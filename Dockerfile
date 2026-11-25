FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    BLOODHOUND_ROOT=/app

WORKDIR /app

# Install dependencies first so changes to prompts/definitions don't invalidate this layer
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[api,ui]"

COPY prompt ./prompt
COPY definitions ./definitions
COPY .streamlit ./.streamlit
COPY docker/start-ui.sh /usr/local/bin/start-ui
RUN chmod +x /usr/local/bin/start-ui && mkdir -p input/confluence data output

EXPOSE 8000 8501
CMD ["bloodhound-f14-api", "--host", "0.0.0.0", "--port", "8000"]
