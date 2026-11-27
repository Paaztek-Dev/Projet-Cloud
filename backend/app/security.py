"""Authentification : mots de passe hachés en Argon2id, jetons JWT à durée courte,
contrôle d'accès par rôle (ISO 27001 A.5.15, A.8.5)."""

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import Counter
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.logging_conf import security_event
from app.models import Role, User

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)

AUTH_FAILURES = Counter("pcb_auth_failures_total", "Échecs d'authentification", ["reason"])
ACCESS_DENIED = Counter("pcb_access_denied_total", "Refus d'accès (rôle insuffisant)")
# Séries initialisées à 0 dès le démarrage : sinon la première occurrence après un redémarrage
# est invisible pour increase()/rate() et l'alerte de force brute ne se déclenche pas.
for _reason in ("bad_credentials", "invalid_token"):
    AUTH_FAILURES.labels(_reason)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "role": user.role.value,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_ttl_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")
    if creds is None:
        raise unauthorized
    try:
        claims = jwt.decode(creds.credentials, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        AUTH_FAILURES.labels("invalid_token").inc()
        security_event("invalid_token", client=request.client.host if request.client else None)
        raise unauthorized from None
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_roles(*roles: Role):
    """Dépendance FastAPI : n'autorise que les rôles listés (moindre privilège)."""

    def checker(request: Request, user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            ACCESS_DENIED.inc()
            security_event(
                "access_denied",
                user_id=user.id,
                role=user.role.value,
                path=request.url.path,
                method=request.method,
            )
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
        return user

    return checker
