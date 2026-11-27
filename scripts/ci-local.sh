#!/usr/bin/env bash
# Exécute le pipeline GitHub Actions en local avec « act » (même fichier .github/workflows/ci-cd.yml).
# Les secrets de déploiement (kubeconfig restreints générés par Terraform) sont passés via un
# fichier temporaire, jamais versionné.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="$ROOT/infra/terraform"
SECRETS="$(mktemp)"
trap 'rm -f "$SECRETS"' EXIT
{
  echo "KUBECONFIG_DEV_B64=$(base64 -w0 "$TF/.generated/kubeconfig-ci-dev")"
  echo "KUBECONFIG_PROD_B64=$(base64 -w0 "$TF/.generated/kubeconfig-ci-prod")"
  echo "DEV_ADMIN_PASSWORD=$(terraform -chdir="$TF" output -json bootstrap_admin_passwords | python3 -c 'import json,sys;print(json.load(sys.stdin)["dev"])')"
} > "$SECRETS"
cd "$ROOT"
exec act push \
  --secret-file "$SECRETS" \
  -P ubuntu-latest=catthehacker/ubuntu:act-24.04 \
  --network host \
  --container-options "--add-host=dev.pcb.localhost:127.0.0.1 --add-host=pcb.localhost:127.0.0.1" \
  "$@"
