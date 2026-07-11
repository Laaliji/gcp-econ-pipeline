terraform {
  backend "gcs" {
    # ----------------------------------------------------------------
    # Remplacez ces valeurs ou passez-les via -backend-config en CLI:
    #   terraform init \
    #     -backend-config="bucket=YOUR_TFSTATE_BUCKET" \
    #     -backend-config="prefix=econ-pipeline/state"
    #
    # Le bucket doit exister AVANT de faire terraform init.
    # Créez-le une seule fois manuellement ou via bootstrap :
    #   gsutil mb -l europe-west1 gs://YOUR_TFSTATE_BUCKET
    #   gsutil versioning set on gs://YOUR_TFSTATE_BUCKET
    # ----------------------------------------------------------------
    bucket = "econ-pipeline-laaliji-tfstate"   # bucket dédié au state Terraform
    prefix = "econ-pipeline/state"
  }
}
