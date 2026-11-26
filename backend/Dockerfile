# strapQ backend — one image for Google Cloud Run and Render.
#   docker build -t strapq-api ./backend
#   docker run --env-file backend/.env -e PORT=8080 -p 8080:8080 strapq-api
# Both platforms inject PORT; the entrypoint defaults it to 8080.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /app

# curl: used by container health checks / debugging. All runtime deps (asyncpg, psycopg2-binary,
# cryptography, bcrypt, pillow, tiktoken) ship manylinux wheels, so no compiler is needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Non-root user
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY --chown=app:app . .
RUN sed -i 's/\r$//' docker-entrypoint.sh \
    && chmod 0755 docker-entrypoint.sh \
    && chown app:app /app

USER app

EXPOSE 8080

ENTRYPOINT ["./docker-entrypoint.sh"]
