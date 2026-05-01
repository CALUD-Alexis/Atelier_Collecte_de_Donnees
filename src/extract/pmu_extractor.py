"""
Extraction Source 1 : API REST PMU
URL de base : https://online.turfinfo.api.pmu.fr/rest/client/1
Données extraites : programme, participants, résultats
"""

import time
import logging
from datetime import datetime, timedelta
from typing import Optional

import requests

import config

logger = logging.getLogger(__name__)


def _get(url: str) -> Optional[dict]:
    try:
        response = requests.get(url, headers=config.HEADERS, timeout=config.REQUEST_TIMEOUT)
        response.raise_for_status()
        # Certains endpoints PMU renvoient un corps vide quand la donnée n'existe pas
        if not response.content or not response.content.strip():
            return None
        return response.json()
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            logger.debug(f"Ressource absente (404) : {url}")
        else:
            logger.warning(f"Erreur HTTP {e.response.status_code} : {url}")
    except requests.exceptions.ConnectionError:
        logger.error("Impossible de joindre l'API PMU — vérifiez votre connexion internet")
    except requests.exceptions.Timeout:
        logger.warning(f"Timeout sur : {url}")
    except ValueError:
        # Corps de réponse non-JSON (vide ou HTML d'erreur) — pas une erreur critique
        logger.debug(f"Réponse non-JSON ignorée : {url}")
    except Exception as e:
        logger.error(f"Erreur inattendue ({type(e).__name__}) : {url} — {e}")
    return None


def _format_date(dt: datetime) -> str:
    """Formate la date au format attendu par l'API PMU : DDMMYYYY."""
    return dt.strftime("%d%m%Y")


def get_programme(date: datetime) -> Optional[dict]:
    date_str = _format_date(date)
    url = f"{config.PMU_BASE_URL}/programme/{date_str}"
    logger.debug(f"GET programme {date_str}")
    return _get(url)


def get_participants(date: datetime, reunion_num: int, course_num: int) -> Optional[dict]:
    date_str = _format_date(date)
    url = f"{config.PMU_BASE_URL}/programme/{date_str}/R{reunion_num}/C{course_num}/participants"
    return _get(url)


def get_results(date: datetime, reunion_num: int, course_num: int) -> Optional[dict]:
    """Résultats définitifs — disponibles uniquement après la course."""
    date_str = _format_date(date)
    url = f"{config.PMU_BASE_URL}/programme/{date_str}/R{reunion_num}/C{course_num}/rapports-definitifs"
    return _get(url)


def extract_all(days_back: int = 7) -> list[dict]:
    """
    Extrait le programme, les participants et les résultats
    pour les `days_back` derniers jours.
    Retourne une liste de dicts, un dict par course.
    """
    all_races = []
    total_reunions = 0
    total_courses = 0

    for i in range(days_back):
        date = datetime.now() - timedelta(days=i)
        logger.info(f"Extraction PMU : {date.strftime('%d/%m/%Y')}")

        programme = get_programme(date)
        if not programme:
            logger.warning(f"Aucun programme disponible pour le {date.strftime('%d/%m/%Y')}")
            continue

        reunions = (
            programme.get("programme", {}).get("reunions", [])
            or programme.get("reunions", [])
        )

        for reunion in reunions:
            total_reunions += 1
            reunion_num = reunion.get("numOfficiel") or reunion.get("numReunion")
            hippodrome = reunion.get("hippodrome", {})
            courses = reunion.get("courses", [])

            for course in courses:
                total_courses += 1
                course_num = course.get("numOrdre")

                time.sleep(config.REQUEST_DELAY)
                participants_data = get_participants(date, reunion_num, course_num)

                results_data = None
                # Les résultats ne sont disponibles que pour les courses passées
                if i > 0:
                    time.sleep(config.REQUEST_DELAY)
                    results_data = get_results(date, reunion_num, course_num)

                participants = []
                if participants_data:
                    participants = (
                        participants_data.get("participants", [])
                        or participants_data.get("partants", [])
                    )

                all_races.append({
                    "date": date.strftime("%Y-%m-%d"),
                    "reunion_num": reunion_num,
                    "reunion_label": reunion.get("libelle", ""),
                    "hippodrome": hippodrome,
                    "course": course,
                    "participants": participants,
                    "results": results_data,
                })

    logger.info(
        f"PMU — {days_back} jours, {total_reunions} réunions, "
        f"{total_courses} courses, {len(all_races)} entrées"
    )
    return all_races
