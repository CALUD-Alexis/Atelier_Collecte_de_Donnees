"""
Point d'entrée du pipeline ETL — Courses Hippiques PMU
Auteurs : Alexis DULAC, Amaury MALISOVA — EPSI Bachelor 3

Usage :
    python main.py
    python main.py --days 14     # Récupérer les 14 derniers jours
"""

import argparse
import logging
import sys

import config


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("pipeline.log", encoding="utf-8"),
        ],
    )
    # Silence les logs trop verbeux des bibliothèques tierces
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pipeline ETL — Statistiques de courses hippiques PMU"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=config.DAYS_TO_FETCH,
        help=f"Nombre de jours à récupérer (défaut : {config.DAYS_TO_FETCH})",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    config.DAYS_TO_FETCH = args.days

    setup_logging()

    from src.pipeline import run
    stats = run()
    sys.exit(0)
