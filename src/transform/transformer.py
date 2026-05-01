"""
Transformation & Nettoyage des données extraites.

Opérations réalisées :
  - Normalisation des noms (casse, espaces, caractères spéciaux)
  - Uniformisation des formats date/heure
  - Normalisation des codes discipline, état de piste, sexe
  - Fusion des données PMU avec les hippodromes Wikipedia
  - Structuration en entités prêtes pour le chargement SQLite
"""

import re
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# ── Fonctions de normalisation ──────────────────────────────────────────────

def _str(val) -> str:
    """L'API PMU retourne parfois des dicts là où on attend des strings (ex: robe, race).
    Cette fonction extrait la valeur textuelle quel que soit le type."""
    if val is None:
        return ""
    if isinstance(val, dict):
        return str(val.get("libelle") or val.get("code") or val.get("value") or "")
    return str(val)


def normalize_name(name) -> str:
    name = _str(name)
    if not name:
        return ""
    name = name.strip().upper()
    name = re.sub(r"[^\w\s\-']", "", name, flags=re.UNICODE)
    name = re.sub(r"\s+", " ", name)
    return name.strip()


def normalize_date(date_str: Optional[str]) -> Optional[str]:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d%m%Y", "%Y%m%d"):
        try:
            return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            continue
    return date_str


def normalize_time(time_str: Optional[str]) -> Optional[str]:
    """Uniformise l'heure de départ au format HH:MM."""
    if not time_str:
        return None
    try:
        parts = str(time_str).split(":")
        if len(parts) >= 2:
            return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    except (ValueError, AttributeError):
        pass
    return None


SEX_MAP = {
    "M": "Mâle", "H": "Hongre", "F": "Femelle",
    "S": "Mâle", "JH": "Hongre", "JF": "Femelle",
}

DISCIPLINE_MAP = {
    "TROT_ATTELE":   "Trot attelé",
    "TROT_MONTE":    "Trot monté",
    "PLAT":          "Plat",
    "OBSTACLE":      "Obstacle",
    "HAIE":          "Haies",
    "STEEPLE":       "Steeple-chase",
    "CROSS":         "Cross-country",
    "TROT":          "Trot",
}

GROUND_MAP = {
    "BON":           "Bon",
    "BON_SOUPLE":    "Bon souple",
    "SOUPLE":        "Souple",
    "SOUPLE_BON":    "Souple bon",
    "LOURD":         "Lourd",
    "TRES_LOURD":    "Très lourd",
    "LEGER":         "Léger",
    "TRES_LEGER":    "Très léger",
    "STANDARD":      "Standard",
}


def normalize_sex(code: Optional[str]) -> str:
    return SEX_MAP.get((code or "").strip().upper(), code or "Inconnu")


def normalize_discipline(code: Optional[str]) -> str:
    return DISCIPLINE_MAP.get((code or "").strip().upper(), code or "Inconnu")


def normalize_ground(code: Optional[str]) -> str:
    return GROUND_MAP.get((code or "").strip().upper(), code or "Inconnu")


def parse_cote(value) -> Optional[float]:
    """Convertit une cote PMU (peut être int, float ou string) en float."""
    try:
        f = float(value)
        return round(f, 2) if f > 0 else None
    except (TypeError, ValueError):
        return None


# ── Transformation des données PMU ──────────────────────────────────────────

