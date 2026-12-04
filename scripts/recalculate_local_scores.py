#!/usr/bin/env python3
"""Recalculate scores in the existing local IMDb/Oscar table without reading source dumps."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path

from build_film_importance import SCORE_FORMULA, calculate_award_bonuses, popularity_coefficient


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/local/film_importance.csv"


def recalculate(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames or []
        required = {"imdb_id", "title", "imdb_rating", "imdb_votes", "awards_json"}
        if not required.issubset(fields):
            raise ValueError(f"{path} must contain columns {sorted(required)}")
        rows = list(reader)

    for row in rows:
        awards = json.loads(row["awards_json"] or "[]")
        best_picture_bonus, category_award_bonus = calculate_award_bonuses(awards)
        popularity = popularity_coefficient(int(row["imdb_votes"]))
        award_bonus = best_picture_bonus + category_award_bonus
        row.update({
            "popularity_coefficient": repr(popularity),
            "best_picture_bonus": repr(best_picture_bonus),
            "category_award_bonus": repr(category_award_bonus),
            "award_bonus": repr(award_bonus),
            "award_wins": str(sum(award.get("result") == "winner" for award in awards)),
            "award_nominations": str(sum(award.get("result") != "winner" for award in awards)),
            "importance": repr(float(row["imdb_rating"]) + popularity + award_bonus),
            "formula": SCORE_FORMULA,
        })

    rows.sort(key=lambda row: (-float(row["importance"]), row.get("year", ""), row["title"].casefold()))
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        writer = csv.DictWriter(temporary, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary_path.replace(path)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Existing local IMDb/Oscar table")
    args = parser.parse_args()
    if not args.input.is_file():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    print(f"Recalculated scores for {recalculate(args.input):,} local films")
    print(f"Formula: {SCORE_FORMULA}")


if __name__ == "__main__":
    main()
