"""Test de bout en bout du parcours métier (docker compose ou Kubernetes).

Usage : BASE_URL=http://localhost:8088 ADMIN_EMAIL=... ADMIN_PASSWORD=... python scripts/smoke-test.py
Options : INSECURE=1 pour accepter le certificat auto-signé de l'Ingress local.
Le script n'utilise que la bibliothèque standard.
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("BASE_URL", "http://localhost:8088").rstrip("/")
CTX = ssl._create_unverified_context() if os.environ.get("INSECURE") else None  # noqa: S323 - CA locale
IMAGES = sorted((Path(__file__).parent / "sample-images").glob("*.jpg"))
PWD = "Demo-PCB-Inspect-2026!"


def req(method, path, token=None, json_body=None, data=None, ctype=None, expect=(200, 201, 202)):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if json_body is not None:
        data, ctype = json.dumps(json_body).encode(), "application/json"
    if ctype:
        headers["Content-Type"] = ctype
    r = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(r, context=CTX, timeout=30) as res:  # noqa: S310
            body = res.read()
            return res.status, (json.loads(body) if res.headers.get_content_type() == "application/json" else body)
    except urllib.error.HTTPError as e:
        if e.code in expect:
            return e.code, None
        raise SystemExit(f"ÉCHEC {method} {path} -> {e.code} {e.read()[:200]!r}") from None


def login(email, password):
    return req("POST", "/api/auth/login", json_body={"email": email, "password": password})[1]["access_token"]


def multipart(fields: dict, file_field: str, path: Path):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{path.name}"\r\n'
        "Content-Type: image/jpeg\r\n\r\n".encode()
        + path.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def step(msg):
    print(f"  ✔ {msg}")


def main():
    print(f"Test de bout en bout sur {BASE}")
    admin = login(os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"])
    step("connexion administrateur")
    for role in ("operator", "expert"):
        body = {"email": f"{role}@pcb-inspect.fr", "full_name": f"Démo {role}", "password": PWD, "role": role}
        req("POST", "/api/users", admin, json_body=body, expect=(201, 409))
    op, ex = login("operator@pcb-inspect.fr", PWD), login("expert@pcb-inspect.fr", PWD)
    step("comptes opérateur et expert disponibles")

    of = f"OF-{time.strftime('%Y%m%d-%H%M%S')}"
    _, lot = req("POST", "/api/lots", op, json_body={"order_number": of, "board_reference": "CTRL-MOTEUR-V3",
                                                      "production_line": "CMS-1"})
    step(f"lot {of} créé (id {lot['id']})")

    ids = []
    for i, img in enumerate(IMAGES, start=1):
        data, ctype = multipart({"component_ref": f"U{i}"}, "image", img)
        _, insp = req("POST", f"/api/lots/{lot['id']}/inspections", op, data=data, ctype=ctype)
        ids.append((insp["id"], img.stem))
    step(f"{len(ids)} photos téléversées (stockage objet)")

    deadline = time.time() + 60
    while time.time() < deadline:
        items = req("GET", f"/api/lots/{lot['id']}/inspections", op)[1]
        if all(i["has_thumbnail"] for i in items):
            break
        time.sleep(1)
    else:
        raise SystemExit("ÉCHEC : miniatures non générées par le worker en 60 s")
    step("miniatures générées par le worker (traitement asynchrone)")

    for insp_id, name in ids:
        defect = name.split("-", 2)[2] if name.count("-") >= 2 else None
        decision = {"decision": "ko", "comment": f"Défaut détecté : {defect}"} if defect else {"decision": "ok"}
        req("POST", f"/api/inspections/{insp_id}/review", ex, json_body=decision)
    step("décisions OK/KO de l'expert enregistrées")

    _, report = req("POST", f"/api/lots/{lot['id']}/reports", op)
    deadline = time.time() + 60
    while time.time() < deadline:
        reports = req("GET", f"/api/lots/{lot['id']}/reports", op)[1]
        current = next(r for r in reports if r["id"] == report["id"])
        if current["status"] != "queued":
            break
        time.sleep(1)
    if current["status"] != "done":
        raise SystemExit(f"ÉCHEC : rapport {current['status']}")
    _, pdf = req("GET", f"/api/reports/{report['id']}/file", op)
    assert pdf[:4] == b"%PDF", "le rapport n'est pas un PDF"
    step(f"rapport PDF généré par le worker et téléchargé ({len(pdf)} octets)")

    status, _ = req("POST", f"/api/inspections/{ids[0][0]}/review", op, json_body={"decision": "ok"}, expect=(403,))
    assert status == 403
    step("contrôle d'accès : un opérateur ne peut pas valider (403)")
    print("Parcours complet validé.")


if __name__ == "__main__":
    sys.exit(main())
