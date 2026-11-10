FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg gcc libpq-dev && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir playwright==1.65.0 \
    && playwright install --with-deps chromium

COPY . .

ENV PYTHONPATH=/app

RUN chmod +x /app/entrypoint.sh
CMD ["./entrypoint.sh"]
