FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /data

ENV PARCELDIE_DB=/data/parceldie.db \
    PARCELDIE_BEHIND_PROXY=1 \
    PARCELDIE_COOKIE_SECURE=0 \
    PORT=5000
EXPOSE 5000

CMD ["sh", "-c", "gunicorn -c gunicorn.conf.py app:app"]
