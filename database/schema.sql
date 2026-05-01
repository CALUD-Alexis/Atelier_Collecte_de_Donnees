-- ============================================================
-- Schéma de base de données : Statistiques de courses hippiques
-- Sources : API PMU (REST/JSON) + Scraping Wikipedia (HTML)
-- Auteurs  : Alexis DULAC, Amaury MALISOVA — EPSI Bachelor 3
-- ============================================================

PRAGMA foreign_keys = ON;

-- Hippodromes (alimentés par l'API PMU)
CREATE TABLE IF NOT EXISTS tracks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    code         TEXT    UNIQUE NOT NULL,
    name         TEXT    NOT NULL,
    city         TEXT,
    country      TEXT    DEFAULT 'FR',
    created_at   TEXT    DEFAULT (datetime('now'))
);

-- Réunions (journée de courses sur un hippodrome)
CREATE TABLE IF NOT EXISTS meetings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    date            TEXT    NOT NULL,          -- format YYYY-MM-DD
    track_id        INTEGER REFERENCES tracks(id) ON DELETE SET NULL,
    meeting_number  INTEGER NOT NULL,
    meeting_label   TEXT,
    UNIQUE(date, meeting_number)
);

-- Courses individuelles au sein d'une réunion
CREATE TABLE IF NOT EXISTS races (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id   INTEGER REFERENCES meetings(id) ON DELETE CASCADE,
    race_number  INTEGER NOT NULL,
    name         TEXT,
    start_time   TEXT,
    distance     INTEGER,   -- en mètres
    discipline   TEXT,      -- Trot attelé / Trot monté / Plat / Obstacle
    ground_type  TEXT,      -- état de la piste
    prize_pool   REAL,      -- dotation en euros
    conditions   TEXT,
    UNIQUE(meeting_id, race_number)
);

-- Chevaux
CREATE TABLE IF NOT EXISTS horses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    age         INTEGER,
    sex         TEXT,
    breed       TEXT,
    nationality TEXT    DEFAULT 'FR',
    coat_color  TEXT,
    UNIQUE(name)
);

-- Jockeys / Drivers
CREATE TABLE IF NOT EXISTS jockeys (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    nationality TEXT    DEFAULT 'FR'
);

-- Entraîneurs
CREATE TABLE IF NOT EXISTS trainers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    nationality TEXT    DEFAULT 'FR'
);

-- Propriétaires
CREATE TABLE IF NOT EXISTS owners (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT    NOT NULL UNIQUE
);

-- Participations (lien cheval ↔ course avec stats)
CREATE TABLE IF NOT EXISTS participations (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    race_id            INTEGER REFERENCES races(id) ON DELETE CASCADE,
    horse_id           INTEGER REFERENCES horses(id),
    jockey_id          INTEGER REFERENCES jockeys(id),
    trainer_id         INTEGER REFERENCES trainers(id),
    owner_id           INTEGER REFERENCES owners(id),
    post_number        INTEGER,
    draw               INTEGER,   -- numéro de corde
    weight             REAL,      -- poids en kg
    handicap           REAL,
    odds_simple        REAL,      -- cote gagnant
    final_position     INTEGER,   -- NULL si course non courue
    finish_time        TEXT,
    distance_to_winner TEXT,
    is_non_runner      INTEGER    DEFAULT 0,
    music              TEXT,      -- forme récente (ex: "1p 2p 3p 1p")
    UNIQUE(race_id, post_number)
);

-- Hippodromes géolocalisés via OpenStreetMap / Overpass API (source secondaire)
CREATE TABLE IF NOT EXISTS hippodromes_osm (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT    NOT NULL UNIQUE,
    ville       TEXT,
    departement TEXT,
    latitude    REAL,
    longitude   REAL,
    osm_type    TEXT,   -- node / way / relation
    osm_id      TEXT,
    website     TEXT
);

-- Vue de jointure entre les deux sources (PMU + OpenStreetMap)
-- Correspondance par similarité de nom (LIKE bidirectionnel)
CREATE VIEW IF NOT EXISTS v_tracks_enriched AS
SELECT
    t.id,
    t.code,
    t.name,
    COALESCE(h.ville,      t.city)  AS city,
    COALESCE(h.departement, '')     AS departement,
    h.latitude,
    h.longitude,
    h.website,
    t.country
FROM tracks t
LEFT JOIN hippodromes_osm h
    ON UPPER(TRIM(t.name)) LIKE '%' || UPPER(TRIM(h.nom)) || '%'
    OR UPPER(TRIM(h.nom))  LIKE '%' || UPPER(TRIM(t.name)) || '%';

-- Index de performance
CREATE INDEX IF NOT EXISTS idx_races_meeting        ON races(meeting_id);
CREATE INDEX IF NOT EXISTS idx_participations_race  ON participations(race_id);
CREATE INDEX IF NOT EXISTS idx_participations_horse ON participations(horse_id);
CREATE INDEX IF NOT EXISTS idx_meetings_date        ON meetings(date);
CREATE INDEX IF NOT EXISTS idx_meetings_track       ON meetings(track_id);
