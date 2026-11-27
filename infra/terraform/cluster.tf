# --------------------------------------------------------------------------
# Cluster Kubernetes local (kind) + registre d'images + chiffrement d'etcd
# --------------------------------------------------------------------------

locals {
  generated_dir = abspath("${path.module}/.generated")
}

# Clé de chiffrement des Secrets Kubernetes au repos dans etcd (ISO 27001 A.8.24)
resource "random_bytes" "etcd_key" {
  length = 32
}

resource "local_sensitive_file" "encryption_config" {
  filename        = "${local.generated_dir}/encryption/config.yaml"
  file_permission = "0600"
  content = yamlencode({
    apiVersion = "apiserver.config.k8s.io/v1"
    kind       = "EncryptionConfiguration"
    resources = [{
      resources = ["secrets"]
      providers = [
        { secretbox = { keys = [{ name = "key1", secret = random_bytes.etcd_key.base64 }] } },
        { identity = {} },
      ]
    }]
  })
}

# Les nœuds tirent les images de localhost:<port> depuis le conteneur du registre
resource "local_file" "registry_hosts" {
  filename = "${local.generated_dir}/certs.d/localhost:${var.registry_port}/hosts.toml"
  content  = <<-EOT
    [host."http://kind-registry:5000"]
  EOT
}

resource "kind_cluster" "this" {
  name           = var.cluster_name
  node_image     = var.node_image
  wait_for_ready = true

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    containerd_config_patches = [<<-EOT
      [plugins."io.containerd.grpc.v1.cri".registry]
        config_path = "/etc/containerd/certs.d"
    EOT
    ]

    node {
      role   = "control-plane"
      labels = { "ingress-ready" = "true" }

      # Ingress : ports 80/443 de la machine -> NodePorts de Traefik
      extra_port_mappings {
        container_port = 30080
        host_port      = 80
        listen_address = "127.0.0.1"
      }
      extra_port_mappings {
        container_port = 30443
        host_port      = 443
        listen_address = "127.0.0.1"
      }

      extra_mounts {
        host_path      = "${local.generated_dir}/encryption"
        container_path = "/etc/kubernetes/encryption"
        read_only      = true
      }
      extra_mounts {
        host_path      = "${local.generated_dir}/certs.d"
        container_path = "/etc/containerd/certs.d"
        read_only      = true
      }

      kubeadm_config_patches = [<<-EOT
        kind: ClusterConfiguration
        apiServer:
          extraArgs:
            - name: encryption-provider-config
              value: /etc/kubernetes/encryption/config.yaml
          extraVolumes:
            - name: encryption
              hostPath: /etc/kubernetes/encryption
              mountPath: /etc/kubernetes/encryption
              readOnly: true
              pathType: DirectoryOrCreate
      EOT
      ]
    }

    dynamic "node" {
      for_each = range(var.worker_count)
      content {
        role = "worker"
        extra_mounts {
          host_path      = "${local.generated_dir}/certs.d"
          container_path = "/etc/containerd/certs.d"
          read_only      = true
        }
      }
    }
  }

  depends_on = [local_sensitive_file.encryption_config, local_file.registry_hosts]
}

# Registre d'images local (équivalent d'un registre cloud type ECR/GHCR)
resource "docker_volume" "registry" {
  name = "kind-registry-data"
}

resource "docker_container" "registry" {
  name    = "kind-registry"
  image   = docker_image.registry.image_id
  restart = "always"

  ports {
    internal = 5000
    external = var.registry_port
    ip       = "127.0.0.1"
  }
  volumes {
    volume_name    = docker_volume.registry.name
    container_path = "/var/lib/registry"
  }
  # Réseau « kind » créé avec le cluster : les nœuds joignent le registre par son nom
  networks_advanced {
    name = "kind"
  }

  depends_on = [kind_cluster.this]
}

resource "docker_image" "registry" {
  name         = "registry:3"
  keep_locally = true
}

resource "local_sensitive_file" "kubeconfig" {
  filename        = "${local.generated_dir}/kubeconfig"
  content         = kind_cluster.this.kubeconfig
  file_permission = "0600"
}
