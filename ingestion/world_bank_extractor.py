"""
Extrait des indicateurs socio-économiques depuis l'API World Bank,
dépose les résultats bruts (JSON) dans Cloud Storage,
puis les charge dans BigQuery (couche raw_econ).
"""

import json
import logging
import time
from datetime import date, datetime, timezone
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from google.cloud import bigquery, storage
from google.cloud.bigquery import LoadJobConfig, SchemaField, SourceFormat, WriteDisposition

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

WORLD_BANK_BASE_URL = "https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"

# BigQuery destination
BQ_DATASET = "raw_econ"
BQ_TABLE = "world_bank_indicators"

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
REQUEST_TIMEOUT = 30       # secondes par requête
INTER_REQUEST_DELAY = 0.5  # secondes entre chaque requête (rate-limiting)


def _make_session() -> requests.Session:
    """Crée une session requests avec pool de connexions réutilisables."""
    session = requests.Session()
    # Pas de retry automatique urllib3 — on gère nous-mêmes pour plus de contrôle
    adapter = HTTPAdapter(pool_connections=4, pool_maxsize=10)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


_SESSION = _make_session()


def fetch_indicator(country: str, indicator_code: str) -> list[dict[str, Any]]:
    url = WORLD_BANK_BASE_URL.format(country=country, indicator=indicator_code)
    params = {"format": "json", "per_page": PER_PAGE, "date": DATE_RANGE}

    max_retries = 5
    backoff_factor = 2

    for attempt in range(max_retries):
        try:
            logger.info(
                "Requête API World Bank (tentative %d/%d) pour %s / %s",
                attempt + 1, max_retries, country, indicator_code,
            )
            response = _SESSION.get(url, params=params, timeout=REQUEST_TIMEOUT)

            # Les erreurs 4xx sont définitives (mauvaise requête côté client) — pas la peine de réessayer
            if 400 <= response.status_code < 500:
                logger.error(
                    "Erreur client HTTP %d pour %s / %s — abandon sans retry.",
                    response.status_code, country, indicator_code,
                )
                return []

            response.raise_for_status()  # lève pour les 5xx
            payload = response.json()

            if len(payload) < 2 or payload[1] is None:
                logger.warning("Aucune donnée pour %s / %s", country, indicator_code)
                return []

            return payload[1]

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            if attempt == max_retries - 1:
                logger.error(
                    "Échec définitif après %d tentatives pour %s / %s : %s",
                    max_retries, country, indicator_code, str(e),
                )
                return []  # ne pas crasher le pipeline entier pour un seul indicateur
            sleep_time = backoff_factor ** attempt
            logger.warning(
                "Erreur réseau (%s). Nouvelle tentative dans %d secondes...",
                str(e), sleep_time,
            )
            time.sleep(sleep_time)

        except requests.exceptions.HTTPError as e:
            # 5xx — on réessaie
            if attempt == max_retries - 1:
                logger.error(
                    "Échec HTTP définitif après %d tentatives pour %s / %s : %s",
                    max_retries, country, indicator_code, str(e),
                )
                return []
            sleep_time = backoff_factor ** attempt
            logger.warning("Erreur HTTP %s. Nouvelle tentative dans %d secondes...", str(e), sleep_time)
            time.sleep(sleep_time)

    return []


def extract_all() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for country in COUNTRIES:
        for indicator_code, indicator_name in INDICATORS.items():
            logger.info("Extraction %s / %s", country, indicator_code)
            raw_data = fetch_indicator(country, indicator_code)
            time.sleep(INTER_REQUEST_DELAY)  # pacing — évite le rate-limiting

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
                        "extracted_at": datetime.now(timezone.utc).isoformat(),
                    }
                )

    return records


def load_direct_to_bigquery(records: list[dict[str, Any]]) -> int:
    """Charge les enregistrements directement dans BigQuery (raw_econ.world_bank_indicators).

    Crée le dataset automatiquement s'il n'existe pas.
    Utilise WRITE_TRUNCATE + partition par date d'ingestion pour éviter les doublons.

    Returns:
        Nombre de lignes chargées.
    """
    client = bigquery.Client()
    
    # Auto-création du dataset
    dataset_ref = f"{client.project}.{BQ_DATASET}"
    dataset = bigquery.Dataset(dataset_ref)
    dataset.location = "europe-west1"
    client.create_dataset(dataset, exists_ok=True)
    logger.info("Dataset BigQuery vérifié/créé : %s", dataset_ref)

    table_ref = f"{client.project}.{BQ_DATASET}.{BQ_TABLE}"

    schema = [
        SchemaField("country_code",    "STRING",    mode="REQUIRED"),
        SchemaField("country_name",    "STRING",    mode="NULLABLE"),
        SchemaField("indicator_code",  "STRING",    mode="REQUIRED"),
        SchemaField("indicator_name",  "STRING",    mode="NULLABLE"),
        SchemaField("year",            "INTEGER",   mode="REQUIRED"),
        SchemaField("value",           "FLOAT64",   mode="NULLABLE"),
        SchemaField("extracted_at",    "TIMESTAMP", mode="NULLABLE"),
    ]

    job_config = LoadJobConfig(
        schema=schema,
        write_disposition=WriteDisposition.WRITE_TRUNCATE,
        # Partitionner par date d'ingestion
        time_partitioning=bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="extracted_at",
        ),
    )

    logger.info("Chargement direct de %d lignes dans BigQuery (%s)...", len(records), table_ref)
    load_job = client.load_table_from_json(records, table_ref, job_config=job_config)
    load_job.result()  # attend la fin du job (bloquant, lève une exception en cas d'échec)

    destination = client.get_table(table_ref)
    logger.info(
        "Chargement BQ direct terminé : %s — %d lignes au total dans la table",
        table_ref,
        destination.num_rows,
    )
    return destination.num_rows


def run() -> dict[str, Any]:
    records = extract_all()
    if not records:
        return {"status": "no_data", "records": 0}

    bq_rows = load_direct_to_bigquery(records)

    return {
        "status": "success",
        "records_extracted": len(records),
        "bq_rows_total": bq_rows,
    }


if __name__ == "__main__":
    result = run()
    print(result)