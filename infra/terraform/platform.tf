# --------------------------------------------------------------------------
# Couche plateforme : réseau (Ingress + TLS), autoscaling, observabilité
# --------------------------------------------------------------------------

resource "kubernetes_namespace_v1" "platform" {
  for_each = toset(["ingress", "cert-manager", "monitoring"])
  metadata {
    name   = each.key
    labels = { "pcb-inspect/tier" = "platform" }
  }
}

resource "helm_release" "cert_manager" {
  name       = "cert-manager"
  repository = "https://charts.jetstack.io"
  chart      = "cert-manager"
  version    = "v1.21.3"
  namespace  = kubernetes_namespace_v1.platform["cert-manager"].metadata[0].name
  values     = [file("${path.module}/values/cert-manager.yaml")]
}

resource "helm_release" "platform_extras" {
  name       = "platform-extras"
  chart      = "${path.module}/charts/platform-extras"
  namespace  = kubernetes_namespace_v1.platform["cert-manager"].metadata[0].name
  depends_on = [helm_release.cert_manager]
}

resource "helm_release" "metrics_server" {
  name       = "metrics-server"
  repository = "https://kubernetes-sigs.github.io/metrics-server/"
  chart      = "metrics-server"
  version    = "3.14.0"
  namespace  = "kube-system"
  values     = [file("${path.module}/values/metrics-server.yaml")]
}

resource "random_password" "grafana_admin" {
  length  = 24
  special = false
}

resource "kubernetes_secret_v1" "grafana_admin" {
  metadata {
    name      = "grafana-admin"
    namespace = kubernetes_namespace_v1.platform["monitoring"].metadata[0].name
  }
  data = {
    "admin-user"     = "admin"
    "admin-password" = random_password.grafana_admin.result
  }
}

resource "helm_release" "kube_prometheus_stack" {
  name       = "kps"
  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "kube-prometheus-stack"
  version    = "94.1.0"
  namespace  = kubernetes_namespace_v1.platform["monitoring"].metadata[0].name
  values     = [file("${path.module}/values/kube-prometheus-stack.yaml")]
  timeout    = 900
  depends_on = [kubernetes_secret_v1.grafana_admin, helm_release.platform_extras]
}

resource "helm_release" "loki" {
  name       = "loki"
  repository = "https://grafana.github.io/helm-charts"
  chart      = "loki"
  version    = "7.7.0"
  namespace  = kubernetes_namespace_v1.platform["monitoring"].metadata[0].name
  values     = [file("${path.module}/values/loki.yaml")]
  timeout    = 600
}

resource "helm_release" "alloy" {
  name       = "alloy"
  repository = "https://grafana.github.io/helm-charts"
  chart      = "alloy"
  version    = "1.16.0"
  namespace  = kubernetes_namespace_v1.platform["monitoring"].metadata[0].name
  values     = [file("${path.module}/values/alloy.yaml")]
  depends_on = [helm_release.loki]
}

# Traefik après Prometheus : son ServiceMonitor nécessite les CRD de l'opérateur
resource "helm_release" "traefik" {
  name       = "traefik"
  repository = "https://traefik.github.io/charts"
  chart      = "traefik"
  version    = "43.0.0"
  namespace  = kubernetes_namespace_v1.platform["ingress"].metadata[0].name
  values     = [file("${path.module}/values/traefik.yaml")]
  depends_on = [helm_release.kube_prometheus_stack]
}

# Observabilité applicative : SLI/SLO, alertes et tableaux de bord (versionnés dans le dépôt)
resource "helm_release" "observability" {
  name       = "pcb-observability"
  chart      = "${path.module}/charts/pcb-observability"
  namespace  = kubernetes_namespace_v1.platform["monitoring"].metadata[0].name
  depends_on = [helm_release.kube_prometheus_stack]
}
