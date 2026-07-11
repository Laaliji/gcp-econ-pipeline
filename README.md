# Pipeline ETL — Indicateurs Socio-Économiques Maroc & Afrique du Nord

Pipeline de données de bout en bout sur Google Cloud Platform, qui ingère des indicateurs
macroéconomiques et démographiques (PIB, inflation, chômage, population, commerce extérieur)
depuis l'API World Bank, les transforme via dbt sur BigQuery, et les expose dans un dashboard
Looker Studio. Tout l'environnement est déployé et géré via Terraform et GitHub Actions (CI/CD),
en restant dans les quotas gratuits de GCP.

## 1. Objectif du projet

Démontrer une maîtrise de bout en bout d'un cycle de Data Engineering en environnement Cloud :
ingestion automatisée, transformation gouvernée, infrastructure reproductible, déploiement
continu, sécurité par principe du moindre privilège, et supervision.

## 2. Architecture

\`\`\`
World Bank API ─┐
                 ├─> Cloud Run (job d'ingestion Python) ─> GCS (bronze, JSON brut)
data.gov.ma CSV ─┘                                              │
                                                                 ▼
                                                    BigQuery (staging externe / load)
                                                                 │
                                                        dbt run (staging -> marts)
                                                                 │
                                                                 ▼
                                                     BigQuery (tables analytiques)
                                                                 │
                                                                 ▼
                                                      Looker Studio (dashboard)

Cloud Scheduler ──(HTTP + OIDC)──> déclenche Cloud Run chaque semaine
GitHub Actions ──> CI (lint + tests dbt) sur chaque PR
               ──> CD (build image, push Artifact Registry, terraform apply) sur merge main
Cloud Monitoring/Logging ──> logs d'exécution + alerte en cas d'échec du job
\`\`\`

## 3. Sources de données

### API World Bank (pas de clé requise)
Endpoint : `https://api.worldbank.org/v2/country/{country}/indicator/{indicator}?format=json&per_page=2000&date=2000:2024`

Indicateurs retenus (codes officiels World Bank) :

| Code               | Description                              |
|--------------------|-------------------------------------------|
| NY.GDP.MKTP.CD      | PIB (US$ courants)                        |
| NY.GDP.MKTP.KD.ZG   | Croissance du PIB (% annuel)              |
| FP.CPI.TOTL.ZG      | Inflation, prix à la consommation (%)     |
| SL.UEM.TOTL.ZS      | Taux de chômage (% population active)     |
| SP.POP.TOTL         | Population totale                         |
| SP.POP.GROW         | Croissance démographique (%)              |
| NE.TRD.GNFS.ZS      | Commerce extérieur (% du PIB)             |
| SE.ADT.LITR.ZS      | Taux d'alphabétisation des adultes        |

Pays retenus : `MAR`, `DZA`, `TUN`, `EGY`.

### data.gov.ma / HCP
Fichiers CSV déposés manuellement dans la même couche bronze, pour enrichir les données nationales.

## 4. Structure du repo

(voir arborescence donnée précédemment dans la conversation)

## 5. Détail des composants GCP

- **Cloud Storage** : bucket `econ-pipeline-raw-<projet>`, couche bronze.
- **BigQuery** : dataset `raw_econ` (brut) + `analytics_econ` (sorties dbt).
- **Cloud Run** : service `econ-ingestion-job`, appelé uniquement par Cloud Scheduler.
- **Cloud Scheduler** : job hebdomadaire, jeton OIDC.
- **Artifact Registry** : dépôt Docker pour l'image d'ingestion.
- **Secret Manager** : pour toute clé API future.
- **Cloud Monitoring/Logging** : logs + alerte sur erreurs.
- **Looker Studio** : dashboard connecté à `analytics_econ`.

## 6. Sécurité et gouvernance (IAM)

| Service Account     | Rôles                                                                 | Usage                          |
|---------------------|------------------------------------------------------------------------|----------------------------------|
| `sa-ingestion@...`  | `storage.objectAdmin` (bucket), `bigquery.dataEditor` (dataset), `bigquery.jobUser` | Exécution Cloud Run             |
| `sa-scheduler@...`  | `run.invoker` (scope service)                                          | Déclenchement par Scheduler     |

## 7. CI/CD

- **ci.yml** : lint Python, tests unitaires, dbt compile/test, terraform validate.
- **cd.yml** : build/push image, terraform apply (avec remote state GCS), dbt run en prod.

### GitHub Secrets requis

| Secret | Description |
|--------|-------------|
| `GCP_PROJECT_ID` | ID du projet GCP (ex: `my-project-123456`) |
| `WIF_PROVIDER` | Workload Identity Federation provider (ex: `projects/123/locations/global/workloadIdentityPools/...`) |
| `WIF_SERVICE_ACCOUNT` | Email du service account utilisé par GitHub Actions |
| `TFSTATE_BUCKET` | Nom du bucket GCS qui stocke le state Terraform (voir bootstrap ci-dessous) |

### Bootstrap du bucket Terraform state

À effectuer **une seule fois** avant le premier `terraform init` :

```bash
gsutil mb -l europe-west1 gs://YOUR_TFSTATE_BUCKET
gsutil versioning set on gs://YOUR_TFSTATE_BUCKET
```

Puis renseignez `TFSTATE_BUCKET = YOUR_TFSTATE_BUCKET` dans les secrets GitHub.

### Configuration locale

```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
# Éditez terraform.tfvars avec vos valeurs
terraform -chdir=terraform init \
  -backend-config="bucket=YOUR_TFSTATE_BUCKET" \
  -backend-config="prefix=econ-pipeline/state"
terraform -chdir=terraform apply
```

