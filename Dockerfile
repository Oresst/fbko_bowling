FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

FROM base AS monitor
RUN mkdir /app/static \
    && apt-get update \
    && apt-get install -y --no-install-recommends busybox-static \
    && rm -rf /var/lib/apt/lists/*
COPY docker/monitor/root /etc/fbko-cron/root
COPY docker/monitor/start.sh /usr/local/bin/start-monitor
COPY manage.py .
COPY apps/ apps/
COPY config/ config/
CMD ["sh", "/usr/local/bin/start-monitor"]

FROM base AS web
COPY docker/web/requirements.txt /tmp/web-requirements.txt
RUN pip install --no-cache-dir -r /tmp/web-requirements.txt
COPY manage.py .
COPY apps/ apps/
COPY config/ config/
COPY templates/ templates/
COPY static/ static/

COPY docker/web/start.sh /usr/local/bin/start-web
CMD ["sh", "/usr/local/bin/start-web"]
