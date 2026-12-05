#!/usr/bin/env python3
"""Export up to 20 highest-scoring films per year to the static site catalog.

The source CSV is the local IMDb/Oscar analysis table. The user has chosen to
publish this personal catalog on GitHub Pages; the export intentionally omits
the full working table and unrelated source columns.
"""

from __future__ import annotations

import argparse
import csv
import json
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/local/film_importance.csv"
DEFAULT_OUTPUT = ROOT / "data.js"
DEFAULT_TMDB_CACHE = ROOT / "data/local/tmdb_metadata.json"
DEFAULT_TITLE_CACHE = ROOT / "data/local/tmdb_titles_ru.json"
DEFAULT_CAST_UPDATES = ROOT / "data/local/cast_updates.json"
DEFAULT_TITLE_OVERRIDES = ROOT / "data/title_overrides_ru.json"
MAX_PER_YEAR = 20


def parse_awards(value: str) -> list[dict[str, Any]]:
    if not value:
        return []
    awards = json.loads(value)
    for award in awards:
        award.setdefault("source_url", "https://awardsdatabase.oscars.org/")
    return awards


def title_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(character for character in normalized if character.isalnum())


def load_title_overrides(path: Path | None) -> list[dict[str, Any]]:
    if not path or not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("approved", [])


def load_existing_catalog_ids(path: Path) -> set[str]:
    marker = "window.FILMS = "
    content = path.read_text(encoding="utf-8")
    if marker not in content:
        raise ValueError(f"{path} does not contain a generated window.FILMS catalog")
    serialized = content.split(marker, 1)[1].strip().rstrip(";")
    films = json.loads(serialized)
    ids = {str(film["imdb_id"]) for film in films if film.get("imdb_id")}
    if not ids:
        raise ValueError(f"{path} contains no IMDb IDs to preserve")
    return ids


