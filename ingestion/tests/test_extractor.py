"""
Tests unitaires pour world_bank_extractor.py.

Stratégie :
- Toutes les dépendances réseau et Cloud sont mockées (requests, GCS, BigQuery)
- On teste les cas nominaux ET les cas limites (payload vide, valeur null, erreur HTTP)
"""

import json
from unittest.mock import MagicMock, call, patch

import pytest
import requests

from world_bank_extractor import (
    BQ_DATASET,
    BQ_TABLE,
    COUNTRIES,
    INDICATORS,
    extract_all,
    fetch_indicator,
    load_direct_to_bigquery,
    run,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_PAYLOAD = [
    {"page": 1, "pages": 1, "per_page": 2000, "total": 2},  # metadata (index 0)
    [
        {
            "indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
            "country": {"id": "MA", "value": "Morocco"},
            "countryiso3code": "MAR",
            "date": "2023",
            "value": 141000000000.0,
            "unit": "",
            "obs_status": "",
            "decimal": 0,
        },
        {
            "indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
            "country": {"id": "MA", "value": "Morocco"},
            "countryiso3code": "MAR",
            "date": "2022",
            "value": None,  # valeur nulle → doit être ignorée dans extract_all
            "unit": "",
            "obs_status": "",
            "decimal": 0,
        },
    ],
]


# ---------------------------------------------------------------------------
# Tests : fetch_indicator
# ---------------------------------------------------------------------------


class TestFetchIndicator:
    def test_nominal(self):
        """Retourne la liste de données (index 1 du payload)."""
        with patch("world_bank_extractor.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = SAMPLE_PAYLOAD
            mock_get.return_value = mock_response

            result = fetch_indicator("MAR", "NY.GDP.MKTP.CD")

        assert result == SAMPLE_PAYLOAD[1]
        mock_response.raise_for_status.assert_called_once()

    def test_empty_payload_returns_empty_list(self):
        """Si le payload ne contient pas d'index 1 (ou est None), retourne []."""
        with patch("world_bank_extractor.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = [{"page": 1}]  # index 1 absent
            mock_get.return_value = mock_response

            result = fetch_indicator("MAR", "NY.GDP.MKTP.CD")

        assert result == []

    def test_null_data_returns_empty_list(self):
        """Si payload[1] est None, retourne []."""
        with patch("world_bank_extractor.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = [{"page": 1}, None]
            mock_get.return_value = mock_response

            result = fetch_indicator("MAR", "NY.GDP.MKTP.CD")

        assert result == []

    def test_http_error_propagates(self):
        """Une erreur HTTP (4xx/5xx) lève une exception."""
        with patch("world_bank_extractor.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.raise_for_status.side_effect = requests.HTTPError("404")
            mock_get.return_value = mock_response

            with pytest.raises(requests.HTTPError):
                fetch_indicator("MAR", "NY.GDP.MKTP.CD")

    def test_correct_url_and_params(self):
        """Vérifie que l'URL et les paramètres sont correctement construits."""
        with patch("world_bank_extractor.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = SAMPLE_PAYLOAD
            mock_get.return_value = mock_response

            fetch_indicator("DZA", "FP.CPI.TOTL.ZG")

        call_args = mock_get.call_args
        assert "DZA" in call_args[0][0]
        assert "FP.CPI.TOTL.ZG" in call_args[0][0]
        assert call_args[1]["params"]["format"] == "json"
        assert call_args[1]["timeout"] == 15


# ---------------------------------------------------------------------------
# Tests : extract_all
# ---------------------------------------------------------------------------


class TestExtractAll:
    @patch("world_bank_extractor.fetch_indicator")
    def test_filters_null_values(self, mock_fetch):
        """Les entrées avec value=None sont exclues du résultat."""
        mock_fetch.return_value = SAMPLE_PAYLOAD[1]  # contient une valeur None

        records = extract_all()

        # On a 4 pays × 8 indicateurs mais seul 1 enregistrement non-null par appel
        null_records = [r for r in records if r["value"] is None]
        assert null_records == [], "Aucune valeur nulle ne doit apparaître dans les records"

    @patch("world_bank_extractor.fetch_indicator")
    def test_record_shape(self, mock_fetch):
        """Chaque record doit contenir exactement les bons champs."""
        mock_fetch.return_value = [SAMPLE_PAYLOAD[1][0]]  # 1 entrée non-null

        records = extract_all()

        assert len(records) > 0
        r = records[0]
        expected_keys = {
            "country_code", "country_name", "indicator_code",
            "indicator_name", "year", "value", "extracted_at",
        }
        assert set(r.keys()) == expected_keys

    @patch("world_bank_extractor.fetch_indicator")
    def test_correct_number_of_api_calls(self, mock_fetch):
        """Doit appeler fetch_indicator pour chaque combinaison pays × indicateur."""
        mock_fetch.return_value = []

        extract_all()

        assert mock_fetch.call_count == len(COUNTRIES) * len(INDICATORS)

    @patch("world_bank_extractor.fetch_indicator")
    def test_year_is_integer(self, mock_fetch):
        """Le champ 'year' doit être un entier (pas une string)."""
        mock_fetch.return_value = [SAMPLE_PAYLOAD[1][0]]

        records = extract_all()

        for r in records:
            assert isinstance(r["year"], int), f"year doit être int, got {type(r['year'])}"


# ---------------------------------------------------------------------------
# Tests : load_direct_to_bigquery
# ---------------------------------------------------------------------------


class TestLoadDirectToBigquery:
    @patch("world_bank_extractor.bigquery.Client")
    def test_calls_load_table_from_json(self, mock_bq_client):
        """Vérifie que load_table_from_json est appelé avec les bons records et table ref."""
        mock_client = MagicMock()
        mock_bq_client.return_value = mock_client
        mock_client.project = "my-project"

        mock_load_job = MagicMock()
        mock_client.load_table_from_json.return_value = mock_load_job

        mock_table = MagicMock()
        mock_table.num_rows = 42
        mock_client.get_table.return_value = mock_table

        records = [{"country_code": "MAR", "year": 2023, "value": 1.0}]
        rows = load_direct_to_bigquery(records)

        expected_table_ref = f"my-project.{BQ_DATASET}.{BQ_TABLE}"
        mock_client.load_table_from_json.assert_called_once()
        call_args = mock_client.load_table_from_json.call_args
        assert call_args[0][0] == records
        assert call_args[0][1] == expected_table_ref

        # result() doit être appelé pour attendre la fin du job
        mock_load_job.result.assert_called_once()
        assert rows == 42

    @patch("world_bank_extractor.bigquery.Client")
    def test_propagates_bq_error(self, mock_bq_client):
        """Une erreur BigQuery (job échoué) doit remonter en exception."""
        from google.cloud.exceptions import GoogleCloudError

        mock_client = MagicMock()
        mock_bq_client.return_value = mock_client
        mock_client.project = "my-project"

        mock_load_job = MagicMock()
        mock_load_job.result.side_effect = GoogleCloudError("BQ error")
        mock_client.load_table_from_json.return_value = mock_load_job

        with pytest.raises(GoogleCloudError):
            load_direct_to_bigquery([{"v": 1}])


# ---------------------------------------------------------------------------
# Tests : run (intégration légère)
# ---------------------------------------------------------------------------


class TestRun:
    @patch("world_bank_extractor.load_direct_to_bigquery")
    @patch("world_bank_extractor.extract_all")
    def test_nominal_returns_expected_keys(self, mock_extract, mock_load):
        """Le run nominal retourne status=success avec les méta-données."""
        mock_extract.return_value = [{"country_code": "MAR", "value": 1.0}]
        mock_load.return_value = 1

        result = run()

        assert result["status"] == "success"
        assert "records_extracted" in result
        assert "bq_rows_total" in result

    @patch("world_bank_extractor.extract_all")
    def test_no_data_short_circuits(self, mock_extract):
        """Si extract_all retourne [], on n'appelle pas BQ."""
        mock_extract.return_value = []

        result = run()

        assert result["status"] == "no_data"
        assert result["records"] == 0
