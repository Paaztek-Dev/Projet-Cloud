"""Accès au stockage objet (API S3, Garage en local).

Les objets sont chiffrés au repos avec SSE-C : la clé AES-256 est fournie par
l'application à chaque requête (stockée dans un Secret Kubernetes) et n'est
jamais conservée par le serveur de stockage (ISO 27001 A.8.24).
"""

import base64
import hashlib
from functools import lru_cache

import boto3
from botocore.config import Config

from app.config import get_settings


@lru_cache
def _client():
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3}),
    )


def _sse_params() -> dict:
    key_b64 = get_settings().s3_sse_key
    if not key_b64:
        return {}
    key = base64.b64decode(key_b64)
    return {
        "SSECustomerAlgorithm": "AES256",
        "SSECustomerKey": key_b64,
        "SSECustomerKeyMD5": base64.b64encode(hashlib.md5(key).digest()).decode(),  # noqa: S324 - exigé par le protocole S3
    }


def put_object(bucket: str, key: str, data: bytes, content_type: str) -> None:
    _client().put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type, **_sse_params())


def get_object(bucket: str, key: str):
    """Retourne (flux, content_type)."""
    obj = _client().get_object(Bucket=bucket, Key=key, **_sse_params())
    return obj["Body"], obj.get("ContentType", "application/octet-stream")


def ping() -> None:
    _client().head_bucket(Bucket=get_settings().s3_bucket_images)
