variable "project_id" {
  description = "ID du projet GCP"
  type        = string
}

variable "region" {
  description = "Région GCP par défaut"
  type        = string
  default     = "europe-west1"
}

variable "raw_bucket_name" {
  description = "Nom du bucket GCS pour les données brutes (bronze)"
  type        = string
  default     = "econ-pipeline-raw"
}

variable "container_image" {
  description = "Image Docker complète du job d'ingestion (Artifact Registry)"
  type        = string
}

variable "scheduler_cron" {
  description = "Fréquence du job d'ingestion (format cron)"
  type        = string
  default     = "0 6 * * 1" # tous les lundis à 6h
}

variable "alert_email" {
  description = "Adresse email qui reçoit les alertes Cloud Monitoring en cas d'échec du pipeline"
  type        = string
}