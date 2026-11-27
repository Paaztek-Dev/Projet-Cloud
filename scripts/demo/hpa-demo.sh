#!/usr/bin/env bash
# Démonstration de l'autoscaling horizontal : charge k6 + suivi du HPA et des pods.
# Usage : scripts/demo/hpa-demo.sh [prod|dev]   (KUBECONFIG administrateur requis)
set -euo pipefail
ENV="${1:-prod}"; NS="pcb-${ENV}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOST=$([ "$ENV" = prod ] && echo pcb.localhost || echo dev.pcb.localhost)
OUT="$ROOT/docs/preuves"; mkdir -p "$OUT"
PASS=$(terraform -chdir="$ROOT/infra/terraform" output -json bootstrap_admin_passwords | python3 -c "import json,sys;print(json.load(sys.stdin)['$ENV'])")

# Suivi du HPA toutes les 10 s pendant le test
( while true; do
    echo "$(date +%T) $(kubectl -n "$NS" get hpa backend --no-headers | awk '{print "cpu="$4, "min="$5, "max="$6, "réplicas="$7}')"
    sleep 10
  done ) > "$OUT/hpa-${ENV}.log" &
WATCH=$!
trap 'kill $WATCH 2>/dev/null' EXIT

docker run --rm --network host --add-host "${HOST}:127.0.0.1" -v "$ROOT/scripts/demo:/scripts:ro" \
  -e BASE_URL="https://${HOST}" -e EMAIL=admin@pcb-inspect.fr -e PASSWORD="$PASS" \
  grafana/k6:1.5.0 run --quiet /scripts/load-test.js | tee "$OUT/k6-${ENV}.log"

echo "Évolution du HPA :"; cat "$OUT/hpa-${ENV}.log"
