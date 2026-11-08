FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg gcc libpq-dev && rm -rf /var/lib/apt/lists/*

COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api /app
COPY worker/main.py /app/worker_main.py

ENV PYTHONPATH=/app

CMD ["python", "/app/worker_main.py"]
