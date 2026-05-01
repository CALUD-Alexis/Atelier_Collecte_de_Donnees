# Rapport de Synthèse — Atelier Collecte de Données
**EPSI Bachelor 3 — DevOps**
**Auteurs : Alexis DULAC & Amaury MALISOVA**
**Date : Mai 2026**

---

## 1. Objectif du projet

L'objectif de ce projet est de concevoir et réaliser un pipeline ETL complet centré sur les **statistiques de courses hippiques françaises**. L'idée centrale est d'agréger des données officielles de courses provenant du PMU (Pari Mutuel Urbain) — organisateur des paris hippiques en France — et de les enrichir avec des informations géographiques sur les hippodromes pour constituer une base de données cohérente et exploitable.

À terme, cette base de données permettrait de construire des modèles prédictifs sur les performances des chevaux en croisant : la forme récente (musique), la discipline, les conditions de piste, le poids porté et les cotes.

---

## 2. Architecture du pipeline

Le pipeline est développé en **Python** et suit une architecture ETL en trois phases distinctes :

```
Sources externes
   │
   ├─ [Source 1] API REST PMU  ──────────────────────────────────────┐
   │  https://online.turfinfo.api.pmu.fr/rest/client/1               │
   │  Format : JSON                                                   │
   │                                                                  ▼
   └─ [Source 2] Scraping Wikipedia ──────────────────►  EXTRACT → TRANSFORM → LOAD → SQLite
      https://fr.wikipedia.org/wiki/Liste_des_hippodromes_de_France
      Format : HTML
```

### Structure du projet

```
Atelier_Collecte_de_Donnees/
├── main.py                        # Point d'entrée
├── config.py                      # Configuration (URLs, chemins, délais)
├── requirements.txt               # Dépendances Python
├── database/
│   ├── schema.sql                 # Schéma SQLite (DDL)
│   └── horse_racing.db            # Base de données générée
├── src/
│   ├── extract/
│   │   ├── pmu_extractor.py       # Extraction API PMU
│   │   └── wiki_scraper.py        # Scraping Wikipedia
│   ├── transform/
│   │   └── transformer.py         # Nettoyage & normalisation
│   ├── load/
│   │   └── loader.py              # Chargement SQLite
│   └── pipeline.py                # Orchestrateur ETL
└── diagrams/
    └── schema.dbml                # Schéma pour dbdiagram.io
```

---

## 3. Sources de données

### Source 1 — API REST PMU (JSON)

- **URL de base :** `https://online.turfinfo.api.pmu.fr/rest/client/1`
- **Type :** API REST publique, sans authentification
- **Format :** JSON
- **Endpoints utilisés :**
  | Endpoint | Données extraites |
  |---|---|
  | `/programme/{DDMMYYYY}` | Programme du jour : réunions, hippodromes, courses |
  | `/programme/{date}/R{n}/C{n}/participants` | Liste des partants avec cotes, poids, jockey, entraîneur |
  | `/programme/{date}/R{n}/C{n}/rapports-definitifs` | Résultats finaux (disponibles après la course) |

- **Fenêtre temporelle :** 7 derniers jours (paramétrable via `--days`)
- **Contenu :** courses de trot attelé/monté, plat et obstacle sur tous les hippodromes français

### Source 2 — API Overpass / OpenStreetMap (JSON)

- **URL :** `https://overpass-api.de/api/interpreter`
- **Type :** API REST publique (requête Overpass QL), format JSON
- **Données extraites :** hippodromes géolocalisés (nom, ville, latitude, longitude, type OSM, site web)
- **Requête utilisée :** sélection de tous les éléments OSM avec `sport=horse_racing` ou `leisure=horse_racing` dans le bounding box France métropolitaine (42°N–51.5°N, -5.5°E–9.5°E)
- **Rôle :** enrichissement géographique des hippodromes PMU avec coordonnées GPS

---

## 4. Stratégie de transformation

### 4.1 Normalisation des données

Toutes les fonctions de nettoyage sont centralisées dans `src/transform/transformer.py` :

| Champ | Problème initial | Traitement appliqué |
|---|---|---|
| Noms (chevaux, jockeys) | Casse mixte, espaces multiples, caractères spéciaux | `UPPER()` + regex de nettoyage |
| Dates | Formats variés (`DDMMYYYY`, `DD/MM/YYYY`, `YYYY-MM-DD`) | Parsing multi-format → ISO 8601 |
| Heures de départ | Peut être `"13:45:00"` ou millisecondes | Extraction `HH:MM` |
| Discipline | Codes internes PMU (`TROT_ATTELE`, `PLAT`, …) | Table de correspondance → français |
| État de piste | Codes internes (`BON_SOUPLE`, `LOURD`, …) | Table de correspondance → français |
| Sexe du cheval | Codes lettres (`M`, `H`, `F`) | Correspondance → Mâle/Hongre/Femelle |
| Cotes | Entier ou décimal PMU | Cast `float`, valeurs nulles ou négatives filtrées |

