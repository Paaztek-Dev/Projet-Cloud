#!/usr/bin/env bash
# Sonde de disponibilité : une requête API toutes les 100 ms, compte les échecs.
# Usage : scripts/demo/probe.sh <url> <durée_s> <fichier_log>
URL="$1"; DURATION="$2"; LOG="$3"
end=$(( $(date +%s) + DURATION )); ok=0; ko=0
while [ "$(date +%s)" -lt "$end" ]; do
  code=$(curl -sk -o /dev/null -m 2 -w '%{http_code}' "$URL" || echo 000)
  if [ "$code" = 200 ]; then ok=$((ok+1)); else ko=$((ko+1)); echo "$(date +%T.%3N) ÉCHEC HTTP $code" >> "$LOG"; fi
  sleep 0.1
done
echo "requêtes OK=$ok  échecs=$ko  disponibilité=$(python3 -c "print(f'{100*$ok/max(1,$ok+$ko):.2f} %')")" | tee -a "$LOG"
