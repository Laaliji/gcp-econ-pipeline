output "raw_bucket_url" {
  value = "gs://${google_storage_bucket.raw_data.name}"
}

output "cloud_run_url" {
  value = google_cloud_run_v2_service.ingestion.uri
}

output "raw_dataset" {
  value = google_bigquery_dataset.raw_econ.dataset_id
}

output "analytics_dataset" {
  value = google_bigquery_dataset.analytics_econ.dataset_id
}