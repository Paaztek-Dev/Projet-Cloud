"""Journalisation structurée JSON (une ligne = un événement), collectée par Loki.

Les événements de sécurité portent le champ ``category="security"`` afin de
pouvoir être filtrés et conservés séparément (ISO 27001 A.8.15).
"""

import json
import logging
import sys
from datetime import UTC, datetime

_RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _RESERVED:
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Les journaux d'accès uvicorn sont remplacés par notre middleware
    logging.getLogger("uvicorn.access").disabled = True


security_log = logging.getLogger("security")


def security_event(event: str, **fields) -> None:
    """Trace un événement de sécurité (connexion, refus d'accès, décision...)."""
    security_log.info(event, extra={"category": "security", "event": event, **fields})
