FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Sao_Paulo \
    ENABLE_NETWORK_DISCOVERY=false \
    COOKIE_SECURE=true \
    DEBUG=false \
    OPEN_BROWSER=0 \
    AUTO_SHUTDOWN=0

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY run.py .

RUN mkdir -p /app/app/data /app/app/backups /app/app/logs /app/app/excel

EXPOSE 8001

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8001} --proxy-headers --forwarded-allow-ips='*'"]
