#!/usr/bin/env bash
# Démonstration de résilience : pendant qu'une sonde interroge l'API en continu,
#  1) suppression brutale d'un pod du back-end (auto-réparation par le ReplicaSet)
#  2) suppression du pod PostgreSQL (StatefulSet + volume persistant : aucune donnée perdue)
#  3) rolling update du back-end (redémarrage progressif sans interruption)
# Usage : scripts/demo/resilience-demo.sh [prod|dev]
set -euo pipefail
ENV="${1:-prod}"; NS="pcb-${ENV}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOST=$([ "$ENV" = prod ] && echo pcb.localhost || echo dev.pcb.localhost)
OUT="$ROOT/docs/preuves"; mkdir -p "$OUT"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# Toute la sortie est conservée dans un seul journal de preuve
exec > >(tee "$OUT/resilience-demo-run.log") 2>&1
URL="https://${HOST}/api/docs"   # route publique servie par le back-end

run() { echo; echo "=== $1"; }

run "1) Suppression d'un pod back-end"
"$ROOT/scripts/demo/probe.sh" "$URL" 40 "$TMP/pod.log" &
sleep 5
POD=$(kubectl -n "$NS" get pod -l app.kubernetes.io/name=backend -o name | head -1)
echo "suppression de $POD"; kubectl -n "$NS" delete "$POD" --wait=false
sleep 3; kubectl -n "$NS" get pods -l app.kubernetes.io/name=backend
wait

run "2) Suppression du pod PostgreSQL (persistance des données)"
BEFORE=$(kubectl -n "$NS" exec postgres-0 -- psql -U pcb -d pcb -tAc "select count(*) from inspections")
echo "inspections en base avant : $BEFORE"
kubectl -n "$NS" delete pod postgres-0
kubectl -n "$NS" wait --for=condition=ready pod/postgres-0 --timeout=120s
AFTER=$(kubectl -n "$NS" exec postgres-0 -- psql -U pcb -d pcb -tAc "select count(*) from inspections")
echo "inspections en base après redémarrage : $AFTER"
[ "$BEFORE" = "$AFTER" ] && echo "✔ aucune donnée perdue (PersistentVolume)"

run "3) Rolling update du back-end sous trafic"
"$ROOT/scripts/demo/probe.sh" "$URL" 60 "$TMP/rollout.log" &
sleep 3
kubectl -n "$NS" rollout restart deployment/backend
kubectl -n "$NS" rollout status deployment/backend --timeout=180s
wait
echo; echo "Journal complet : $OUT/resilience-demo-run.log"
