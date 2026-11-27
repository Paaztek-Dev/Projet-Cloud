#!/usr/bin/env bash
# Démonstration de la journalisation de sécurité : simulation d'une attaque par force brute
# (15 mots de passe erronés) puis vérification de l'alerte PCBAuthBruteForce et des journaux Loki.
set -euo pipefail
HOST="${1:-pcb.localhost}"
OUT="$(cd "$(dirname "$0")/../.." && pwd)/docs/preuves"; mkdir -p "$OUT"
for i in $(seq 1 15); do
  curl -sk -o /dev/null -w "%{http_code} " -X POST "https://${HOST}/api/auth/login" \
    -H 'Content-Type: application/json' -d "{\"email\":\"admin@pcb-inspect.fr\",\"password\":\"essai-$i\"}"
done; echo
echo "Attente de l'évaluation de l'alerte par Prometheus..."
for _ in $(seq 1 24); do
  state=$(curl -sk "https://prometheus.pcb.localhost/api/v1/alerts" | python3 -c "
import json,sys; a=[x for x in json.load(sys.stdin)['data']['alerts'] if x['labels']['alertname']=='PCBAuthBruteForce']
print(a[0]['state'] if a else 'inactive')")
  echo "$(date +%T) PCBAuthBruteForce : $state"
  [ "$state" = firing ] && break
  sleep 5
done | tee "$OUT/securite-alerte.log"
echo "Derniers événements de sécurité (Loki) :" | tee -a "$OUT/securite-alerte.log"
curl -sk -G "https://grafana.pcb.localhost/api/datasources/proxy/uid/loki/loki/api/v1/query_range" \
  -u "admin:$(terraform -chdir="$(dirname "$0")/../../infra/terraform" output -raw grafana_admin_password)" \
  --data-urlencode 'query={namespace="pcb-prod", category="security"}' --data-urlencode 'limit=5' \
  | python3 -c "
import json,sys
for s in json.load(sys.stdin)['data']['result']:
  for ts,line in s['values'][:5]: print(line)" | tee -a "$OUT/securite-alerte.log"
