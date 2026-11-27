terraform {
  required_version = ">= 1.9"

  required_providers {
    kind       = { source = "tehcyx/kind", version = "0.13.0" }
    docker     = { source = "kreuzwerker/docker", version = "4.7.0" }
    helm       = { source = "hashicorp/helm", version = "3.3.0" }
    kubernetes = { source = "hashicorp/kubernetes", version = "3.5.0" }
    random     = { source = "hashicorp/random", version = "3.9.1" }
    local      = { source = "hashicorp/local", version = "2.9.1" }
  }

  # État local (poste de travail). En contexte cloud/équipe : backend distant chiffré
  # avec verrouillage (ex. bucket S3 + verrou), car l'état contient des secrets.
  backend "local" {
    path = "terraform.tfstate"
  }
}
