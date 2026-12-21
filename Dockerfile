FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py db.py env_loader.py embeddings.py economia.py fuentes_estado.py fuentes_institucionales.py fuentes_servicios.py calculos_uy.py mapa_estado.py documentos_oficiales.py escritos_uy.py radiografia_uy.py ingest.py rag.py updater.py ./
COPY static/ ./static/
COPY data/uruguay_claro.db ./data/uruguay_claro.db

ENV READONLY_DB=1 PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}"]
