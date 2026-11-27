"""Point d'entrée de l'API PCB Inspect (FastAPI, sans état)."""

import logging
import time

from fastapi import FastAPI, Request, Response
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app import queue, storage
from app.config import get_settings
from app.db import engine
from app.logging_conf import setup_logging
from app.routers import auth, inspections, lots

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("access")

app = FastAPI(title="PCB Inspect API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router)
app.include_router(lots.router)
app.include_router(inspections.router)

# Métriques RED (taux, erreurs, durée) exposées sur /metrics pour Prometheus
Instrumentator(excluded_handlers=["/metrics", "/healthz", "/readyz"]).instrument(app).expose(
    app, include_in_schema=False
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path not in ("/healthz", "/readyz", "/metrics"):
        log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            },
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/healthz", include_in_schema=False)
def healthz():
    """Sonde de vivacité : le processus répond."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readyz(response: Response):
    """Sonde de disponibilité : la base de données est joignable.

    Le stockage objet et la file ne sont vérifiés qu'à titre informatif pour
    ne pas retirer tous les pods du service lors d'une indisponibilité partielle.
    """
    checks = {}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "ko"
        response.status_code = 503
    for name, ping in (("storage", storage.ping), ("queue", queue.ping)):
        try:
            ping()
            checks[name] = "ok"
        except Exception:
            checks[name] = "degraded"
    return checks
