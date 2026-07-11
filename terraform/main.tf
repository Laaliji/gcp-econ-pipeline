# --- APIs nécessaires ---
resource "google_project_service" "apis" {
  for_each = toset([
    "run.googleapis.com",
    "cloudscheduler.googleapis.com",
    "bigquery.googleapis.com",
    "storage.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "monitoring.googleapis.com",
    "logging.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

# --- Couche bronze : Cloud Storage ---
resource "google_storage_bucket" "raw_data" {
  name                        = "${var.raw_bucket_name}-${var.project_id}"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true # pratique pour un projet de démo, à retirer en prod

  lifecycle_rule {
    condition {
      age = 90 # nettoyage automatique après 90 jours, reste dans le free tier
    }
    action {
      type = "Delete"
    }
  }
}

# --- BigQuery : dataset données brutes ---
resource "google_bigquery_dataset" "raw_econ" {
  dataset_id  = "raw_econ"
  location    = var.region
  description = "Données brutes ingérées depuis World Bank / HCP"
}

# --- BigQuery : dataset analytique (sorties dbt) ---
resource "google_bigquery_dataset" "analytics_econ" {
  dataset_id  = "analytics_econ"
  location    = var.region
  description = "Tables staging et marts produites par dbt"
}

# --- Artifact Registry : dépôt Docker ---
resource "google_artifact_registry_repository" "ingestion_repo" {
  repository_id = "econ-pipeline"
  format        = "DOCKER"
  location      = var.region
}

# --- Cloud Run : service d'ingestion ---
resource "google_cloud_run_v2_service" "ingestion" {
  name     = "econ-ingestion-job"
  location = var.region

  template {
    service_account = google_service_account.ingestion.email

    containers {
      image = var.container_image

      env {
        name  = "GCS_BUCKET_NAME"
        value = google_storage_bucket.raw_data.name
      }
    }

    scaling {
      max_instance_count = 1 # job ponctuel, pas de scaling nécessaire
    }
  }

  # Pas d'accès public : uniquement le service account du Scheduler
  ingress = "INGRESS_TRAFFIC_INTERNAL_ONLY"
}

# --- Cloud Scheduler : déclenche le job chaque semaine ---
resource "google_cloud_scheduler_job" "weekly_ingestion" {
  name      = "trigger-econ-ingestion"
  schedule  = var.scheduler_cron
  time_zone = "Africa/Casablanca"

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.ingestion.uri}/run"

    oidc_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}