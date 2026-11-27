#!/usr/bin/env bash
# Déploie l'application dans un environnement : ./scripts/deploy.sh <dev|prod> <tag>
# Utilisé par la CI/CD (kubeconfig restreint « ci-deployer ») comme en manuel.
set -euo pipefail
ENV="${1:?environnement (dev|prod)}"
TAG="${2:?tag des images}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NS="pcb-${ENV}"

# Copie de travail de l'overlay pour y fixer les tags sans modifier le dépôt
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp -r "$ROOT/k8s" "$WORK/"
REGISTRY="${REGISTRY:-localhost:5001}"
sed -i -e "s/newTag: .*/newTag: ${TAG}/" -e "s|localhost:5001|${REGISTRY}|" "$WORK/k8s/overlays/${ENV}/kustomization.yaml"

echo "▶ Déploiement de ${TAG} dans ${NS}"
# Le Job de migration est immuable : on supprime l'exécution précédente
kubectl -n "$NS" delete job migrate --ignore-not-found --wait=true
kubectl apply -k "$WORK/k8s/overlays/${ENV}"

echo "▶ Migrations du schéma"
kubectl -n "$NS" wait --for=condition=complete job/migrate --timeout=180s

echo "▶ Rolling update"
for d in backend worker frontend; do
  kubectl -n "$NS" rollout status "deployment/${d}" --timeout=300s
done
echo "✔ ${TAG} déployé dans ${NS}"
