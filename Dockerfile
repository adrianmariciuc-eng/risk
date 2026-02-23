FROM python:3.12-slim

WORKDIR /app

# Instalare dependențe
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiere aplicație
COPY . .

# Creare directoare pentru date persistente
RUN mkdir -p /app/data/generated_docs

# Variabile de mediu implicite
ENV DATABASE_PATH=/app/data/risk_assessment.db
ENV GENERATED_DOCS_DIR=/app/data/generated_docs
ENV FLASK_DEBUG=false

EXPOSE 8000

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "120", "app:app"]
