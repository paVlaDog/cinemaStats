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
    POPULARITY_WEIGHT,
    RATING_COEFFICIENT_WEIGHT,
    SCORE_FORMULA,
    TIFF_AWARD_CATEGORY,
    calculate_award_bonuses,
    popularity_coefficient,
    rating_coefficient,
    read_tiff_records,
    tiff_award_entry,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/local/film_importance.csv"


def recalculate(path: Path, tiff_path: Path) -> tuple[int, int]:
    tiff_records = read_tiff_records(tiff_path)
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = list(reader.fieldnames or [])
        required = {"imdb_id", "title", "imdb_rating", "imdb_votes", "awards_json"}
        if not required.issubset(fields):
            raise ValueError(f"{path} must contain columns {sorted(required)}")
        if "rating_coefficient" not in fields:
            fields.insert(fields.index("imdb_rating") + 1, "rating_coefficient")
        if "rating_coefficient_weight" not in fields:
            fields.insert(fields.index("rating_coefficient") + 1, "rating_coefficient_weight")
        if "popularity_weight" not in fields:
            fields.insert(fields.index("popularity_coefficient") + 1, "popularity_weight")
        rows = list(reader)

    tiff_matches = 0
    for row in rows:
        awards = json.loads(row["awards_json"] or "[]")
        if row["imdb_id"] in tiff_records and not any(award.get("category") == TIFF_AWARD_CATEGORY for award in awards):
            awards.append(tiff_award_entry(tiff_records[row["imdb_id"]]))
            row["awards_json"] = json.dumps(awards, ensure_ascii=False, separators=(",", ":"))
            tiff_matches += 1
        best_picture_bonus, category_award_bonus = calculate_award_bonuses(awards)
        popularity = popularity_coefficient(int(row["imdb_votes"]))
        rating_component = rating_coefficient(float(row["imdb_rating"]))
        award_bonus = best_picture_bonus + category_award_bonus
        row.update({
            "rating_coefficient": repr(rating_component),
            "rating_coefficient_weight": repr(RATING_COEFFICIENT_WEIGHT),
            "popularity_coefficient": repr(popularity),
            "popularity_weight": repr(POPULARITY_WEIGHT),
            "best_picture_bonus": repr(best_picture_bonus),
            "category_award_bonus": repr(category_award_bonus),
            "award_bonus": repr(award_bonus),
            "award_wins": str(sum(award.get("result") == "winner" for award in awards)),
            "award_nominations": str(sum(award.get("result") == "nominee" for award in awards)),
            "importance": repr(rating_component * RATING_COEFFICIENT_WEIGHT + popularity * POPULARITY_WEIGHT + award_bonus),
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
    args = parser.parse_args()
    if not args.input.is_file():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    if not args.tiff.is_file():
        raise FileNotFoundError(f"TIFF crosswalk not found: {args.tiff}")
    total, tiff_matches = recalculate(args.input, args.tiff)
    print(f"Recalculated scores for {total:,} local films; added TIFF recognition to {tiff_matches:,}")
    print(f"Formula: {SCORE_FORMULA}")


if __name__ == "__main__":
    main()
