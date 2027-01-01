# Stage 1: Compile minified Tailwind CSS using standalone CLI (zero Node.js in final image)
FROM debian:bookworm-slim AS tailwind-builder

ARG TARGETARCH=amd64
ARG TAILWIND_VERSION=v3.4.17

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
RUN ARCH_SUFFIX=$([ "$TARGETARCH" = "arm64" ] && echo "arm64" || echo "x64") \
    && curl -fsSL "https://github.com/tailwindlabs/tailwindcss/releases/download/${TAILWIND_VERSION}/tailwindcss-linux-${ARCH_SUFFIX}" \
       -o /usr/local/bin/tailwindcss \
    && chmod +x /usr/local/bin/tailwindcss

COPY tailwind.config.js ./
COPY static/css/input.css ./static/css/input.css
COPY templates ./templates
COPY accounts ./accounts
COPY crm ./crm
COPY billing ./billing
COPY audit ./audit

RUN /usr/local/bin/tailwindcss -i ./static/css/input.css -o ./static/css/app.css --minify


# Stage 2: Minimal non-root Python 3.12 runtime for Cloud Run
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

RUN apt-get update && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system appgroup && useradd --system --gid appgroup --home /app appuser

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY --chown=appuser:appgroup . ./
COPY --from=tailwind-builder --chown=appuser:appgroup /build/static/css/app.css ./static/css/app.css

# Collect compressed + hashed static assets & manifest (staticfiles.json) at build time
RUN DEBUG=False \
    AUTH_MODE=iap \
    IAP_EXPECTED_AUDIENCE=build-only-audience \
    ALLOWED_WORKSPACE_DOMAIN=build.local \
    DB_HOST=127.0.0.1 \
    DJANGO_SECRET_KEY=build-collectstatic-non-dev-placeholder-key \
    FIELD_ENCRYPTION_KEYS="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
    python manage.py collectstatic --noinput \
    && test -f /app/staticfiles/staticfiles.json \
    && chown -R appuser:appgroup /app/staticfiles

USER appuser

EXPOSE 8080

CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8080} --workers 2 --threads 4 --timeout 60 --access-logfile - --error-logfile -"]
