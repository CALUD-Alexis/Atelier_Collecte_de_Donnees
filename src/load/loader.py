"""
Chargement (Load) des données transformées dans SQLite.
Utilise INSERT OR IGNORE pour garantir l'idempotence du pipeline.
"""

import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)


def get_connection(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_database(conn: sqlite3.Connection, schema_path: str) -> None:
    with open(schema_path, encoding="utf-8") as f:
        schema = f.read()
    conn.executescript(schema)
    conn.commit()
    logger.info("Schéma de base de données initialisé")


# ── Loaders individuels ──────────────────────────────────────────────────────

def load_tracks(conn: sqlite3.Connection, tracks: list[dict]) -> dict[str, int]:
    cur = conn.cursor()
    id_map: dict[str, int] = {}
    for t in tracks:
        cur.execute(
            "INSERT OR IGNORE INTO tracks (code, name, city, country) VALUES (?, ?, ?, ?)",
            (t["code"], t["name"], t["city"], t["country"]),
        )
        cur.execute("SELECT id FROM tracks WHERE code = ?", (t["code"],))
        row = cur.fetchone()
        if row:
            id_map[t["code"]] = row["id"]
    conn.commit()
    logger.info(f"Tracks chargés : {len(id_map)}")
    return id_map


def load_meetings(
    conn: sqlite3.Connection, meetings: list[dict], track_id_map: dict[str, int]
) -> dict[str, int]:
    cur = conn.cursor()
    id_map: dict[str, int] = {}
    for m in meetings:
        track_id = track_id_map.get(m["track_code"])
        cur.execute(
            """INSERT OR IGNORE INTO meetings (date, track_id, meeting_number, meeting_label)
               VALUES (?, ?, ?, ?)""",
            (m["date"], track_id, m["meeting_number"], m.get("meeting_label", "")),
        )
        cur.execute(
            "SELECT id FROM meetings WHERE date = ? AND meeting_number = ?",
            (m["date"], m["meeting_number"]),
        )
        row = cur.fetchone()
        if row:
            id_map[f"{m['date']}_{m['meeting_number']}"] = row["id"]
    conn.commit()
    logger.info(f"Réunions chargées : {len(id_map)}")
    return id_map


def load_races(
    conn: sqlite3.Connection, races: list[dict], meeting_id_map: dict[str, int]
) -> dict[str, int]:
    cur = conn.cursor()
    id_map: dict[str, int] = {}
    skipped = 0
    for r in races:
        meeting_id = meeting_id_map.get(r["meeting_key"])
        if not meeting_id:
            skipped += 1
            continue
        cur.execute(
            """INSERT OR IGNORE INTO races
               (meeting_id, race_number, name, start_time, distance,
                discipline, ground_type, prize_pool, conditions)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                meeting_id, r["race_number"], r["name"], r["start_time"],
                r["distance"], r["discipline"], r["ground_type"],
                r["prize_pool"], r["conditions"],
            ),
        )
        cur.execute(
            "SELECT id FROM races WHERE meeting_id = ? AND race_number = ?",
            (meeting_id, r["race_number"]),
        )
        row = cur.fetchone()
        if row:
            id_map[f"{r['meeting_key']}_{r['race_number']}"] = row["id"]
    conn.commit()
    if skipped:
        logger.warning(f"{skipped} courses ignorées (réunion introuvable)")
    logger.info(f"Courses chargées : {len(id_map)}")
    return id_map


def _load_simple_entity(
    conn: sqlite3.Connection,
    table: str,
    items: list[dict],
    columns: list[str],
    unique_col: str = "name",
) -> dict[str, int]:
    """Charge une entité simple (horses, jockeys, trainers, owners)."""
    if not items:
        return {}
    cur = conn.cursor()
    id_map: dict[str, int] = {}
    col_str  = ", ".join(columns)
    placeholder = ", ".join(["?"] * len(columns))

    for item in items:
        values = [item.get(c) for c in columns]
        try:
            cur.execute(
                f"INSERT OR IGNORE INTO {table} ({col_str}) VALUES ({placeholder})",
                values,
            )
        except sqlite3.Error as e:
            logger.warning(f"Insertion {table} échouée : {e} — {item}")
            continue
        cur.execute(f"SELECT id FROM {table} WHERE {unique_col} = ?", (item[unique_col],))
        row = cur.fetchone()
        if row:
            id_map[item[unique_col]] = row["id"]

    conn.commit()
    return id_map


def load_horses(conn: sqlite3.Connection, horses: list[dict]) -> dict[str, int]:
    result = _load_simple_entity(
        conn, "horses",
        horses,
        ["name", "age", "sex", "breed", "nationality", "coat_color"],
    )
    logger.info(f"Chevaux chargés : {len(result)}")
    return result


def load_jockeys(conn: sqlite3.Connection, jockeys: list[dict]) -> dict[str, int]:
    result = _load_simple_entity(conn, "jockeys", jockeys, ["name", "nationality"])
    logger.info(f"Jockeys/Drivers chargés : {len(result)}")
    return result


def load_trainers(conn: sqlite3.Connection, trainers: list[dict]) -> dict[str, int]:
    result = _load_simple_entity(conn, "trainers", trainers, ["name", "nationality"])
    logger.info(f"Entraîneurs chargés : {len(result)}")
    return result


def load_owners(conn: sqlite3.Connection, owners: list[dict]) -> dict[str, int]:
    result = _load_simple_entity(conn, "owners", owners, ["name"])
    logger.info(f"Propriétaires chargés : {len(result)}")
    return result


def load_participations(
    conn: sqlite3.Connection,
    participations: list[dict],
    race_id_map: dict[str, int],
    horse_id_map: dict[str, int],
    jockey_id_map: dict[str, int],
    trainer_id_map: dict[str, int],
    owner_id_map: dict[str, int],
) -> int:
    cur = conn.cursor()
    inserted = 0
    skipped = 0

    for p in participations:
        race_key = f"{p['meeting_key']}_{p['race_number']}"
        race_id  = race_id_map.get(race_key)
        horse_id = horse_id_map.get(p["horse_name"])

        if not race_id or not horse_id:
            skipped += 1
            continue

        try:
            cur.execute(
                """INSERT OR IGNORE INTO participations
                   (race_id, horse_id, jockey_id, trainer_id, owner_id,
                    post_number, draw, weight, handicap, odds_simple,
                    final_position, finish_time, distance_to_winner,
                    is_non_runner, music)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    race_id,
                    horse_id,
                    jockey_id_map.get(p["jockey_name"]),
                    trainer_id_map.get(p["trainer_name"]),
                    owner_id_map.get(p["owner_name"]),
                    p["post_number"],
                    p["draw"],
                    p["weight"],
                    p["handicap"],
                    p["odds"],
                    p["final_position"],
                    p["finish_time"],
                    p["distance_to_winner"],
                    1 if p["is_non_runner"] else 0,
                    p["music"],
                ),
            )
            inserted += 1
        except sqlite3.Error as e:
            logger.warning(f"Participation ignorée : {e}")

    conn.commit()
    if skipped:
        logger.warning(f"{skipped} participations ignorées (race/cheval introuvable)")
    logger.info(f"Participations chargées : {inserted}")
    return inserted


def load_osm_hippodromes(conn: sqlite3.Connection, hippodromes: list[dict]) -> int:
    cur = conn.cursor()
    inserted = 0
    for h in hippodromes:
        try:
            cur.execute(
                """INSERT OR IGNORE INTO hippodromes_osm
                   (nom, ville, departement, latitude, longitude, osm_type, osm_id, website)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    h["nom"], h["ville"], h["departement"],
                    h["latitude"], h["longitude"],
                    h["osm_type"], h["osm_id"], h["website"],
                ),
            )
            inserted += 1
        except sqlite3.Error as e:
            logger.warning(f"Hippodrome OSM ignoré : {e}")
    conn.commit()
    logger.info(f"Hippodromes OpenStreetMap chargés : {inserted}")
    return inserted


def get_stats(conn: sqlite3.Connection) -> dict[str, int]:
    cur = conn.cursor()
    tables = [
        "tracks", "meetings", "races",
        "horses", "jockeys", "trainers", "owners",
        "participations", "hippodromes_osm",
    ]
    stats = {}
    for table in tables:
        cur.execute(f"SELECT COUNT(*) AS n FROM {table}")
        stats[table] = cur.fetchone()["n"]
    return stats
