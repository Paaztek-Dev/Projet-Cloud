# --------------------------------------------------------------------------
# Environnements applicatifs (dev, prod) : un namespace isolé chacun, avec sa
# propre couche données et ses propres secrets générés aléatoirement.
# --------------------------------------------------------------------------

resource "kubernetes_namespace_v1" "env" {
  for_each = var.environments
  metadata {
    name = "pcb-${each.key}"
    labels = {
      "pcb-inspect/environment" = each.key
      # Pod Security Admission : profil « restricted » imposé à tous les pods
      "pod-security.kubernetes.io/enforce" = "restricted"
      "pod-security.kubernetes.io/audit"   = "restricted"
    }
  }
}

# Secrets générés par Terraform : jamais écrits dans le dépôt
resource "random_password" "postgres" {
  for_each = var.environments
  length   = 32
  special  = false
}

resource "random_password" "rabbitmq" {
  for_each = var.environments
  length   = 32
  special  = false
}

resource "random_password" "jwt" {
  for_each = var.environments
  length   = 64
  special  = false
}

resource "random_password" "bootstrap_admin" {
  for_each = var.environments
  length   = 20
  special  = false
}

resource "random_bytes" "sse_key" {
  for_each = var.environments
  length   = 32
}

resource "random_bytes" "garage_rpc" {
  for_each = var.environments
  length   = 32
}

resource "random_password" "garage_admin" {
  for_each = var.environments
  length   = 48
  special  = false
}

locals {
  s3_services = ["backend", "worker", "backup"]
  s3_key_pairs = {
    for pair in setproduct(keys(var.environments), local.s3_services) : "${pair[0]}-${pair[1]}" => {
      env     = pair[0]
      service = pair[1]
    }
  }
}

# Clés d'accès S3 au format Garage (« GK » + 24 caractères hexadécimaux)
resource "random_id" "s3_key_id" {
  for_each    = local.s3_key_pairs
  byte_length = 12
}

resource "random_id" "s3_secret" {
  for_each    = local.s3_key_pairs
  byte_length = 32
}

resource "helm_release" "data" {
  for_each  = var.environments
  name      = "pcb-data"
  chart     = "${path.module}/charts/pcb-data"
  namespace = kubernetes_namespace_v1.env[each.key].metadata[0].name
  timeout   = 600

  values = [yamlencode({
    environment = each.key
    postgres    = { storage = each.value.postgres_size }
    garage      = { storage = each.value.garage_size, capacityBytes = 1000000000 }
    quota       = { cpu = each.value.quota_cpu, memory = each.value.quota_memory }
  })]

  set_sensitive = concat(
    [
      { name = "secrets.postgresPassword", value = random_password.postgres[each.key].result },
      { name = "secrets.rabbitmqPassword", value = random_password.rabbitmq[each.key].result },
      { name = "secrets.jwtSecret", value = random_password.jwt[each.key].result },
      { name = "secrets.sseKey", value = random_bytes.sse_key[each.key].base64 },
      { name = "secrets.garageRpcSecret", value = random_bytes.garage_rpc[each.key].hex },
      { name = "secrets.garageAdminToken", value = random_password.garage_admin[each.key].result },
      { name = "secrets.bootstrapAdminEmail", value = "admin@pcb-inspect.fr" },
      { name = "secrets.bootstrapAdminPassword", value = random_password.bootstrap_admin[each.key].result },
    ],
    flatten([for svc in local.s3_services : [
      { name = "secrets.keys.${svc}.id", value = "GK${random_id.s3_key_id["${each.key}-${svc}"].hex}" },
      { name = "secrets.keys.${svc}.secret", value = random_id.s3_secret["${each.key}-${svc}"].hex },
    ]])
  )

  depends_on = [helm_release.kube_prometheus_stack]
}

# kubeconfig restreint du compte « ci-deployer » (un par environnement), utilisé par la CI
data "kubernetes_secret_v1" "ci_token" {
  for_each = var.environments
  metadata {
    name      = "ci-deployer-token"
    namespace = kubernetes_namespace_v1.env[each.key].metadata[0].name
  }
  depends_on = [helm_release.data]
}

resource "local_sensitive_file" "ci_kubeconfig" {
  for_each        = var.environments
  filename        = "${local.generated_dir}/kubeconfig-ci-${each.key}"
  file_permission = "0600"
  content = yamlencode({
    apiVersion      = "v1"
    kind            = "Config"
    current-context = "ci-${each.key}"
    clusters = [{
      name = "pcb"
      cluster = {
        server                     = kind_cluster.this.endpoint
        certificate-authority-data = base64encode(kind_cluster.this.cluster_ca_certificate)
      }
    }]
    users = [{ name = "ci-deployer", user = { token = data.kubernetes_secret_v1.ci_token[each.key].data["token"] } }]
    contexts = [{
      name    = "ci-${each.key}"
      context = { cluster = "pcb", user = "ci-deployer", namespace = "pcb-${each.key}" }
    }]
  })
}
