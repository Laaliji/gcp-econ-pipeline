terraform {
  required_version = ">= 1.5"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }

  # Optionnel : backend distant pour stocker le state (recommandé dès on
  # travailles avec CI/CD). Décommente et adapte une fois le bucket créé.
  # backend "gcs" {
  #   bucket = "econ-pipeline-tfstate"
  #   prefix = "terraform/state"
  # }
}

provider "google" {
  project = var.project_id
  region  = var.region
}