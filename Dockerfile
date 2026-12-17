FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=5010 \
    APP_PREFIX=/aiinv

WORKDIR /app

COPY requirements.txt .
RUN pip install \
    --no-cache-dir \
    --timeout=120 \
    --retries=5 \
    -r requirements.txt
COPY . .

RUN mkdir -p data/raw data/snapshots data/normalized data/changes uploads logs

EXPOSE 5010

CMD ["python", "main.py"]