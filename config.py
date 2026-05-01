import os

PMU_BASE_URL = "https://online.turfinfo.api.pmu.fr/rest/client/1"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

DB_PATH = os.path.join(os.path.dirname(__file__), "database", "horse_racing.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "database", "schema.sql")

DAYS_TO_FETCH = 7

REQUEST_TIMEOUT = 15
REQUEST_DELAY = 0.5  # secondes entre requêtes pour ne pas surcharger les serveurs

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; EPSI-ETL/1.0; Educational Project)",
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "fr-FR,fr;q=0.9",
}
