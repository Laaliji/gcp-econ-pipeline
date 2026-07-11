# ─────────────────────────────────────────────────────────────────────────────
# Cloud Monitoring : observabilité du pipeline econ-ingestion-job
# ─────────────────────────────────────────────────────────────────────────────

# --- Canal de notification : email ---
# Remplacez l'adresse email dans variables.tf ou via -var="alert_email=..."
resource "google_monitoring_notification_channel" "email_alert" {
  display_name = "Econ Pipeline — Email Alert"
  type         = "email"

  labels = {
    email_address = var.alert_email
  }
}

# --- Métrique basée sur les logs : erreurs Cloud Run ---
# Capte toute ligne de log de niveau ERROR ou CRITICAL produite par le service
resource "google_logging_metric" "cloud_run_errors" {
  name        = "econ_pipeline/cloud_run_job_errors"
  description = "Nombre d'erreurs (ERROR/CRITICAL) produites par econ-ingestion-job"

  filter = <<-EOT
    resource.type="cloud_run_revision"
    resource.labels.service_name="${google_cloud_run_v2_service.ingestion.name}"
    severity>=ERROR
  EOT

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    display_name = "Cloud Run Job Errors"
  }
}

# --- Politique d'alerte : déclenche si ≥ 1 erreur en 10 minutes ---
resource "google_monitoring_alert_policy" "cloud_run_job_failure" {
  display_name = "Econ Pipeline — Cloud Run Job Failure"
  combiner     = "OR"
  enabled      = true

  conditions {
    display_name = "Erreur dans econ-ingestion-job"

    condition_threshold {
      filter = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.cloud_run_errors.name}\" AND resource.type=\"cloud_run_revision\""

      aggregations {
        alignment_period     = "600s" # fenêtre de 10 minutes
        per_series_aligner   = "ALIGN_RATE"
        cross_series_reducer = "REDUCE_SUM"
      }

      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s" # alerte immédiate dès le premier écart
    }
  }

  notification_channels = [
    google_monitoring_notification_channel.email_alert.name,
  ]

  alert_strategy {
    auto_close = "604800s" # fermeture automatique après 7 jours sans nouvelle alerte
  }

  documentation {
    content   = <<-EOT
      ## Econ Pipeline — Erreur détectée

      Le job d'ingestion **econ-ingestion-job** (Cloud Run) a produit au moins une erreur.

      ### Actions recommandées
      1. Consultez les logs : Cloud Console → Cloud Run → econ-ingestion-job → Logs
      2. Vérifiez l'état du bucket GCS : `gs://${var.raw_bucket_name}-${var.project_id}`
      3. Vérifiez la table BigQuery : `raw_econ.world_bank_indicators`
      4. Re-déclenchez manuellement si nécessaire : Cloud Scheduler → trigger-econ-ingestion

      ### Runbook
      https://github.com/YOUR_ORG/gcp-econ-pipeline/wiki/Runbook
    EOT
    mime_type = "text/markdown"
  }
}

# --- Dashboard Cloud Monitoring : vue d'ensemble du pipeline ---
resource "google_monitoring_dashboard" "pipeline_overview" {
  dashboard_json = jsonencode({
    displayName = "Econ Pipeline — Overview"
    gridLayout = {
      widgets = [
        {
          title = "Cloud Run — Erreurs (10 min)"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.cloud_run_errors.name}\""
                  aggregation = {
                    alignmentPeriod  = "600s"
                    perSeriesAligner = "ALIGN_RATE"
                  }
                }
              }
              plotType = "LINE"
            }]
          }
        },
        {
          title = "Cloud Run — Instances actives"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "metric.type=\"run.googleapis.com/container/instance_count\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.ingestion.name}\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_MEAN"
                  }
                }
              }
              plotType = "LINE"
            }]
          }
        }
      ]
    }
  })
}
