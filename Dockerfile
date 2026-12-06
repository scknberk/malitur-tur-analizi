FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONUNBUFFERED=1 TZ=Europe/Istanbul MALITUR_CLOUD=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py scraper.py excel_export.py history_store.py qr_svg.py tunnel.py ./
COPY www ./www

EXPOSE 18843
CMD ["sh", "-c", "python server.py --host 0.0.0.0 --port ${PORT:-18843} --no-browser"]
