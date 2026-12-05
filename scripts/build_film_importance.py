#!/usr/bin/env python3
"""Build a personal, local film table from IMDb datasets and Oscar records.

This output is for the user's individual, local analysis. IMDb terms prohibit
publishing or repurposing dataset contents as an online/offline movie database.
The script never downloads data and never modifies its input files.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, TextIO


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RATINGS = ROOT / "data/imdb/title.ratings.tsv.gz"
DEFAULT_BASICS = ROOT / "data/imdb/title.basics.tsv.gz"
DEFAULT_OSCARS = ROOT / "data/awards/oscars.tsv"
DEFAULT_TIFF = ROOT / "data/awards/tiff_essential_100.csv"
DEFAULT_TMDB_CACHE = ROOT / "data/local/tmdb_metadata.json"
DEFAULT_OUTPUT = ROOT / "data/local/film_importance.csv"
DEFAULT_CREW = ROOT / "data/imdb/title.crew.tsv.gz"
DEFAULT_PRINCIPALS = ROOT / "data/imdb/title.principals.tsv.gz"
DEFAULT_NAMES = ROOT / "data/imdb/name.basics.tsv.gz"
MINIMUM_VOTES = 5_000
BEST_PICTURE_CATEGORIES = {
    "BEST PICTURE", "BEST MOTION PICTURE", "OUTSTANDING MOTION PICTURE",
    "OUTSTANDING PICTURE", "OUTSTANDING PRODUCTION",
}
ELIGIBLE_TITLE_TYPES = {"movie", "short"}
BEST_PICTURE_WIN_BONUS = 1.0
BEST_PICTURE_NOMINATION_BONUS = 0.2
CATEGORY_WIN_BONUS = 0.1
CATEGORY_NOMINATION_BONUS = 0.02
TIFF_AWARD_CATEGORY = "TIFF TOP 100"
TIFF_SOURCE_URL = "https://www.tiff08.ca/essential/about/essential100/"
TIFF_BASE_BONUS = 0.5
DECADE_BONUS_STEP = 0.1
PRE_2000_NON_US_PRODUCTION_BONUS = 0.5
MODERN_NON_US_PRODUCTION_BONUS = 0.3
SCORE_FORMULA = "imdb_rating + log4(imdb_votes) + popularity_age_bonus + non_us_bonus_by_year + oscar_award_base*award_year_multiplier + tiff_era_bonus_v12"


def open_tsv(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def require_columns(reader: csv.DictReader, path: Path, columns: set[str]) -> None:
    if not columns.issubset(reader.fieldnames or []):
        raise ValueError(f"{path} must contain columns {sorted(columns)}")


def read_ratings(path: Path, minimum_votes: int) -> dict[str, tuple[float, int]]:
    ratings: dict[str, tuple[float, int]] = {}
    with open_tsv(path) as source:
        reader = csv.DictReader(source, delimiter="\t")
        require_columns(reader, path, {"tconst", "averageRating", "numVotes"})
        for row in reader:
            votes = int(row["numVotes"])
            if votes >= minimum_votes:
                ratings[row["tconst"]] = (float(row["averageRating"]), votes)
    return ratings


def read_films(path: Path, ratings: dict[str, tuple[float, int]]) -> dict[str, dict[str, Any]]:
    films: dict[str, dict[str, Any]] = {}
    with open_tsv(path) as source:
        reader = csv.DictReader(source, delimiter="\t")
        require_columns(reader, path, {"tconst", "titleType", "primaryTitle", "originalTitle", "startYear", "genres"})
        for row in reader:
            imdb_id = row["tconst"]
            if imdb_id not in ratings or row["titleType"] not in ELIGIBLE_TITLE_TYPES:
                continue
            rating, votes = ratings[imdb_id]
            films[imdb_id] = {
                "imdb_id": imdb_id,
                "title": row["primaryTitle"],
                "original_title": row["originalTitle"],
                "year": row["startYear"] if row["startYear"] != "\\N" else "",
                "title_type": row["titleType"],
                "genres": "|".join(g for g in row["genres"].split(",") if g != "\\N"),
                "director_ids": [],
                "director": "",
                "cast": [],
                "imdb_rating": rating,
                "imdb_votes": votes,
                "best_picture_bonus": 0.0,
                "category_award_bonus": 0.0,
                "award_wins": 0,
                "award_nominations": 0,
                "award_keys": set(),
                "awards": [],
            }
    return films


def read_people(paths: tuple[Path, Path, Path], films: dict[str, dict[str, Any]]) -> None:
    crew_path, principals_path, names_path = paths
    if not all(path.is_file() for path in paths):
        return

    needed_ids: set[str] = set()
    with open_tsv(crew_path) as source:
        reader = csv.DictReader(source, delimiter="\t")
        require_columns(reader, crew_path, {"tconst", "directors"})
        for row in reader:
            film = films.get(row["tconst"])
            if film:
                film["director_ids"] = [] if row["directors"] == "\\N" else row["directors"].split(",")
                needed_ids.update(film["director_ids"])

    for path in (principals_path,):
        with open_tsv(path) as source:
            reader = csv.DictReader(source, delimiter="\t")
            require_columns(reader, path, {"tconst", "ordering", "nconst", "category"})
            for row in reader:
                film = films.get(row["tconst"])
                if not film:
                    continue
                if row["category"] in {"actor", "actress"}:
                    film["cast"].append((int(row["ordering"]), row["nconst"]))
                    needed_ids.add(row["nconst"])
                elif row["category"] == "self":
                    film.setdefault("self_cast", []).append((int(row["ordering"]), row["nconst"]))
                    needed_ids.add(row["nconst"])

    names: dict[str, str] = {}
    with open_tsv(names_path) as source:
        reader = csv.DictReader(source, delimiter="\t")
        require_columns(reader, names_path, {"nconst", "primaryName"})
        for row in reader:
            if row["nconst"] in needed_ids:
                names[row["nconst"]] = row["primaryName"]
    for film in films.values():
        film["director"] = ", ".join(names[person] for person in film["director_ids"] if person in names)
        # Documentaries often credit participants as "self" instead of actor/actress.
        # Use those names only when the title has no conventional cast credits.
        credits = film["cast"] or film.get("self_cast", [])
        person_ids = list(dict.fromkeys(person for _, person in sorted(credits) if person in names))
        film["cast"] = [names[person] for person in person_ids[:8]]


def add_oscar_records(path: Path, films: dict[str, dict[str, Any]]) -> int:
    matched_records = 0
    with path.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        required = {"Ceremony", "Year", "CanonicalCategory", "Category", "FilmId", "Winner", "Name", "Detail"}
        require_columns(reader, path, required)
        for row in reader:
            ids = (row.get("FilmId") or "").split("|") if row.get("FilmId") else []
            titles = row.get("Film", "").split("|") if row.get("Film") else []
            names = row["Name"].split("|") if row["Name"] else []
            details = row["Detail"].split("|") if row["Detail"] else []
            winner = (row.get("Winner") or "").strip().lower() in {"true", "1", "yes"}
            category = (row.get("CanonicalCategory") or "").strip()
            best_picture = category.upper() in BEST_PICTURE_CATEGORIES

            for index, imdb_id in enumerate(ids):
                film = films.get(imdb_id)
                if film is None:
                    continue
                award_key = (row["Ceremony"], category.upper())
                if award_key in film["award_keys"]:
                    continue
                film["award_keys"].add(award_key)
                title = titles[index] if index < len(titles) else film["title"]
                nominee = names[index] if index < len(names) else row["Name"]
                detail = details[index] if index < len(details) else (row.get("Detail") or "")
                result = "winner" if winner else "nominee"
                if best_picture:
                    # A Best Picture win replaces its nomination bonus.
                    bonus = BEST_PICTURE_WIN_BONUS if winner else BEST_PICTURE_NOMINATION_BONUS
                    film["best_picture_bonus"] = max(film["best_picture_bonus"], bonus)
                else:
                    film["category_award_bonus"] += CATEGORY_WIN_BONUS if winner else CATEGORY_NOMINATION_BONUS
                film["award_wins" if winner else "award_nominations"] += 1
                film["awards"].append({
                    "ceremony": row["Ceremony"], "honored_year": row["Year"],
                    "category": row["Category"], "result": result, "film": title,
                    "nominee": nominee, "detail": detail,
                    "source_url": "https://awardsdatabase.oscars.org/",
                })
                matched_records += 1
    return matched_records


def read_tiff_records(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"rank", "tiff_title", "tiff_director", "imdb_id", "imdb_year"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path} must contain columns {sorted(required)}")
        rows = list(reader)
    if len(rows) != 100 or {int(row["rank"]) for row in rows} != set(range(1, 101)):
        raise ValueError(f"{path} must contain all 100 TIFF ranks exactly once")
    missing = [row["rank"] for row in rows if not row["imdb_id"]]
    if missing:
        raise ValueError(f"{path} has TIFF entries without IMDb IDs at ranks: {', '.join(missing)}")
    records = {row["imdb_id"]: row for row in rows}
    if len(records) != len(rows):
        raise ValueError(f"{path} maps multiple TIFF entries to the same IMDb ID")
    return records


def tiff_award_entry(record: dict[str, str]) -> dict[str, Any]:
    return {
        "category": TIFF_AWARD_CATEGORY,
        "result": "selected",
        "rank": int(record["rank"]),
        "title": record["tiff_title"],
        "source_url": TIFF_SOURCE_URL,
    }


def add_tiff_records(path: Path, films: dict[str, dict[str, Any]]) -> int:
    records = read_tiff_records(path)
    matched = 0
    for imdb_id, record in records.items():
        film = films.get(imdb_id)
        if film is None:
            continue
        if any(award.get("category") == TIFF_AWARD_CATEGORY for award in film["awards"]):
            continue
        film["awards"].append(tiff_award_entry(record))
        matched += 1
    return matched


def read_tmdb_country_cache(path: Path) -> dict[str, list[dict[str, Any]]]:
    if not path.is_file():
        return {}
    cache = json.loads(path.read_text(encoding="utf-8"))
    return {
        imdb_id: item.get("production_countries", [])
        for imdb_id, item in cache.items()
        if isinstance(item, dict) and item.get("production_countries")
    }


def popularity_log4(votes: int) -> float:
    return math.log(votes, 4)


def popularity_age_bonus(year: int) -> float:
    if year >= 1991:
        return 0.0
    return (math.floor((1990 - year) / 10) + 1) * DECADE_BONUS_STEP


def award_year_multiplier(year: int) -> float:
    if year >= 2001:
        return 1.0
    decades_before_2001 = (2001 - year + 9) // 10
    return max(0.0, round(1.0 - decades_before_2001 * 0.1, 10))


def tiff_era_bonus(year: int) -> float:
    if year >= 2001:
        return TIFF_BASE_BONUS
    return TIFF_BASE_BONUS + (1 + math.floor((2000 - year) / 10)) * DECADE_BONUS_STEP


def non_us_production_bonus(countries: list[dict[str, Any]], year: int) -> float:
    if not countries:
        return 0.0
    has_us = any(
        str(country.get("code") or "").upper() == "US"
        or str(country.get("name") or "").casefold() in {"united states", "united states of america"}
        for country in countries
    )
    if has_us:
        return 0.0
    return MODERN_NON_US_PRODUCTION_BONUS if year >= 2000 else PRE_2000_NON_US_PRODUCTION_BONUS


def calculate_award_bonuses(awards: list[dict[str, Any]], year: int) -> tuple[float, float, float]:
    best_picture_bonus = 0.0
    category_award_bonus = 0.0
    tiff_bonus_applied = False
    for award in awards:
        winner = award.get("result") == "winner"
        category = str(award.get("category") or "").strip().upper()
        if category == TIFF_AWARD_CATEGORY:
            if not tiff_bonus_applied:
                tiff_bonus_applied = True
        elif category in BEST_PICTURE_CATEGORIES:
            bonus = BEST_PICTURE_WIN_BONUS if winner else BEST_PICTURE_NOMINATION_BONUS
            best_picture_bonus = max(best_picture_bonus, bonus)
        else:
            category_award_bonus += CATEGORY_WIN_BONUS if winner else CATEGORY_NOMINATION_BONUS
    return best_picture_bonus, category_award_bonus, tiff_era_bonus(year) if tiff_bonus_applied else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ratings", type=Path, default=DEFAULT_RATINGS)
    parser.add_argument("--basics", type=Path, default=DEFAULT_BASICS)
    parser.add_argument("--oscars", type=Path, default=DEFAULT_OSCARS)
    parser.add_argument("--tiff", type=Path, default=DEFAULT_TIFF)
    parser.add_argument("--tmdb", type=Path, default=DEFAULT_TMDB_CACHE, help="Optional local TMDb country cache")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--min-votes", type=int, default=MINIMUM_VOTES, help="Inclusive IMDb vote threshold")
    parser.add_argument("--snapshot", default="", help="IMDb dataset snapshot date (YYYY-MM-DD), if known")
    parser.add_argument("--crew", type=Path, default=DEFAULT_CREW)
    parser.add_argument("--principals", type=Path, default=DEFAULT_PRINCIPALS)
    parser.add_argument("--names", type=Path, default=DEFAULT_NAMES)
    args = parser.parse_args()
    for path in (args.ratings, args.basics, args.oscars, args.tiff):
        if not path.is_file():
            raise FileNotFoundError(f"Input file not found: {path}")
    if args.min_votes < 1:
        raise ValueError("--min-votes must be at least 1")
    if args.snapshot and (len(args.snapshot) != 10 or args.snapshot[4] != "-" or args.snapshot[7] != "-"):
        raise ValueError("--snapshot must use YYYY-MM-DD")

    ratings = read_ratings(args.ratings, args.min_votes)
    films = read_films(args.basics, ratings)
    read_people((args.crew, args.principals, args.names), films)
    matched_awards = add_oscar_records(args.oscars, films)
    matched_tiff = add_tiff_records(args.tiff, films)
    tmdb_countries = read_tmdb_country_cache(args.tmdb)

    for film in films.values():
        year = int(film["year"])
        popularity = popularity_log4(film["imdb_votes"])
        best_picture_bonus, category_award_bonus, tiff_bonus = calculate_award_bonuses(film["awards"], year)
        award_multiplier = award_year_multiplier(year)
        age_bonus = popularity_age_bonus(year)
        non_us_bonus = non_us_production_bonus(tmdb_countries.get(film["imdb_id"], []), year)
        popularity_total = popularity + age_bonus + non_us_bonus
        oscar_award_base = best_picture_bonus + category_award_bonus
        oscar_award_bonus = oscar_award_base * award_multiplier
        award_bonus = oscar_award_bonus + tiff_bonus
        film.update({
            "popularity_log4": popularity,
            "popularity_age_bonus": age_bonus,
            "non_us_bonus": non_us_bonus,
            "award_multiplier": award_multiplier,
            "oscar_award_base": oscar_award_base,
            "oscar_award_bonus": oscar_award_bonus,
            "tiff_bonus": tiff_bonus,
            "best_picture_bonus": best_picture_bonus,
            "category_award_bonus": category_award_bonus,
            "award_bonus": award_bonus,
            "importance": film["imdb_rating"] + popularity_total + award_bonus,
            "awards_json": json.dumps(film.pop("awards"), ensure_ascii=False, separators=(",", ":")),
            "cast": "|".join(film["cast"]),
            "formula": SCORE_FORMULA,
            "imdb_snapshot": args.snapshot,
            "source_scope": "personal_local_analysis_only",
        })
        film.pop("director_ids", None)
        film.pop("award_keys", None)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "imdb_id", "title", "original_title", "year", "title_type", "genres", "director", "cast",
        "imdb_rating", "imdb_votes", "imdb_snapshot", "award_multiplier", "oscar_award_base",
        "oscar_award_bonus", "popularity_log4",
        "popularity_age_bonus", "non_us_bonus", "best_picture_bonus", "category_award_bonus",
        "tiff_bonus", "award_bonus", "award_wins", "award_nominations", "importance",
        "formula", "source_scope", "awards_json",
    ]
    films_sorted = sorted(films.values(), key=lambda film: (-film["importance"], film["year"], film["title"].casefold()))
    with args.output.open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(films_sorted)

    print(f"IMDb rows retained (>= {args.min_votes:,} votes): {len(ratings):,}")
    print(f"Movies and shorts in output: {len(films):,}")
    print(f"Matched Oscar film-category records: {matched_awards:,}")
    print(f"Matched TIFF Essential 100 films: {matched_tiff:,}")
    if not all(path.is_file() for path in (args.crew, args.principals, args.names)):
        print("Director and cast are blank: provide title.crew, title.principals, and name.basics for those fields.")
    print(f"Wrote personal local table: {args.output}")


if __name__ == "__main__":
    main()
