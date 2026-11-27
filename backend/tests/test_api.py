from tests.conftest import login, png_bytes


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_login_refuse_mauvais_mot_de_passe(client):
    r = client.post("/api/auth/login", json={"email": "expert@pcb-inspect.fr", "password": "faux"})
    assert r.status_code == 401


def test_routes_protegees_sans_jeton(client):
    assert client.get("/api/lots").status_code == 401
    r = client.get("/api/lots", headers={"Authorization": "Bearer jeton-invalide"})
    assert r.status_code == 401


def _create_lot(client, headers, of="OF-2026-001"):
    r = client.post(
        "/api/lots",
        headers=headers,
        json={"order_number": of, "board_reference": "CTRL-MOTEUR-V3", "production_line": "CMS-1"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_parcours_complet_operateur_expert(client, env):
    op = login(client, "operator")
    lot_id = _create_lot(client, op)

    # L'opérateur téléverse une photo : stockée en objet + tâche miniature publiée
    r = client.post(
        f"/api/lots/{lot_id}/inspections",
        headers=op,
        data={"component_ref": "u12"},
        files={"image": ("u12.png", png_bytes(), "image/png")},
    )
    assert r.status_code == 201, r.text
    insp = r.json()
    assert insp["component_ref"] == "U12" and insp["status"] == "pending"
    assert len(env["storage"].objects) == 1
    assert env["published"][0]["task"] == "thumbnail"

    # L'opérateur ne peut pas valider
    assert client.post(f"/api/inspections/{insp['id']}/review", headers=op, json={"decision": "ok"}).status_code == 403

    # L'expert voit la file d'attente puis rend un KO (commentaire obligatoire)
    ex = login(client, "expert")
    pending = client.get("/api/inspections?status=pending", headers=ex).json()
    assert [i["id"] for i in pending] == [insp["id"]]
    assert client.post(f"/api/inspections/{insp['id']}/review", headers=ex, json={"decision": "ko"}).status_code == 422
    r = client.post(
        f"/api/inspections/{insp['id']}/review", headers=ex, json={"decision": "ko", "comment": "Pont de soudure"}
    )
    assert r.json()["status"] == "ko"
    # Une décision ne peut pas être modifiée
    assert client.post(f"/api/inspections/{insp['id']}/review", headers=ex, json={"decision": "ok"}).status_code == 409

    # Synthèse du lot
    lots = client.get("/api/lots", headers=op).json()
    assert lots[0]["total"] == 1 and lots[0]["ko"] == 1 and lots[0]["pending"] == 0

    # Image récupérable via l'API (authentifiée)
    r = client.get(f"/api/inspections/{insp['id']}/image", headers=ex)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


def test_upload_refuse_type_non_image(client):
    op = login(client, "operator")
    lot_id = _create_lot(client, op)
    r = client.post(
        f"/api/lots/{lot_id}/inspections",
        headers=op,
        data={"component_ref": "C3"},
        files={"image": ("script.sh", b"#!/bin/sh", "text/x-shellscript")},
    )
    assert r.status_code == 415


def test_demande_de_rapport_asynchrone(client, env):
    op = login(client, "operator")
    lot_id = _create_lot(client, op)
    r = client.post(f"/api/lots/{lot_id}/reports", headers=op)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert env["published"][-1] == {"task": "report", "report_id": r.json()["id"], "lot_id": lot_id}


def test_ordre_de_fabrication_unique(client):
    op = login(client, "operator")
    _create_lot(client, op, "OF-X")
    r = client.post(
        "/api/lots", headers=op, json={"order_number": "OF-X", "board_reference": "B", "production_line": "L"}
    )
    assert r.status_code == 409


def test_gestion_des_comptes_reservee_admin(client):
    ex = login(client, "expert")
    body = {"email": "new@pcb-inspect.fr", "full_name": "N", "password": "UnMotDePasseLong!", "role": "operator"}
    assert client.post("/api/users", headers=ex, json=body).status_code == 403
    ad = login(client, "admin")
    assert client.post("/api/users", headers=ad, json=body).status_code == 201
