#!/usr/bin/env python3
"""Recalculate scores in the existing local IMDb/Oscar table without reading source dumps."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path

from build_film_importance import (
    DEFAULT_TIFF,
    DEFAULT_TMDB_CACHE,
    SCORE_FORMULA,
    TIFF_AWARD_CATEGORY,
    calculate_award_bonuses,
    non_us_production_bonus,
    popularity_age_bonus,
    popularity_log4,
    read_tmdb_country_cache,
    read_tiff_records,
    award_year_multiplier,
    tiff_award_entry,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/local/film_importance.csv"


def recalculate(path: Path, tiff_path: Path, tmdb_path: Path) -> tuple[int, int]:
    tiff_records = read_tiff_records(tiff_path)
    tmdb_countries = read_tmdb_country_cache(tmdb_path)
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = list(reader.fieldnames or [])
        required = {"imdb_id", "title", "imdb_rating", "imdb_votes", "awards_json"}
        if not required.issubset(fields):
            raise ValueError(f"{path} must contain columns {sorted(required)}")
        obsolete_fields = {"rating_coefficient", "rating_coefficient_weight", "popularity_coefficient", "popularity_weight", "popularity_log2", "rating_multiplier"}
        fields = [field for field in fields if field not in obsolete_fields]
        for field in ("award_multiplier", "oscar_award_base", "oscar_award_bonus", "popularity_log4", "popularity_age_bonus", "non_us_bonus", "tiff_bonus"):
            if field not in fields:
                fields.insert(fields.index("imdb_votes") + 1, field)
        rows = list(reader)

    tiff_matches = 0
    for row in rows:
        awards = json.loads(row["awards_json"] or "[]")
        if row["imdb_id"] in tiff_records and not any(award.get("category") == TIFF_AWARD_CATEGORY for award in awards):
            awards.append(tiff_award_entry(tiff_records[row["imdb_id"]]))
            row["awards_json"] = json.dumps(awards, ensure_ascii=False, separators=(",", ":"))
            tiff_matches += 1
        year = int(row["year"])
        best_picture_bonus, category_award_bonus, tiff_bonus = calculate_award_bonuses(awards, year)
        award_multiplier = award_year_multiplier(year)
        popularity = popularity_log4(int(row["imdb_votes"]))
        age_bonus = popularity_age_bonus(year)
        non_us_bonus = non_us_production_bonus(tmdb_countries.get(row["imdb_id"], []), year)
        oscar_award_base = best_picture_bonus + category_award_bonus
        oscar_award_bonus = oscar_award_base * award_multiplier
        award_bonus = oscar_award_bonus + tiff_bonus
        row.update({
            "award_multiplier": repr(award_multiplier),
            "oscar_award_base": repr(oscar_award_base),
            "oscar_award_bonus": repr(oscar_award_bonus),
            "popularity_log4": repr(popularity),
            "popularity_age_bonus": repr(age_bonus),
            "non_us_bonus": repr(non_us_bonus),
            "best_picture_bonus": repr(best_picture_bonus),
            "category_award_bonus": repr(category_award_bonus),
            "tiff_bonus": repr(tiff_bonus),
            "award_bonus": repr(award_bonus),
            "award_wins": str(sum(award.get("result") == "winner" for award in awards)),
            "award_nominations": str(sum(award.get("result") == "nominee" for award in awards)),
            "importance": repr(float(row["imdb_rating"]) + popularity + age_bonus + non_us_bonus + award_bonus),
            "formula": SCORE_FORMULA,
        })

    rows.sort(key=lambda row: (-float(row["importance"]), row.get("year", ""), row["title"].casefold()))
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        writer = csv.DictWriter(temporary, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary_path.replace(path)
    return len(rows), tiff_matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Existing local IMDb/Oscar table")
    parser.add_argument("--tiff", type=Path, default=DEFAULT_TIFF, help="TIFF Essential 100 crosswalk")
    parser.add_argument("--tmdb", type=Path, default=DEFAULT_TMDB_CACHE, help="Optional local TMDb country cache")
    args = parser.parse_args()
    if not args.input.is_file():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    if not args.tiff.is_file():
        raise FileNotFoundError(f"TIFF crosswalk not found: {args.tiff}")
    total, tiff_matches = recalculate(args.input, args.tiff, args.tmdb)
    print(f"Recalculated scores for {total:,} local films; added TIFF recognition to {tiff_matches:,}")
    print(f"Formula: {SCORE_FORMULA}")


if __name__ == "__main__":
    main()