### 4.2 Jointure des sources

La jointure entre les hippodromes PMU et les hippodromes OpenStreetMap est réalisée via une **vue SQL** (`v_tracks_enriched`) sur correspondance de nom partielle (LIKE bidirectionnel), car les noms peuvent différer entre les deux sources (ex: "VINCENNES" vs "Hippodrome de Paris-Vincennes").

### 4.3 Idempotence

Le pipeline utilise `INSERT OR IGNORE` sur toutes les tables. On peut relancer le pipeline plusieurs fois sans créer de doublons. Les clés uniques définies dans le schéma garantissent la cohérence.

---

## 5. Modèle de données

Le schéma relationnel comporte **9 tables** :

| Table | Rôle | Source |
|---|---|---|
| `tracks` | Hippodromes | PMU API |
| `meetings` | Réunions (journée + hippodrome) | PMU API |
| `races` | Courses individuelles | PMU API |
| `horses` | Chevaux | PMU API |
| `jockeys` | Jockeys et Drivers | PMU API |
| `trainers` | Entraîneurs | PMU API |
| `owners` | Propriétaires | PMU API |
| `participations` | Engagement cheval/course + résultats | PMU API |
| `hippodromes_osm` | Enrichissement géographique (GPS) | API Overpass/OpenStreetMap |

La vue `v_tracks_enriched` fusionne `tracks` et `hippodromes_osm` pour ajouter les coordonnées GPS.

---

## 6. Instructions d'exécution

```bash
# Installation des dépendances
pip install -r requirements.txt

# Exécution du pipeline (7 derniers jours par défaut)
python main.py

# Exécution sur une fenêtre personnalisée
python main.py --days 14

# Consultation de la base générée
sqlite3 database/horse_racing.db ".tables"
sqlite3 database/horse_racing.db "SELECT COUNT(*) FROM participations;"
```

---

## 7. Difficultés techniques rencontrées

### 7.1 Variabilité de la structure JSON de l'API PMU

L'API PMU ne dispose pas de documentation officielle publique. Certains champs changent de nom selon le type de course (ex: `driver` pour le trot, `jockey` pour le galop) ou selon que la course a déjà eu lieu ou non. Le code gère ces variantes avec des opérateurs `or` en chaîne (`p.get("driver") or p.get("jockey")`).

### 7.2 Disponibilité des résultats

Les résultats définitifs (`rapports-definitifs`) ne sont disponibles qu'après la course. Pour les courses du jour, cet endpoint retourne une 404, ce qui est géré silencieusement dans le code.

### 7.3 User-Agent et API Overpass

L'API Overpass (OpenStreetMap) retourne une erreur 406 si le `User-Agent` contient `Mozilla/5.0`, car elle le confond avec un navigateur et change son comportement HTTP. La solution est d'utiliser un User-Agent applicatif court (`EPSI-ETL/1.0`).

### 7.4 Correspondance des noms d'hippodromes

Les noms entre les deux sources ne correspondent pas exactement (PMU utilise des codes et abréviations, OSM des noms complets). La jointure est faite via une vue SQL avec LIKE bidirectionnel, ce qui couvre la majorité des cas sans nécessiter une table de correspondance manuelle.

### 7.5 Respect des serveurs

Pour ne pas surcharger les serveurs (API PMU et Wikipedia), un délai de 0,5 seconde est introduit entre chaque requête individuelle via `time.sleep(config.REQUEST_DELAY)`.

---

## 8. Résultats obtenus

Après exécution du pipeline sur 7 jours :

| Table | Volume approximatif |
|---|---|
| `tracks` | ~15–30 hippodromes |
| `meetings` | ~30–50 réunions |
| `races` | ~150–300 courses |
| `horses` | ~1 500–3 000 chevaux |
| `jockeys` | ~200–400 drivers/jockeys |
| `trainers` | ~200–400 entraîneurs |
| `participations` | ~3 000–8 000 engagements |
| `hippodromes_osm` | ~308 hippodromes géolocalisés |

*(Les volumes varient selon les jours de la semaine et la saison des courses.)*
