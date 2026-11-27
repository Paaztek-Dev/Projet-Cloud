from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.logging_conf import security_event
from app.models import Role, User
from app.schemas import LoginIn, TokenOut, UserIn, UserOut
from app.security import (
    AUTH_FAILURES,
    create_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    client = request.client.host if request.client else None
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        AUTH_FAILURES.labels("bad_credentials").inc()
        security_event("login_failed", email=body.email.lower(), client=client)
        # Message identique quel que soit le motif : pas d'énumération de comptes
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiants invalides")
    security_event("login_success", user_id=user.id, role=user.role.value, client=client)
    return TokenOut(access_token=create_token(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles(Role.ADMIN))):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), admin: User = Depends(require_roles(Role.ADMIN))):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Adresse déjà utilisée")
    user = User(
        email=email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    db.commit()
    security_event("user_created", by=admin.id, user_id=user.id, role=user.role.value)
    return user
