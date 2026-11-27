output "kubeconfig_path" {
  description = "kubeconfig administrateur du cluster (export KUBECONFIG=...)"
  value       = local_sensitive_file.kubeconfig.filename
}

output "registry" {
  description = "Registre d'images local"
  value       = "localhost:${var.registry_port}"
}

output "urls" {
  description = "Points d'accès (HTTPS, certificat signé par la CA locale)"
  value = merge(
    { for env, cfg in var.environments : "app-${env}" => "https://${cfg.host}" },
    {
      grafana      = "https://grafana.pcb.localhost"
      prometheus   = "https://prometheus.pcb.localhost"
      alertmanager = "https://alertmanager.pcb.localhost"
    }
  )
}

output "grafana_admin_password" {
  value     = random_password.grafana_admin.result
  sensitive = true
}

output "bootstrap_admin_passwords" {
  description = "Mot de passe du compte admin@pcb-inspect.fr initial, par environnement"
  value       = { for env, _ in var.environments : env => random_password.bootstrap_admin[env].result }
  sensitive   = true
}
