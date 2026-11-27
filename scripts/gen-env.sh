#!/usr/bin/env bash
# Génère un fichier .env local avec des secrets aléatoires (jamais versionné).
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then echo ".env existe déjà, rien à faire"; exit 0; fi
hex() { openssl rand -hex "$1"; }
cat > .env <<EOT
# Généré par scripts/gen-env.sh — NE PAS VERSIONNER
POSTGRES_PASSWORD=$(hex 24)
RABBITMQ_PASSWORD=$(hex 24)
JWT_SECRET=$(hex 32)
GARAGE_RPC_SECRET=$(hex 32)
GARAGE_ADMIN_TOKEN=$(hex 32)
S3_SSE_KEY=$(openssl rand -base64 32)
S3_BACKEND_KEY_ID=GK$(hex 12)
S3_BACKEND_SECRET=$(hex 32)
S3_WORKER_KEY_ID=GK$(hex 12)
S3_WORKER_SECRET=$(hex 32)
S3_BACKUP_KEY_ID=GK$(hex 12)
S3_BACKUP_SECRET=$(hex 32)
BOOTSTRAP_ADMIN_EMAIL=admin@pcb-inspect.fr
BOOTSTRAP_ADMIN_PASSWORD=$(hex 12)
EOT
chmod 600 .env
echo ".env généré (mot de passe admin initial : voir BOOTSTRAP_ADMIN_PASSWORD)"
