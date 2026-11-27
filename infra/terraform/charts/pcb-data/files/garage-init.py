"""Initialisation idempotente de Garage via son API d'administration v2.

1. assigne le rôle de stockage au nœud (layout) ;
2. crée les buckets ;
3. importe une clé d'accès par service, avec des droits limités aux seuls
   buckets dont il a besoin (moindre privilège, ISO 27001 A.5.15 / A.8.3).

Variables : GARAGE_ADMIN_URL, GARAGE_ADMIN_TOKEN, STORAGE_CONFIG (fichier JSON)
ou STORAGE_CONFIG_JSON (contenu JSON) :
  {"buckets": ["pcb-images", ...],
   "keys": [{"name": "backend", "id": "GK...", "secret": "...", "grants": {"pcb-images": "rw"}}]}
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

URL = os.environ.get("GARAGE_ADMIN_URL", "http://garage:3903").rstrip("/")
TOKEN = os.environ["GARAGE_ADMIN_TOKEN"]


def call(method, path, body=None, ok=(200,)):
    req = urllib.request.Request(
        URL + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as res:  # noqa: S310 - URL interne maîtrisée
            return res.status, json.loads(res.read() or b"null")
    except urllib.error.HTTPError as e:
        if e.code in ok:
            return e.code, None
        raise RuntimeError(f"{method} {path} -> {e.code} {e.read()[:300]!r}") from None


def wait_ready():
    for _ in range(60):
        try:
            return call("GET", "/v2/GetClusterStatus")[1]
        except Exception:
            time.sleep(2)
    sys.exit("Garage injoignable")


def main():
    if "STORAGE_CONFIG_JSON" in os.environ:
        config = json.loads(os.environ["STORAGE_CONFIG_JSON"])
    else:
        with open(os.environ.get("STORAGE_CONFIG", "/config/storage.json")) as f:
            config = json.load(f)
    status = wait_ready()

    _, layout = call("GET", "/v2/GetClusterLayout")
    if not layout["roles"]:
        node = status["nodes"][0]["id"]
        capacity = int(os.environ.get("GARAGE_CAPACITY_BYTES", 10 * 1024**3))
        call("POST", "/v2/UpdateClusterLayout", {"roles": [{"id": node, "zone": "dc1", "capacity": capacity, "tags": []}]})
        call("POST", "/v2/ApplyClusterLayout", {"version": layout["version"] + 1})
        print(f"layout appliqué sur le nœud {node[:16]}")

    bucket_ids = {}
    for name in config["buckets"]:
        code, info = call("GET", f"/v2/GetBucketInfo?globalAlias={name}", ok=(200, 404))
        if code == 404:
            _, info = call("POST", "/v2/CreateBucket", {"globalAlias": name})
            print(f"bucket créé : {name}")
        bucket_ids[name] = info["id"]

    for key in config["keys"]:
        code, _ = call("GET", f"/v2/GetKeyInfo?id={key['id']}", ok=(200, 400, 404))
        if code != 200:
            call("POST", "/v2/ImportKey", {"accessKeyId": key["id"], "secretAccessKey": key["secret"], "name": key["name"]})
            print(f"clé importée : {key['name']}")
        for bucket, perms in key["grants"].items():
            call(
                "POST",
                "/v2/AllowBucketKey",
                {
                    "bucketId": bucket_ids[bucket],
                    "accessKeyId": key["id"],
                    "permissions": {"read": "r" in perms, "write": "w" in perms, "owner": False},
                },
            )
        print(f"droits appliqués : {key['name']} -> {key['grants']}")
    print("initialisation du stockage objet terminée")


if __name__ == "__main__":
    main()
