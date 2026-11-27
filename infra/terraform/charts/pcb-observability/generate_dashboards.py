"""Génère les tableaux de bord Grafana (JSON) de PCB Inspect.

Les dashboards sont décrits ici en Python puis écrits dans files/dashboards/ :
ils restent ainsi lisibles, relus en revue de code et versionnés (« dashboards as code »).
Usage : python generate_dashboards.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "files" / "dashboards"
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
NS = 'namespace="$namespace"'


def panel(title, targets, x, y, w=12, h=8, kind="timeseries", unit=None, ds=PROM, **extra):
    p = {
        "type": kind,
        "title": title,
        "datasource": ds,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [{"expr": e, "legendFormat": leg, "refId": chr(65 + i), "datasource": ds}
                    for i, (e, leg) in enumerate(targets)],
        "fieldConfig": {"defaults": {}, "overrides": []},
        "options": {},
    }
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    for k, v in extra.items():
        if k == "thresholds":
            p["fieldConfig"]["defaults"]["thresholds"] = {"mode": "absolute", "steps": v}
            p["fieldConfig"]["defaults"]["color"] = {"mode": "thresholds"}
        elif k in ("min", "max", "decimals"):
            p["fieldConfig"]["defaults"][k] = v
        else:
            p[k] = v
    return p


def stat(title, expr, x, y, w=6, h=5, unit="percentunit", thresholds=None, decimals=2):
    return panel(title, [(expr, "")], x, y, w, h, kind="stat", unit=unit, decimals=decimals,
                 thresholds=thresholds or [{"color": "green", "value": None}])


def dashboard(uid, title, panels, ns_default="pcb-prod"):
    return {
        "uid": uid,
        "title": title,
        "tags": ["pcb-inspect"],
        "timezone": "browser",
        "schemaVersion": 39,
        "refresh": "30s",
        "time": {"from": "now-1h", "to": "now"},
        "templating": {"list": [{
            "name": "namespace", "label": "Environnement", "type": "query", "datasource": PROM,
            "query": {"query": 'label_values(kube_namespace_created{namespace=~"pcb-.*"}, namespace)',
                      "refId": "ns"},
            "current": {"text": ns_default, "value": ns_default}, "refresh": 1,
        }]},
        "panels": panels,
    }


RED_YELLOW_GREEN = lambda low, mid: [  # noqa: E731
    {"color": "red", "value": None}, {"color": "orange", "value": low}, {"color": "green", "value": mid}]

api = dashboard("pcb-api-slo", "PCB Inspect — API & SLO", [
    stat("Disponibilité 30 j (SLO 99,5 %)", f"pcb:api_availability:ratio30d{{{NS}}}", 0, 0,
         thresholds=RED_YELLOW_GREEN(0.99, 0.995)),
    stat("Budget d'erreur restant (30 j)", f"pcb:api_error_budget:remaining30d{{{NS}}}", 6, 0,
         thresholds=RED_YELLOW_GREEN(0.1, 0.5)),
    stat("Requêtes < 250 ms (SLO 95 %)", f"pcb:api_latency_under_250ms:ratio1h{{{NS}}}", 12, 0,
         thresholds=RED_YELLOW_GREEN(0.9, 0.95)),
    stat("Pods API disponibles", f'kube_deployment_status_replicas_available{{deployment="backend",{NS}}}', 18, 0,
         unit="none", decimals=0),
    panel("Débit de requêtes par statut", [
        (f'sum by (status) (rate(http_requests_total{{job="backend",{NS}}}[1m]))', "{{status}}")], 0, 5, unit="reqps"),
    panel("Latence de l'API", [
        (f'histogram_quantile(0.50, sum by (le) (rate(http_request_duration_highr_seconds_bucket{{job="backend",{NS}}}[1m])))', "p50"),
        (f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_highr_seconds_bucket{{job="backend",{NS}}}[1m])))', "p95"),
        (f'histogram_quantile(0.99, sum by (le) (rate(http_request_duration_highr_seconds_bucket{{job="backend",{NS}}}[1m])))', "p99"),
    ], 12, 5, unit="s"),
    panel("Taux d'erreurs 5xx", [(f"1 - pcb:api_availability:ratio5m{{{NS}}}", "erreurs (5 min)")], 0, 13,
          unit="percentunit"),
    panel("Autoscaling : réplicas vs CPU", [
        (f'kube_horizontalpodautoscaler_status_current_replicas{{horizontalpodautoscaler="backend",{NS}}}', "réplicas"),
        (f'kube_horizontalpodautoscaler_spec_max_replicas{{horizontalpodautoscaler="backend",{NS}}}', "max"),
        (f'sum(rate(container_cpu_usage_seconds_total{{container="backend",{NS}}}[1m])) / '
         f'sum(kube_pod_container_resource_requests{{container="backend",resource="cpu",{NS}}})', "CPU / requests"),
    ], 12, 13),
    panel("Requêtes par route (top 10)", [
        (f'topk(10, sum by (method, handler) (rate(http_requests_total{{job="backend",{NS}}}[5m])))',
         "{{method}} {{handler}}")], 0, 21, w=24, unit="reqps"),
])

worker = dashboard("pcb-worker", "PCB Inspect — Traitements asynchrones & métier", [
    panel("Tâches traitées par type et résultat", [
        (f"sum by (task, result) (rate(pcb_worker_tasks_total{{{NS}}}[5m]))", "{{task}} · {{result}}")], 0, 0,
          unit="ops"),
    panel("Durée des tâches (p95)", [
        (f"histogram_quantile(0.95, sum by (task, le) (rate(pcb_worker_task_duration_seconds_bucket{{{NS}}}[5m])))",
         "{{task}}")], 12, 0, unit="s"),
    panel("Messages en attente dans RabbitMQ", [
        (f"sum(rabbitmq_queue_messages_ready{{{NS}}})", "prêts"),
        (f"sum(rabbitmq_queue_messages_unacked{{{NS}}})", "en cours")], 0, 8),
    panel("Photos téléversées / décisions d'expertise", [
        (f"sum(increase(pcb_uploads_total{{{NS}}}[1h]))", "photos (1 h)"),
        (f"sum by (decision) (increase(pcb_review_decisions_total{{{NS}}}[1h]))", "décisions {{decision}} (1 h)")],
          12, 8),
    panel("Stockage objet (Garage) : espace disque", [
        (f"sum(garage_local_disk_avail{{{NS}}})", "disponible"),
        (f"sum(garage_local_disk_total{{{NS}}})", "total"),
    ], 0, 16, unit="bytes"),
    panel("Journaux du worker", [(f'{{namespace="$namespace", container="worker"}}', "")], 12, 16,
          kind="logs", ds=LOKI),
])

security = dashboard("pcb-securite", "PCB Inspect — Sécurité", [
    panel("Échecs d'authentification", [
        (f"sum by (reason) (increase(pcb_auth_failures_total{{{NS}}}[5m]))", "{{reason}}")], 0, 0),
    panel("Refus d'accès (rôle insuffisant)", [(f"sum(increase(pcb_access_denied_total{{{NS}}}[5m]))", "refus")],
          12, 0),
    panel("Journal des événements de sécurité (Loki)", [
        ('{namespace="$namespace", category="security"} | json | line_format '
         '"{{.event}} user={{.user_id}} {{.email}} {{.client}} {{.path}} {{.decision}}"', "")],
          0, 8, w=24, h=12, kind="logs", ds=LOKI),
])

finops = dashboard("pcb-finops", "PCB Inspect — FinOps (ressources réservées vs consommées)", [
    panel("CPU : réservé (requests) vs consommé, par conteneur", [
        (f'sum by (container) (kube_pod_container_resource_requests{{resource="cpu",{NS}}})', "réservé {{container}}"),
        (f'sum by (container) (rate(container_cpu_usage_seconds_total{{container!="",{NS}}}[5m]))',
         "consommé {{container}}")], 0, 0, unit="cores"),
    panel("Mémoire : réservée vs consommée, par conteneur", [
        (f'sum by (container) (kube_pod_container_resource_requests{{resource="memory",{NS}}})',
         "réservée {{container}}"),
        (f'sum by (container) (container_memory_working_set_bytes{{container!="",{NS}}})',
         "consommée {{container}}")], 12, 0, unit="bytes"),
    stat("CPU réservé (namespace)", f'sum(kube_pod_container_resource_requests{{resource="cpu",{NS}}})', 0, 8,
         unit="cores"),
    stat("CPU consommé (namespace)", f'sum(rate(container_cpu_usage_seconds_total{{container!="",{NS}}}[5m]))', 6, 8,
         unit="cores"),
    stat("Mémoire réservée", f'sum(kube_pod_container_resource_requests{{resource="memory",{NS}}})', 12, 8,
         unit="bytes"),
    stat("Mémoire consommée", f'sum(container_memory_working_set_bytes{{container!="",{NS}}})', 18, 8,
         unit="bytes"),
    stat("Efficience CPU (consommé / réservé)",
         f'sum(rate(container_cpu_usage_seconds_total{{container!="",{NS}}}[5m])) / '
         f'sum(kube_pod_container_resource_requests{{resource="cpu",{NS}}})', 0, 13, w=12,
         thresholds=RED_YELLOW_GREEN(0.2, 0.5)),
    stat("Volumes persistants demandés",
         f'sum(kube_persistentvolumeclaim_resource_requests_storage_bytes{{{NS}}})', 12, 13, w=12, unit="bytes"),
])

OUT.mkdir(parents=True, exist_ok=True)
for d in (api, worker, security, finops):
    (OUT / f"{d['uid']}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False))
    print(f"écrit : {d['uid']}.json")
