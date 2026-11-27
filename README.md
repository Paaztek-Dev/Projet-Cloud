# PCB Inspect — du code à la supervision

Plateforme de contrôle qualité visuel pour une usine de cartes électroniques : un opérateur envoie la
photo d'un composant, un expert la déclare **OK** ou **KO**, un rapport PDF est produit par lot.
Projet du bloc BC3. Le rapport se trouve dans [`docs/rapport/`](docs/rapport/) (`.docx` et `.pdf`).

```
backend/  worker/  frontend/   code + Dockerfiles (FastAPI, worker RabbitMQ, React)
infra/terraform/               cluster kind, registre, plateforme, données dev/prod
k8s/                           manifests de l'application (Kustomize)
.github/workflows/             pipeline CI/CD
scripts/                       build, déploiement, test de bout en bout, démos
docs/                          rapport, preuves, mesures FinOps
```

**Prérequis :** Docker, `terraform`, `kubectl`, `helm`, `kind` (et `act` pour le pipeline en local).
Ports libres : 80, 443, 5001, 8000, 8088.

## En local avec docker compose

```bash
./scripts/gen-env.sh                     # génère .env (secrets aléatoires, non versionné)
docker compose up -d --build --wait      # http://localhost:8088
```

## Sur Kubernetes, depuis zéro

```bash
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform apply   # cluster, plateforme, environnements dev et prod
./scripts/ci-local.sh                    # pipeline complet : tests, build, scan, déploiement dev puis prod
```

| Accès | Adresse | Identifiants |
|---|---|---|
| Application | https://pcb.localhost (dev : https://dev.pcb.localhost) | `admin@pcb-inspect.fr` / `terraform output -json bootstrap_admin_passwords` |
| Grafana | https://grafana.pcb.localhost | `admin` / `terraform output -raw grafana_admin_password` |

Les commandes `terraform output` se lancent depuis `infra/terraform`. Les certificats viennent d'une
autorité locale : le navigateur affiche un avertissement.
Tout supprimer : `terraform -chdir=infra/terraform destroy`.

**Démos :** `scripts/demo/hpa-demo.sh` (autoscaling), `scripts/demo/resilience-demo.sh` (résilience),
`docs/finops/cost_model.py` (coût).

