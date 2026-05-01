"""
Orchestrateur du pipeline ETL — Courses Hippiques PMU
Phases : Extract → Transform → Load
"""

import logging
import sys
from datetime import datetime

import config
from src.extract.pmu_extractor import extract_all as extract_pmu
from src.extract.osm_scraper import fetch_hippodromes_osm
from src.transform.transformer import transform_pmu_data, transform_osm_data
from src.load.loader import (
    get_connection, init_database,
    load_tracks, load_meetings, load_races,
    load_horses, load_jockeys, load_trainers, load_owners,
    load_participations, load_osm_hippodromes,
    get_stats,
)

logger = logging.getLogger(__name__)


def run() -> dict[str, int]:
    start = datetime.now()
    logger.info("=" * 60)
    logger.info("  Pipeline ETL — Statistiques de courses hippiques PMU")
    logger.info("  Auteurs : Alexis DULAC, Amaury MALISOVA — EPSI B3")
    logger.info("=" * 60)

    # ── EXTRACT ──────────────────────────────────────────────────────────────
    logger.info("")
    logger.info("─── PHASE 1 : EXTRACTION ───────────────────────────────────")

    logger.info(f"[1/2] API PMU  — récupération des {config.DAYS_TO_FETCH} derniers jours")
    try:
        raw_pmu = extract_pmu(days_back=config.DAYS_TO_FETCH)
    except Exception as e:
        logger.error(f"Extraction PMU échouée : {e}")
        sys.exit(1)

    logger.info("[2/2] API Overpass (OpenStreetMap) — hippodromes géolocalisés de France")
    try:
        raw_osm = fetch_hippodromes_osm()
    except Exception as e:
        logger.warning(f"Extraction OSM échouée (non bloquante) : {e}")
        raw_osm = []

    if not raw_pmu:
        logger.error("Aucune donnée PMU extraite — arrêt du pipeline")
        sys.exit(1)

    # ── TRANSFORM ────────────────────────────────────────────────────────────
    logger.info("")
    logger.info("─── PHASE 2 : TRANSFORMATION ───────────────────────────────")

    logger.info("Normalisation et structuration des données PMU")
    transformed = transform_pmu_data(raw_pmu)

    logger.info("Normalisation des hippodromes OpenStreetMap")
    osm_hippodromes = transform_osm_data(raw_osm)

    logger.info(
        f"Résultat : {len(transformed['tracks'])} hippodromes PMU, "
        f"{len(osm_hippodromes)} hippodromes OSM géolocalisés"
    )

    # ── LOAD ─────────────────────────────────────────────────────────────────
    logger.info("")
    logger.info("─── PHASE 3 : CHARGEMENT SQLite ────────────────────────────")
    logger.info(f"Base de données : {config.DB_PATH}")

    conn = get_connection(config.DB_PATH)
    try:
        init_database(conn, config.SCHEMA_PATH)

        # Ordre respectant les contraintes FK
        track_ids   = load_tracks(conn, transformed["tracks"])
        meeting_ids = load_meetings(conn, transformed["meetings"], track_ids)
        race_ids    = load_races(conn, transformed["races"], meeting_ids)
        horse_ids   = load_horses(conn, transformed["horses"])
        jockey_ids  = load_jockeys(conn, transformed["jockeys"])
        trainer_ids = load_trainers(conn, transformed["trainers"])
        owner_ids   = load_owners(conn, transformed["owners"])

        load_participations(
            conn,
            transformed["participations"],
            race_ids, horse_ids, jockey_ids, trainer_ids, owner_ids,
        )

        load_osm_hippodromes(conn, osm_hippodromes)

        stats = get_stats(conn)

    finally:
        conn.close()

    # ── RÉSUMÉ ───────────────────────────────────────────────────────────────
    elapsed = (datetime.now() - start).total_seconds()
    logger.info("")
    logger.info("─── RÉSUMÉ DU CHARGEMENT ───────────────────────────────────")
    logger.info(f"  {'Table':<22} {'Enregistrements':>15}")
    logger.info(f"  {'-'*40}")
    for table, count in stats.items():
        logger.info(f"  {table:<22} {count:>15,}")
    logger.info("")
    logger.info(f"Pipeline terminé avec succès en {elapsed:.1f} secondes.")
    logger.info("=" * 60)

    return stats
