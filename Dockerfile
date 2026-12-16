# Baut das Image der Drucker-Cloud: Python-Backend plus fertige Oberfläche in einem Container.
FROM python:3.12-slim

# Python soll nicht puffern (Logs sofort sichtbar) und keine .pyc-Dateien schreiben.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/data FRONTEND_DIR=/srv/frontend

# Ein eigener Benutzer ohne Root-Rechte: Falls der Dienst je angegriffen wird, bleibt der Schaden klein.
RUN useradd --system --create-home --uid 10001 cloud && mkdir /data && chown cloud /data

WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY frontend ./frontend

USER cloud
EXPOSE 8080
VOLUME /data

# Der Container gilt als gesund, wenn /health antwortet.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]
