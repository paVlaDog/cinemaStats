#!/usr/bin/env python3
"""Create a local review CSV of qualifying films not yet on the site."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANDIDATES = ROOT / "data/local/films_importance_gt_16_missing.csv"
DEFAULT_CATALOG = ROOT / "data.js"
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


def build_review_rows(candidates: list[dict[str, str]], published_ids: set[str]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, str]] = {}
    for row in candidates:
        imdb_id = (row.get("imdb_id") or "").strip()
        if not imdb_id or imdb_id in published_ids:
            continue
        previous = by_id.get(imdb_id)
        if previous is None or float(row.get("importance") or 0) > float(previous.get("importance") or 0):
            by_id[imdb_id] = row

    result: list[dict[str, Any]] = []
    for row in by_id.values():
        title_ru = (row.get("title_ru") or "").strip()
        countries = (row.get("production_countries") or "").strip()
        cast = (row.get("cast") or "").strip()
        title_status = "ready" if title_ru else "english_ok"
        cast_source = "IMDb principals: documentary participants (self)" if row["imdb_id"] in {
            "tt2375605", "tt2545118", "tt7905466", "tt0386032", "tt2870648", "tt4044364", "tt0361596"
        } else ("IMDb principals" if cast else "missing in local IMDb data")

        awards: list[dict[str, Any]] = []
        if row.get("awards_json"):
            try:
                awards = json.loads(row["awards_json"])
            except json.JSONDecodeError:
                awards = []
        evidence = []
        if awards:
            evidence.append("Oscar snapshot records")
        if float(row.get("tiff_bonus") or 0) > 0:
            evidence.append("TIFF Top 100 source list")

        complete = bool(row.get("year") and row.get("title") and cast and countries)
        title_note = ""
        if row["imdb_id"] == "tt7738784":
            title_note = "IMDb identifies this entry as Peranbu; Resurrection is an alternate English title. Do not map it to Hereditary."
        result.append({
            **row,
            "review_status": "ready_for_add" if complete else "needs_review",
            "title_review_status": title_status,
            "title_review_note": title_note,
            "cast_source": cast_source,
            "tmdb_countries_status": "available" if countries else "missing",
            "tmdb_revenue_status": "available" if (row.get("revenue_usd") or "").strip() else "not_reported_by_tmdb",
            "award_evidence_status": "; ".join(evidence) if evidence else "no_matching_record; no award added",
        })

    return sorted(result, key=lambda row: (-float(row.get("importance") or 0), int(row.get("year") or 0), row.get("title", "").casefold()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    rows = build_review_rows(read_candidates(args.candidates), load_catalog_ids(args.catalog))
    fields = list(rows[0]) if rows else []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    ready = sum(row["review_status"] == "ready_for_add" for row in rows)
    english = sum(row["title_review_status"] == "english_ok" for row in rows)
    no_revenue = sum(row["tmdb_revenue_status"] != "available" for row in rows)
    print(f"Review list: {len(rows):,} unique unpublished IMDb IDs; ready: {ready:,}; English title accepted: {english:,}; TMDb revenue unavailable: {no_revenue:,}")
    print(f"Saved local review CSV: {args.output}")


if __name__ == "__main__":
    main()
