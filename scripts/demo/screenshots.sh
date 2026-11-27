#!/usr/bin/env bash
# Produit les captures d'écran du rapport dans docs/preuves/captures (image Playwright officielle).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TF="$ROOT/infra/terraform"
ADMIN=$(terraform -chdir="$TF" output -json bootstrap_admin_passwords | python3 -c "import json,sys;print(json.load(sys.stdin)['prod'])")
GRAFANA=$(terraform -chdir="$TF" output -raw grafana_admin_password)
mkdir -p "$ROOT/docs/preuves/captures"
docker run --rm --network host --ipc=host \
  --add-host pcb.localhost:127.0.0.1 --add-host grafana.pcb.localhost:127.0.0.1 \
  --add-host prometheus.pcb.localhost:127.0.0.1 \
  -v "$ROOT/scripts/demo/screenshots.py:/screenshots.py:ro" -v "$ROOT/docs/preuves/captures:/out" \
  -e APP_URL=https://pcb.localhost -e APP_PASSWORD='Demo-PCB-Inspect-2026!' -e ADMIN_PASSWORD="$ADMIN" \
  -e GRAFANA_PASSWORD="$GRAFANA" -e GRAFANA_RANGE="${GRAFANA_RANGE:-from=now-45m&to=now}" \
  --user "$(id -u):$(id -g)" -e HOME=/tmp \
  mcr.microsoft.com/playwright/python:v1.65.2-noble \
  sh -c "pip install -q --user playwright==1.65.2 2>/dev/null; python /screenshots.py"
