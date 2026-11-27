"""Configuration, journalisation et accès S3 partagés par le worker et la sauvegarde."""

import base64
import hashlib
import json
import logging
import os
import sys
from datetime import UTC, datetime
from functools import lru_cache

import boto3
from botocore.config import Config


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"variable d'environnement manquante : {name}")
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        payload.update(getattr(record, "fields", {}))
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=env("LOG_LEVEL", "INFO"), handlers=[handler], force=True)
    logging.getLogger("pika").setLevel(logging.WARNING)
    logging.getLogger("botocore").setLevel(logging.WARNING)


@lru_cache
def s3():
    return boto3.client(
        "s3",
        endpoint_url=env("S3_ENDPOINT"),
        region_name=env("S3_REGION", "garage"),
        aws_access_key_id=env("S3_ACCESS_KEY"),
        aws_secret_access_key=env("S3_SECRET_KEY"),
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
    )


def sse_params() -> dict:
    """Paramètres SSE-C : chiffrement AES-256 au repos avec une clé détenue par l'application."""
    key_b64 = env("S3_SSE_KEY", "")
    if not key_b64:
        return {}
    md5 = hashlib.md5(base64.b64decode(key_b64)).digest()  # noqa: S324 - exigé par le protocole S3
    return {
        "SSECustomerAlgorithm": "AES256",
        "SSECustomerKey": key_b64,
        "SSECustomerKeyMD5": base64.b64encode(md5).decode(),
    }


def put(bucket: str, key: str, data: bytes, content_type: str) -> None:
    s3().put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type, **sse_params())


def get(bucket: str, key: str) -> bytes:
    return s3().get_object(Bucket=bucket, Key=key, **sse_params())["Body"].read()
