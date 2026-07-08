"""
Extrait des indicateurs socio-économiques depuis l'API World Bank
et dépose les résultats bruts (JSON) dans un bucket Cloud Storage.
"""

import json
import logging
from datetime import date, datetime
from typing import Any

import requests
from google.cloud import storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

WORLD_BANK_BASE_URL = "https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"

INDICATORS = {
    "NY.GDP.MKTP.CD": "gdp_current_usd",
    "NY.GDP.MKTP.KD.ZG": "gdp_growth_pct",
    "FP.CPI.TOTL.ZG": "inflation_pct",
    "SL.UEM.TOTL.ZS": "unemployment_pct",
    "SP.POP.TOTL": "population_total",
    "SP.POP.GROW": "population_growth_pct",
    "NE.TRD.GNFS.ZS": "trade_pct_gdp",
    "SE.ADT.LITR.ZS": "literacy_rate_pct",
}

COUNTRIES = ["MAR", "DZA", "TUN", "EGY"]
DATE_RANGE = "2000:2024"
PER_PAGE = 2000


def fetch_indicator(country: str, indicator_code: str) -> list[dict[str, Any]]:
    url = WORLD_BANK_BASE_URL.format(country=country, indicator=indicator_code)
    params = {"format": "json", "per_page": PER_PAGE, "date": DATE_RANGE}

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()

    if len(payload) < 2 or payload[1] is None:
        logger.warning("Aucune donnée pour %s / %s", country, indicator_code)
        return []

    return payload[1]


def extract_all() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for country in COUNTRIES:
        for indicator_code, indicator_name in INDICATORS.items():
            logger.info("Extraction %s / %s", country, indicator_code)
            raw_data = fetch_indicator(country, indicator_code)

            for entry in raw_data:
                if entry.get("value") is None:
                    continue
                records.append(
                    {
                        "country_code": entry["countryiso3code"],
                        "country_name": entry["country"]["value"],
                        "indicator_code": indicator_code,
                        "indicator_name": indicator_name,
                        "year": int(entry["date"]),
                        "value": entry["value"],
                        "extracted_at": datetime.utcnow().isoformat(),
                    }
                )

    return records


def upload_to_gcs(records: list[dict[str, Any]], bucket_name: str) -> str:
    client = storage.Client()
    bucket = client.bucket(bucket_name)

    today = date.today().isoformat()
    blob_path = f"date_ingestion={today}/source=world_bank/indicators.json"
    blob = bucket.blob(blob_path)

    ndjson = "\n".join(json.dumps(r) for r in records)
    blob.upload_from_string(ndjson, content_type="application/json")

    logger.info("Upload terminé : gs://%s/%s (%d lignes)", bucket_name, blob_path, len(records))
    return f"gs://{bucket_name}/{blob_path}"


def run(bucket_name: str) -> dict[str, Any]:
    records = extract_all()
    if not records:
        return {"status": "no_data", "records": 0}

    gcs_path = upload_to_gcs(records, bucket_name)
    return {"status": "success", "records": len(records), "gcs_path": gcs_path}


if __name__ == "__main__":
    import os

    bucket = os.environ.get("GCS_BUCKET_NAME", "econ-pipeline-raw")
    result = run(bucket)
    print(result)