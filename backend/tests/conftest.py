"""Tests de l'API : base SQLite temporaire, stockage objet et file de messages simulés."""

import io
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["JWT_SECRET"] = "secret-de-test-uniquement-0123456789"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import queue, storage  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "MotDePasseTest-2026"


class FakeStorage:
    def __init__(self):
        self.objects = {}

    def put_object(self, bucket, key, data, content_type):
        self.objects[(bucket, key)] = (data, content_type)

    def get_object(self, bucket, key):
        data, ctype = self.objects[(bucket, key)]

        class Body:
            def iter_chunks(self):
                yield data

        return Body(), ctype


@pytest.fixture(autouse=True)
def env(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    fake = FakeStorage()
    published = []
    monkeypatch.setattr(storage, "put_object", fake.put_object)
    monkeypatch.setattr(storage, "get_object", fake.get_object)
    monkeypatch.setattr(queue, "publish", lambda task, **p: published.append({"task": task, **p}))
    with SessionLocal() as db:
        for role in Role:
            db.add(
                User(
                    email=f"{role.value}@pcb-inspect.fr",
                    full_name=role.value,
                    password_hash=hash_password(PASSWORD),
                    role=role,
                )
            )
        db.commit()
    return {"storage": fake, "published": published}


@pytest.fixture
def client():
    return TestClient(app)


def login(client, role: str) -> dict:
    r = client.post("/api/auth/login", json={"email": f"{role}@pcb-inspect.fr", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def png_bytes() -> io.BytesIO:
    # Plus petite image PNG valide (1x1 pixel)
    return io.BytesIO(
        bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
        )
    )
