# syntax=docker/dockerfile:1
FROM python:3.14-slim AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.14-slim
LABEL org.opencontainers.image.title="pcb-inspect-worker" \
      org.opencontainers.image.description="Worker asynchrone (miniatures, rapports PDF, sauvegardes)"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# pg_dump est nécessaire à la tâche de sauvegarde (CronJob) ; correctifs de sécurité de l'OS ;
# retrait de pip/setuptools (inutiles à l'exécution)
# hadolint ignore=DL3008
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends postgresql-client \
 && rm -rf /var/lib/apt/lists/* \
 && python -m pip uninstall -y pip setuptools \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /install /usr/local
WORKDIR /app
COPY worker ./worker
USER 10001
EXPOSE 9100
CMD ["python", "-m", "worker.main"]
