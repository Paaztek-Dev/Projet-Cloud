variable "cluster_name" {
  description = "Nom du cluster kind"
  type        = string
  default     = "pcb"
}

variable "node_image" {
  description = "Image des nœuds kind (version de Kubernetes)"
  type        = string
  default     = "kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5"
}

variable "worker_count" {
  description = "Nombre de nœuds workers"
  type        = number
  default     = 2
}

variable "registry_port" {
  description = "Port local du registre d'images (127.0.0.1:<port>)"
  type        = number
  default     = 5001
}

variable "base_domain" {
  description = "Domaine local des applications (*.localhost résout vers 127.0.0.1)"
  type        = string
  default     = "pcb.localhost"
}

variable "environments" {
  description = "Environnements applicatifs (un namespace chacun, séparation ISO 27001 A.8.31)"
  type = map(object({
    host            = string
    postgres_size   = string
    garage_size     = string
    quota_cpu       = string
    quota_memory    = string
    backup_schedule = string
  }))
  default = {
    dev = {
      host            = "dev.pcb.localhost"
      postgres_size   = "1Gi"
      garage_size     = "2Gi"
      quota_cpu       = "3"
      quota_memory    = "4Gi"
      backup_schedule = "0 */6 * * *"
    }
    prod = {
      host            = "pcb.localhost"
      postgres_size   = "5Gi"
      garage_size     = "10Gi"
      quota_cpu       = "6"
      quota_memory    = "8Gi"
      backup_schedule = "0 2 * * *"
    }
  }
}
