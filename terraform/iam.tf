# --- Service account dédié au job d'ingestion (Cloud Run) ---
resource "google_service_account" "ingestion" {
  account_id   = "sa-ingestion"
  display_name = "Service account - job d'ingestion econ-pipeline"
}

# Accès en écriture au bucket brut uniquement (pas storage.admin project-wide)
resource "google_storage_bucket_iam_member" "ingestion_write_raw" {
  bucket = google_storage_bucket.raw_data.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.ingestion.email}"
}

# Accès en écriture au dataset BigQuery brut uniquement
resource "google_bigquery_dataset_iam_member" "ingestion_write_raw_dataset" {
  dataset_id = google_bigquery_dataset.raw_econ.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.ingestion.email}"
}

resource "google_project_iam_member" "ingestion_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.ingestion.email}"
}

# --- Service account dédié à Cloud Scheduler ---
resource "google_service_account" "scheduler" {
  account_id   = "sa-scheduler"
  display_name = "Service account - Cloud Scheduler econ-pipeline"
}

# Autorisé uniquement à invoquer CE service Cloud Run précis
resource "google_cloud_run_v2_service_iam_member" "scheduler_invoke" {
  name     = google_cloud_run_v2_service.ingestion.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}