def load_include_ids(path: Path) -> set[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "imdb_id" not in reader.fieldnames:
            raise ValueError(f"{path} must contain an imdb_id column")
        return {row["imdb_id"].strip() for row in reader if row.get("imdb_id", "").strip()}


def get_manual_title(
    title: str, original_title: str, director: str, year: int, overrides: list[dict[str, Any]]
) -> dict[str, Any] | None:
    film_titles = {title_key(title), title_key(original_title)}
    for override in overrides:
        if int(override.get("year", -1)) != year:
            continue
        if title_key(override.get("source_title", "")) not in film_titles:
            continue
        required_director = override.get("director")
        if required_director and title_key(required_director) != title_key(director):
            continue
        return override
    return None


def export(
    input_path: Path,
    output_path: Path,
    limit: int,
    tmdb_cache_path: Path | None = DEFAULT_TMDB_CACHE,
    title_cache_path: Path | None = DEFAULT_TITLE_CACHE,
    title_overrides_path: Path | None = DEFAULT_TITLE_OVERRIDES,
    preserve_imdb_ids: set[str] | None = None,
    min_importance: float | None = None,
) -> int:
    cast_updates = json.loads(DEFAULT_CAST_UPDATES.read_text(encoding="utf-8")) if DEFAULT_CAST_UPDATES.is_file() else {}
    tmdb_cache: dict[str, dict[str, Any]] = {}
    if tmdb_cache_path and tmdb_cache_path.is_file():
        tmdb_cache = json.loads(tmdb_cache_path.read_text(encoding="utf-8"))
    title_cache: dict[str, dict[str, Any]] = {}
    if title_cache_path and title_cache_path.is_file():
        title_cache = json.loads(title_cache_path.read_text(encoding="utf-8"))
    title_overrides = load_title_overrides(title_overrides_path)
    by_year: dict[int, list[dict[str, Any]]] = defaultdict(list)
    exported_ids: set[str] = set()
    below_threshold_ids: set[str] = set()
    with input_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"imdb_id", "title", "original_title", "year", "genres", "imdb_rating", "imdb_votes",
                    "award_multiplier", "oscar_award_base", "oscar_award_bonus", "popularity_log4",
                    "popularity_age_bonus", "non_us_bonus", "tiff_bonus", "award_bonus", "importance", "awards_json"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{input_path} must contain columns {sorted(required)}")
        for row in reader:
            if preserve_imdb_ids is not None and row["imdb_id"] not in preserve_imdb_ids:
                continue
            try:
                year = int(row["year"])
                if year < 1888 or year > 2100:
                    continue
                rating = float(row["imdb_rating"])
                votes = int(row["imdb_votes"])
                importance = float(row["importance"])
            except (TypeError, ValueError):
                continue
            if min_importance is not None and importance < min_importance:
                below_threshold_ids.add(row["imdb_id"])
                continue
            cast = [person for person in row.get("cast", "").split("|") if person]
            if len(cast) != len(set(cast)):
                cast = cast_updates.get(row["imdb_id"], list(dict.fromkeys(cast)))
            film = {
                "title": row["title"],
                "original_title": row["original_title"],
                "year": year,
                "genres": [genre for genre in row["genres"].split("|") if genre],
                "director": row.get("director", ""),
                "cast": cast,
                "imdb_id": row["imdb_id"],
                "imdb_rating": rating,
                "imdb_votes": votes,
                "imdb_snapshot": row.get("imdb_snapshot", ""),
                "importance": importance,
                "score_components": {
                    "rating": rating,
                    "popularity": float(row["popularity_log4"]) + float(row["popularity_age_bonus"]) + float(row["non_us_bonus"]),
                    "popularity_log4": float(row["popularity_log4"]),
                    "popularity_age_bonus": float(row["popularity_age_bonus"]),
                    "non_us_bonus": float(row["non_us_bonus"]),
                    "award_multiplier": float(row["award_multiplier"]),
                    "oscar_award_base": float(row["oscar_award_base"]),
                    "oscar_awards": float(row["oscar_award_bonus"]),
                    "awards": float(row["award_bonus"]),
                    "tiff_bonus": float(row["tiff_bonus"]),
                },
                "awards": parse_awards(row["awards_json"]),
            }
            exported_ids.add(row["imdb_id"])
            tmdb = tmdb_cache.get(row["imdb_id"], {})
            film["production_countries"] = tmdb.get("production_countries", [])
            film["revenue_usd"] = tmdb.get("revenue_usd")
            film["tmdb_id"] = tmdb.get("tmdb_id")
            film["poster_path"] = tmdb.get("poster_path")
            localized = title_cache.get(row["imdb_id"], {})
            manual = get_manual_title(row["title"], row["original_title"], row.get("director", ""), year, title_overrides)
            if manual:
                film["title_ru"] = manual["title_ru"]
                film["title_ru_source"] = "CinemaStats editorial override"
                film["title_ru_alternatives"] = manual.get("alternatives_ru", [])
            elif localized.get("status") == "ready" and localized.get("title_ru"):
                film["title_ru"] = localized["title_ru"]
                film["title_ru_source"] = "TMDb Russian translation"
                film["title_ru_alternatives"] = []
            else:
                film["title_ru"] = ""
                film["title_ru_source"] = ""
                film["title_ru_alternatives"] = []
            by_year[year].append(film)

    if preserve_imdb_ids is not None:
        missing_ids = preserve_imdb_ids - exported_ids - below_threshold_ids
        if missing_ids:
            sample = ", ".join(sorted(missing_ids)[:5])
            raise ValueError(f"Cannot preserve catalog: {len(missing_ids)} existing IMDb IDs are missing from {input_path}: {sample}")

    films: list[dict[str, Any]] = []
    for year in sorted(by_year):
        ranked = sorted(by_year[year], key=lambda film: (-film["importance"], film["title"].casefold()))
        films.extend(ranked if preserve_imdb_ids is not None else ranked[:limit])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = "// Generated by scripts/export_top_films.py; do not edit by hand.\n"
    content += "window.FILMS = " + json.dumps(films, ensure_ascii=False, separators=(",", ":")) + ";\n"
    output_path.write_text(content, encoding="utf-8")
    return len(films)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Local joined CSV")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Public JavaScript catalog")
    parser.add_argument("--tmdb-cache", type=Path, default=DEFAULT_TMDB_CACHE, help="Optional local TMDb metadata cache")
    parser.add_argument("--title-cache", type=Path, default=DEFAULT_TITLE_CACHE, help="Optional local Russian-title cache")
    parser.add_argument("--title-overrides", type=Path, default=DEFAULT_TITLE_OVERRIDES, help="Reviewed Russian-title overrides")
    parser.add_argument("--per-year", type=int, default=MAX_PER_YEAR, help="Maximum exported films per year")
    parser.add_argument("--preserve-existing-catalog", action="store_true", help="Keep the current data.js IMDb ID selection instead of choosing a new top list")
    parser.add_argument("--include-csv", type=Path, help="Add IMDb IDs from a local review CSV and preserve every current catalog film")
    parser.add_argument("--min-importance", type=float, help="Exclude films below this importance threshold")
    args = parser.parse_args()
    if args.per_year < 1:
        raise ValueError("--per-year must be at least 1")
    if not args.input.is_file():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    preserve_ids = load_existing_catalog_ids(args.output) if args.preserve_existing_catalog or args.include_csv else None
    if args.include_csv:
        preserve_ids.update(load_include_ids(args.include_csv))
    count = export(args.input, args.output, args.per_year, args.tmdb_cache, args.title_cache, args.title_overrides, preserve_ids, args.min_importance)
    if args.include_csv:
        selection = f"current catalog plus IMDb IDs from {args.include_csv}"
    else:
        selection = "from the existing catalog" if preserve_ids is not None else f"up to {args.per_year} per year"
    print(f"Exported {count:,} films ({selection}) to {args.output}")


if __name__ == "__main__":
    main()
