#!/usr/bin/env python3
"""Create a local review CSV of qualifying films not yet on the site."""

from __future__ import annotations

import argparse
import csv
import json
import unicodedata
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANDIDATES = ROOT / "data/local/film_importance.csv"
DEFAULT_CATALOG = ROOT / "data.js"
DEFAULT_TMDB_CACHE = ROOT / "data/local/tmdb_metadata.json"
DEFAULT_TITLE_CACHE = ROOT / "data/local/tmdb_titles_ru.json"
DEFAULT_OVERRIDES = ROOT / "data/title_overrides_ru.json"
DEFAULT_OUTPUT = ROOT / "data/local/films_to_add_review.csv"


def load_catalog_ids(path: Path) -> set[str]:
    marker = "window.FILMS = "
    text = path.read_text(encoding="utf-8")
    if marker not in text:
        raise ValueError(f"{path} is not a generated CinemaStats catalog")
    films = json.loads(text.split(marker, 1)[1].strip().rstrip(";"))
    return {str(film["imdb_id"]) for film in films if film.get("imdb_id")}


def read_candidates(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "imdb_id" not in reader.fieldnames:
            raise ValueError(f"{path} must contain an imdb_id column")
        return list(reader)


def title_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(character for character in normalized if character.isalnum())


def manual_title(row: dict[str, str], overrides: list[dict[str, Any]]) -> dict[str, Any] | None:
    year = int(row.get("year") or 0)
    titles = {title_key(row.get("title", "")), title_key(row.get("original_title", ""))}
    for override in overrides:
        if int(override.get("year", -1)) == year and title_key(override.get("source_title", "")) in titles:
            return override
    return None


def award_evidence(row: dict[str, str]) -> str:
    evidence = []
    try:
        awards = json.loads(row.get("awards_json") or "[]")
    except json.JSONDecodeError:
        awards = []
    if awards:
        evidence.append("Oscar snapshot records")
    if float(row.get("tiff_bonus") or 0) > 0:
        evidence.append("TIFF Top 100 source list")
    return "; ".join(evidence) if evidence else "no matching record; no award added"


def build_review_rows(
    candidates: list[dict[str, str]],
    published_ids: set[str],
    tmdb_cache: dict[str, dict[str, Any]],
    title_cache: dict[str, dict[str, Any]],
    overrides: list[dict[str, Any]],
    min_importance: float,
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, str]] = {}
    for row in candidates:
        imdb_id = (row.get("imdb_id") or "").strip()
        if not imdb_id or imdb_id in published_ids or float(row.get("importance") or 0) < min_importance:
            continue
        previous = by_id.get(imdb_id)
        if previous is None or float(row.get("importance") or 0) > float(previous.get("importance") or 0):
            by_id[imdb_id] = row

    result: list[dict[str, Any]] = []
    for row in by_id.values():
        imdb_id = row["imdb_id"]
        tmdb = tmdb_cache.get(imdb_id, {})
        title_data = title_cache.get(imdb_id, {})
        manual = manual_title(row, overrides)
        if manual:
            title_ru = manual.get("title_ru", "")
            title_source = "manual_override"
            title_status = "ready"
        else:
            title_ru = title_data.get("title_ru", "") if title_data.get("status") == "ready" else ""
            title_source = title_data.get("source", "") if title_ru else ""
            title_status = title_data.get("status", "missing")

        countries = [item.get("name", "") for item in tmdb.get("production_countries", []) if item.get("name")]
        cast = (row.get("cast") or "").strip()
        missing_fields = []
        for field in ("director", "cast"):
            if not (row.get(field) or "").strip():
                missing_fields.append(field)
        if not countries:
            missing_fields.append("production_countries")

        title_note = ""
        if title_status in {"missing", "no_tmdb_match", "non_cyrillic_review", "alternative_review"}:
            title_note = "No verified Cyrillic title; keep the IMDb title until reviewed."

        result.append({
            **row,
            "title_ru": title_ru,
            "title_ru_source": title_source,
            "tmdb_id": tmdb.get("tmdb_id", ""),
            "production_countries": "|".join(countries),
            "revenue_usd": tmdb.get("revenue_usd") if tmdb.get("revenue_usd") is not None else "",
            "review_status": "selected_by_importance_threshold",
            "title_review_status": "ready" if title_ru else title_status,
            "title_review_note": title_note,
            "cast_source": "IMDb title.principals" if cast else "not found in local IMDb principals",
            "tmdb_countries_status": "available" if countries else tmdb.get("status", "not_queried"),
            "tmdb_revenue_status": "available" if tmdb.get("revenue_usd") is not None else "not reported by TMDb",
            "award_evidence_status": award_evidence(row),
            "missing_card_fields": "|".join(missing_fields),
        })

    return sorted(result, key=lambda row: (-float(row.get("importance") or 0), int(row.get("year") or 0), row.get("title", "").casefold()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--tmdb-cache", type=Path, default=DEFAULT_TMDB_CACHE)
    parser.add_argument("--title-cache", type=Path, default=DEFAULT_TITLE_CACHE)
    parser.add_argument("--title-overrides", type=Path, default=DEFAULT_OVERRIDES)
    parser.add_argument("--min-importance", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    tmdb_cache = json.loads(args.tmdb_cache.read_text(encoding="utf-8")) if args.tmdb_cache.is_file() else {}
    title_cache = json.loads(args.title_cache.read_text(encoding="utf-8")) if args.title_cache.is_file() else {}
    overrides = json.loads(args.title_overrides.read_text(encoding="utf-8")).get("approved", []) if args.title_overrides.is_file() else []
    rows = build_review_rows(
        read_candidates(args.candidates), load_catalog_ids(args.catalog), tmdb_cache, title_cache, overrides, args.min_importance
    )
    fields = list(rows[0]) if rows else []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    titles_ready = sum(row["title_review_status"] == "ready" for row in rows)
    title_review = len(rows) - titles_ready
    countries = sum(row["tmdb_countries_status"] == "available" for row in rows)
    revenue = sum(row["tmdb_revenue_status"] == "available" for row in rows)
    gaps = sum(bool(row["missing_card_fields"]) for row in rows)
    print(f"Review list: {len(rows):,} unique unpublished IMDb IDs at importance >= {args.min_importance:g}; Russian titles ready: {titles_ready:,}; title review needed: {title_review:,}; countries: {countries:,}; revenue: {revenue:,}; missing card fields: {gaps:,}")
    print(f"Saved local review CSV: {args.output}")


if __name__ == "__main__":
    main()