def transform_pmu_data(raw_data: list[dict]) -> dict:
    """
    Transforme la liste brute de courses PMU en entités structurées.
    Retourne un dict de listes prêtes pour le chargement.
    """
    tracks: dict[str, dict]  = {}
    meetings: dict[str, dict] = {}
    races: list[dict]         = []
    horses: dict[str, dict]   = {}
    jockeys: dict[str, dict]  = {}
    trainers: dict[str, dict] = {}
    owners: dict[str, dict]   = {}
    participations: list[dict] = []

    for entry in raw_data:
        hipp = entry.get("hippodrome", {})
        track_code = (hipp.get("code") or "UNKN").strip().upper()

        # ── Track ──
        if track_code not in tracks:
            tracks[track_code] = {
                "code":    track_code,
                "name":    normalize_name(
                    hipp.get("libelleLong") or hipp.get("libelle") or track_code
                ),
                "city":    normalize_name(hipp.get("commune") or hipp.get("ville") or ""),
                "country": (hipp.get("pays") or "FR").strip().upper(),
            }

        # ── Meeting ──
        date = entry.get("date", "")
        r_num = entry.get("reunion_num")
        meeting_key = f"{date}_{r_num}"

        if meeting_key not in meetings:
            meetings[meeting_key] = {
                "date":           date,
                "track_code":     track_code,
                "meeting_number": r_num,
                "meeting_label":  normalize_name(entry.get("reunion_label", "")),
            }

        # ── Race ──
        course = entry.get("course", {})
        race_num = course.get("numOrdre")
        race = {
            "meeting_key": meeting_key,
            "race_number": race_num,
            "name":        normalize_name(course.get("libelle", "")),
            "start_time":  normalize_time(course.get("heureDepart") or course.get("heurePrevue")),
            "distance":    course.get("distance"),
            "discipline":  normalize_discipline(course.get("discipline")),
            "ground_type": normalize_ground(course.get("natPiste") or course.get("etatPiste")),
            "prize_pool":  course.get("montantPrix") or course.get("montantTotalOffert"),
            "conditions":  (course.get("conditions") or "").strip(),
        }
        races.append(race)

        # ── Participants ──
        for p in entry.get("participants", []):
            horse_name = normalize_name(p.get("nom") or p.get("name") or "")
            if not horse_name:
                continue

            if horse_name not in horses:
                horses[horse_name] = {
                    "name":        horse_name,
                    "age":         p.get("age"),
                    "sex":         normalize_sex(_str(p.get("sexe"))),
                    "breed":       _str(p.get("race") or p.get("raceCheval")),
                    "nationality": (_str(p.get("nationalie") or p.get("nationalite")) or "FR").upper(),
                    "coat_color":  _str(p.get("robe")),
                }

            driver_raw = p.get("driver") or p.get("jockey") or p.get("conducteur") or ""
            jockey_name = normalize_name(driver_raw)
            if jockey_name and jockey_name not in jockeys:
                jockeys[jockey_name] = {"name": jockey_name, "nationality": "FR"}

            trainer_name = normalize_name(p.get("entraineur") or p.get("trainer") or "")
            if trainer_name and trainer_name not in trainers:
                trainers[trainer_name] = {"name": trainer_name, "nationality": "FR"}

            owner_name = normalize_name(p.get("proprietaire") or p.get("owner") or "")
            if owner_name and owner_name not in owners:
                owners[owner_name] = {"name": owner_name}

            # Position finale — présente si la course est passée
            final_pos = p.get("ordreArrivee") or p.get("position")
            try:
                final_pos = int(final_pos) if final_pos else None
            except (ValueError, TypeError):
                final_pos = None

            participations.append({
                "meeting_key":  meeting_key,
                "race_number":  race_num,
                "horse_name":   horse_name,
                "jockey_name":  jockey_name,
                "trainer_name": trainer_name,
                "owner_name":   owner_name,
                "post_number":  p.get("numPmu"),
                "draw":         p.get("corde"),
                "weight":       p.get("poids"),
                "handicap":     p.get("handicapValeur") or p.get("handicap"),
                "odds":         parse_cote(p.get("cote") or p.get("coteDirect")),
                "final_position": final_pos,
                "finish_time":  p.get("tempsObtenu"),
                "distance_to_winner": p.get("ecartReduit"),
                "is_non_runner": bool(p.get("nonPartant") or p.get("estNonPartant")),
                "music":        (p.get("musique") or "").strip(),
            })

    logger.info(
        f"Transformation PMU — {len(tracks)} hippodromes, {len(meetings)} réunions, "
        f"{len(races)} courses, {len(horses)} chevaux, {len(participations)} participations"
    )

    return {
        "tracks":         list(tracks.values()),
        "meetings":       list(meetings.values()),
        "races":          races,
        "horses":         list(horses.values()),
        "jockeys":        list(jockeys.values()),
        "trainers":       list(trainers.values()),
        "owners":         list(owners.values()),
        "participations": participations,
    }


# ── Transformation des données OpenStreetMap (Overpass) ─────────────────────

def transform_osm_data(elements: list[dict]) -> list[dict]:
    """
    Transforme les éléments bruts de l'API Overpass en hippodromes normalisés.
    Chaque élément OSM peut être un node, way ou relation.
    Les coordonnées sont extraites du champ 'center' (ways/relations) ou directement (nodes).
    """
    result = []
    seen_names: set[str] = set()

    for el in elements:
        tags = el.get("tags", {})

        # Extraction du nom
        name = (
            tags.get("name")
            or tags.get("official_name")
            or tags.get("alt_name")
            or ""
        )
        nom = normalize_name(name)
        if not nom:
            continue

        # Déduplications
        if nom in seen_names:
            continue
        seen_names.add(nom)

        # Coordonnées GPS
        if el.get("type") == "node":
            lat = el.get("lat")
            lon = el.get("lon")
        else:
            center = el.get("center", {})
            lat = center.get("lat")
            lon = center.get("lon")

        # Adresse
        ville = normalize_name(
            tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village") or ""
        )
        departement = _str(tags.get("addr:postcode") or "")[:2]  # 2 premiers chiffres = dept
        pays = _str(tags.get("addr:country") or "FR").upper()

        # On ne garde que les hippodromes en France métropolitaine/DOM
        if pays not in ("FR", "GP", "MQ", "RE", "GF", ""):
            continue

        result.append({
            "nom":         nom,
            "ville":       ville,
            "departement": departement,
            "latitude":    float(lat) if lat is not None else None,
            "longitude":   float(lon) if lon is not None else None,
            "osm_type":    el.get("type", ""),
            "osm_id":      str(el.get("id", "")),
            "website":     _str(tags.get("website") or tags.get("contact:website") or ""),
        })

    logger.info(f"Transformation OSM — {len(result)} hippodromes géolocalisés")
    return result
