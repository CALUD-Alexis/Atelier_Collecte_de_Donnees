"""
Extraction Source 2 : API Overpass (OpenStreetMap)
Endpoint : https://overpass-api.de/api/interpreter

Données extraites : hippodromes de France avec coordonnées GPS, nom, ville.
Ces données géographiques enrichissent les hippodromes remontés par l'API PMU.

Format retourné : JSON (différent du scraping HTML initialement prévu —
plus robuste et plus riche en données géographiques).
"""

import logging
import urllib.parse

import requests

import config

logger = logging.getLogger(__name__)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Requête Overpass QL sur une ligne (évite les problèmes d'encodage multilignes)
OVERPASS_QUERY = (
    '[out:json][timeout:45];'
    '(node["sport"="horse_racing"](42.0,-5.5,51.5,9.5);'
    'way["sport"="horse_racing"](42.0,-5.5,51.5,9.5);'
    'relation["sport"="horse_racing"](42.0,-5.5,51.5,9.5);'
    'node["leisure"="horse_racing"](42.0,-5.5,51.5,9.5);'
    'way["leisure"="horse_racing"](42.0,-5.5,51.5,9.5););'
    'out center tags;'
)


def fetch_hippodromes_osm() -> list[dict]:
    """
    Interroge l'API Overpass pour obtenir les hippodromes de France
    géolocalisés dans OpenStreetMap.
    Retourne une liste de dicts bruts.
    """
    logger.info("Extraction OSM (Overpass API) — hippodromes de France")

    # Overpass API refuse les User-Agent de type navigateur (Mozilla/5.0 → 406)
    headers = {"User-Agent": "EPSI-ETL/1.0"}

    try:
        # L'API Overpass requiert que le paramètre `data` soit encodé sans espace=+
        # (urllib.parse.quote garantit %XX pour tous les caractères spéciaux)
        encoded_query = urllib.parse.quote(OVERPASS_QUERY.strip())
        url = f"{OVERPASS_URL}?data={encoded_query}"
        response = requests.get(url, headers=headers, timeout=60)
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.ConnectionError:
        logger.error("Impossible de joindre l'API Overpass — vérifiez votre connexion")
        return []
    except requests.exceptions.Timeout:
        logger.error("Timeout — l'API Overpass est trop lente, réessayez plus tard")
        return []
    except ValueError as e:
        logger.error(f"Réponse non-JSON de l'API Overpass : {e}")
        return []
    except Exception as e:
        logger.error(f"Erreur Overpass ({type(e).__name__}) : {e}")
        return []

    elements = data.get("elements", [])
    logger.info(f"Overpass API — {len(elements)} éléments OSM reçus")
    return elements
