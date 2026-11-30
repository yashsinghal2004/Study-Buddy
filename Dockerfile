# syntax=docker/dockerfile:1.7

# ---- builder: resolve and install dependencies into an isolated prefix ----
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --prefix=/install .

# ---- runtime: minimal, non-root ----
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LOG_JSON=true \
    DATABASE_URL=sqlite:////data/study_buddy.db

# Apply the available libzstd1 security fix before dropping root privileges.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade libzstd1 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /home/app --create-home app \
    && mkdir /data && chown app:app /data

COPY --from=builder /install /usr/local

USER 10001:10001
WORKDIR /home/app
VOLUME ["/data"]
EXPOSE 8000 8501

# Default role is the API; the UI runs the same image with: study-buddy-ui
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)" || exit 1

CMD ["study-buddy-api"]
