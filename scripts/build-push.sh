#!/usr/bin/env bash
# Construit et publie les trois images : ./scripts/build-push.sh <tag> [registre]
set -euo pipefail
TAG="${1:?tag}"
REGISTRY="${2:-localhost:5001}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
for svc in backend worker frontend; do
  img="${REGISTRY}/pcb-inspect/${svc}"
  docker build -t "${img}:${TAG}" -t "${img}:latest" "$ROOT/${svc}"
  docker push -q "${img}:${TAG}"
  docker push -q "${img}:latest"
done
