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
) -> int:
    tmdb_cache: dict[str, dict[str, Any]] = {}
    if tmdb_cache_path and tmdb_cache_path.is_file():
        tmdb_cache = json.loads(tmdb_cache_path.read_text(encoding="utf-8"))
    title_cache: dict[str, dict[str, Any]] = {}
    if title_cache_path and title_cache_path.is_file():
        title_cache = json.loads(title_cache_path.read_text(encoding="utf-8"))
    title_overrides = load_title_overrides(title_overrides_path)
    by_year: dict[int, list[dict[str, Any]]] = defaultdict(list)
    with input_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"imdb_id", "title", "original_title", "year", "genres", "imdb_rating", "imdb_votes",
                    "popularity_coefficient", "award_bonus", "importance", "awards_json"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{input_path} must contain columns {sorted(required)}")
        for row in reader:
            try:
                year = int(row["year"])
                if year < 1888 or year > 2100:
                    continue
                rating = float(row["imdb_rating"])
                votes = int(row["imdb_votes"])
                importance = float(row["importance"])
            except (TypeError, ValueError):
                continue
            film = {
                "title": row["title"],
                "original_title": row["original_title"],
                "year": year,
                "genres": [genre for genre in row["genres"].split("|") if genre],
                "director": row.get("director", ""),
                "cast": [person for person in row.get("cast", "").split("|") if person],
                "imdb_id": row["imdb_id"],
                "imdb_rating": rating,
                "imdb_votes": votes,
                "imdb_snapshot": row.get("imdb_snapshot", ""),
                "importance": importance,
                "score_components": {
                    "rating": rating,
                    "popularity": float(row["popularity_coefficient"]),
                    "awards": float(row["award_bonus"]),
                },
                "awards": parse_awards(row["awards_json"]),
            }
            tmdb = tmdb_cache.get(row["imdb_id"], {})
            film["production_countries"] = tmdb.get("production_countries", [])
            film["revenue_usd"] = tmdb.get("revenue_usd")
            film["tmdb_id"] = tmdb.get("tmdb_id")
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

    films: list[dict[str, Any]] = []
    for year in sorted(by_year):
        films.extend(sorted(by_year[year], key=lambda film: (-film["importance"], film["title"].casefold()))[:limit])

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
    args = parser.parse_args()
    if args.per_year < 1:
        raise ValueError("--per-year must be at least 1")
    if not args.input.is_file():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    count = export(args.input, args.output, args.per_year, args.tmdb_cache, args.title_cache, args.title_overrides)
    print(f"Exported {count:,} films (up to {args.per_year} per year) to {args.output}")


if __name__ == "__main__":
    main()
