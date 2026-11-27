# syntax=docker/dockerfile:1
# --- Étape 1 : installation des dépendances (outils de build non conservés) ---
FROM python:3.14-slim AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# --- Étape 2 : image d'exécution minimale ---
FROM python:3.14-slim
LABEL org.opencontainers.image.title="pcb-inspect-api" \
      org.opencontainers.image.description="API REST de PCB Inspect (FastAPI)"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Correctifs de sécurité de l'OS, retrait de pip/setuptools (inutiles à l'exécution,
# vulnérabilités relevées par Trivy) et utilisateur non privilégié (UID fixe pour Kubernetes)
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
 && python -m pip uninstall -y pip setuptools \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
WORKDIR /app
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
