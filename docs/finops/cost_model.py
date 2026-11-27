"""Modèle de coût FinOps : équivalent cloud (Scaleway, région fr-par) de la plateforme.

Les ressources sont MESURÉES sur le cluster via Prometheus (requests Kubernetes et
consommation réelle), puis converties en nœuds et en euros avec la grille tarifaire
publique de Scaleway (API catalogue, relevée le 26/11/2026, prix HT).

Usage : python3 docs/finops/cost_model.py [libellé]   -> écrit docs/finops/cout-<libellé>.json
"""

import json
import math
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PROM = "https://prometheus.pcb.localhost/api/v1/query"
CTX = ssl._create_unverified_context()  # noqa: S323 - CA locale
HOURS = 730  # heures par mois

# Grille Scaleway fr-par (€ HT) — source : api.scaleway.com/product-catalog/v2alpha1/public-catalog/products
# Types de nœuds candidats : (vCPU, Go de RAM, €/heure)
NODE_TYPES = {
    "PLAY2-NANO": (2, 4, 0.02754),
    "PLAY2-MICRO": (4, 8, 0.05508),
    "PRO2-XXS": (2, 8, 0.0561),
    "POP2-2C-8G": (2, 8, 0.0735),
}
PRICE = {
    "kapsule_mutualized_h": 0.0,  # plan de contrôle mutualisé gratuit
    "block_gb_h": 0.00013,  # Block Storage 5K IOPS
    "object_gb_h": 0.000022,  # Object Storage Standard Multi-AZ
    "registry_gb_h": 0.000037,  # Container Registry (stockage privé)
    "lb_s_h": 0.023,  # Load Balancer LB-S
    "lb_ip_h": 0.005,  # IP du Load Balancer
}
# Capacité allouable d'un nœud : réservations kubelet/système déduites (~0,2 vCPU, ~20 % de la RAM)
def allocatable(vcpu, ram_gb):
    return vcpu - 0.2, ram_gb * 0.8 - 0.3


# Marge de capacité : absorber l'autoscaling (jusqu'à 6 pods d'API) et les déploiements (maxSurge)
HEADROOM = 1.25
# Plan de contrôle géré par le fournisseur (Kapsule) : ces pods de kind ne sont pas facturés
CONTROL_PLANE = 'pod!~"kube-apiserver.*|etcd.*|kube-controller-manager.*|kube-scheduler.*"'


def choose_nodes(cpu, mem_gb):
    """Configuration la moins chère (au moins 2 nœuds pour la haute disponibilité)."""
    best = None
    for name, (vcpu, ram, price) in NODE_TYPES.items():
        a_cpu, a_mem = allocatable(vcpu, ram)
        n = max(2, math.ceil(cpu * HEADROOM / a_cpu), math.ceil(mem_gb * HEADROOM / a_mem))
        cost = n * price * HOURS
        if best is None or cost < best[2]:
            best = (name, n, cost)
    return best
# Hypothèses d'usage métier (justifiées dans le rapport)
OBJECT_GB = 100  # ~ 1 an de photos (2 000 photos/jour x 150 Ko) + rapports + sauvegardes
REGISTRY_GB = 3  # ~ 10 versions conservées x 3 images (~ 222 Mo compressés par version)


def q(expr: str) -> list:
    url = PROM + "?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, context=CTX, timeout=20) as r:  # noqa: S310
        return json.load(r)["data"]["result"]


def by_ns(expr: str) -> dict:
    return {r["metric"].get("namespace", "?"): float(r["value"][1]) for r in q(expr)}


def main(label: str) -> None:
    ns_filter = f'namespace=~"pcb-.*|monitoring|ingress|cert-manager|kube-system",{CONTROL_PLANE}'
    cpu_req = by_ns(f'sum by (namespace) (kube_pod_container_resource_requests{{resource="cpu",{ns_filter}}}'
                    f' * on (namespace, pod) group_left() (kube_pod_status_phase{{phase="Running"}} == 1))')
    mem_req = by_ns(f'sum by (namespace) (kube_pod_container_resource_requests{{resource="memory",{ns_filter}}}'
                    f' * on (namespace, pod) group_left() (kube_pod_status_phase{{phase="Running"}} == 1))')
    cpu_use = by_ns(f'sum by (namespace) (rate(container_cpu_usage_seconds_total{{container!="",{ns_filter}}}[5m]))')
    mem_use = by_ns(f'sum by (namespace) (container_memory_working_set_bytes{{container!="",{ns_filter}}})')
    pvc = by_ns('sum by (namespace) (kube_persistentvolumeclaim_resource_requests_storage_bytes)')

    total_cpu = sum(cpu_req.values())
    total_mem_gb = sum(mem_req.values()) / 1e9
    node_type, nodes, node_cost = choose_nodes(total_cpu, total_mem_gb)
    pvc_gb = sum(pvc.values()) / 1e9

    lines = {
        f"Nœuds ({nodes} x {node_type})": node_cost,
        "Plan de contrôle Kapsule (mutualisé)": 0.0,
        "Volumes persistants (Block 5K)": pvc_gb * PRICE["block_gb_h"] * HOURS,
        "Stockage objet (Multi-AZ)": OBJECT_GB * PRICE["object_gb_h"] * HOURS,
        "Registre d'images": REGISTRY_GB * PRICE["registry_gb_h"] * HOURS,
        "Load Balancer LB-S + IP": (PRICE["lb_s_h"] + PRICE["lb_ip_h"]) * HOURS,
    }
    result = {
        "label": label,
        "par_namespace": {
            ns: {
                "cpu_requests": round(cpu_req.get(ns, 0), 3),
                "cpu_utilise": round(cpu_use.get(ns, 0), 3),
                "mem_requests_go": round(mem_req.get(ns, 0) / 1e9, 2),
                "mem_utilisee_go": round(mem_use.get(ns, 0) / 1e9, 2),
            }
            for ns in sorted(set(cpu_req) | set(mem_req))
        },
        "total_cpu_requests": round(total_cpu, 2),
        "total_mem_requests_go": round(total_mem_gb, 2),
        "total_cpu_utilise": round(sum(cpu_use.values()), 2),
        "total_mem_utilisee_go": round(sum(mem_use.values()) / 1e9, 2),
        "pvc_go": round(pvc_gb, 1),
        "noeuds": nodes,
        "type_noeud": node_type,
        "cout_mensuel_eur": {k: round(v, 2) for k, v in lines.items()},
        "total_mensuel_eur": round(sum(lines.values()), 2),
    }
    out = Path(__file__).parent / f"cout-{label}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))

    print(f"== {label}")
    print(f"{'namespace':14} {'CPU réservé':>12} {'CPU utilisé':>12} {'Mém. réservée':>14} {'Mém. utilisée':>14}")
    for ns, v in result["par_namespace"].items():
        print(f"{ns:14} {v['cpu_requests']:12.2f} {v['cpu_utilise']:12.2f} "
              f"{v['mem_requests_go']:12.2f} Go {v['mem_utilisee_go']:11.2f} Go")
    print(f"TOTAL réservé : {total_cpu:.2f} vCPU / {total_mem_gb:.2f} Go  ->  {nodes} x {node_type}")
    print(f"TOTAL consommé : {result['total_cpu_utilise']:.2f} vCPU / {result['total_mem_utilisee_go']:.2f} Go")
    for k, v in lines.items():
        print(f"  {k:40} {v:8.2f} €/mois")
    print(f"  {'TOTAL':40} {result['total_mensuel_eur']:8.2f} €/mois HT")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mesure")
