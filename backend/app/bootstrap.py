"""Crée le compte administrateur initial s'il n'existe pas (exécuté avec les migrations)."""

import logging

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.logging_conf import security_event, setup_logging
from app.models import Role, User
from app.security import hash_password


def main() -> None:
    s = get_settings()
    setup_logging(s.log_level)
    if not s.bootstrap_admin_email or not s.bootstrap_admin_password:
        logging.getLogger(__name__).warning("aucun compte admin initial configuré")
        return
    with SessionLocal() as db:
        email = s.bootstrap_admin_email.lower()
        if db.scalar(select(User).where(User.email == email)):
            return
        admin = User(
            email=email,
            full_name="Administrateur",
            password_hash=hash_password(s.bootstrap_admin_password),
            role=Role.ADMIN,
        )
        db.add(admin)
        db.commit()
        security_event("bootstrap_admin_created", user_id=admin.id)


if __name__ == "__main__":
    main()
