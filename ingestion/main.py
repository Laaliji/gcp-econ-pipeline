"""
App FastAPI minimaliste exposée sur Cloud Run.
Cloud Scheduler appelle POST /run (avec un jeton OIDC) chaque semaine.
"""

import logging
import os

from fastapi import FastAPI, HTTPException

from world_bank_extractor import run as run_extraction

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="econ-ingestion-job")

BUCKET_NAME = os.environ.get("GCS_BUCKET_NAME", "econ-pipeline-raw")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/run")
def trigger_ingestion() -> dict:
    logger.info("Déclenchement de l'extraction sur le bucket %s", BUCKET_NAME)
    try:
        result = run_extraction(BUCKET_NAME)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Échec de l'extraction")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return result