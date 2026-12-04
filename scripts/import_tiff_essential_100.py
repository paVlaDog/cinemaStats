#!/usr/bin/env python3
"""Download TIFF's Essential 100 page and crosswalk its films to local IMDb IDs."""

from __future__ import annotations

import argparse
import csv
import html
import re
import sys
import unicodedata
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://www.tiff08.ca/essential/about/essential100/"
DEFAULT_FILM_TABLE = ROOT / "data/local/film_importance.csv"
DEFAULT_OUTPUT = ROOT / "data/awards/tiff_essential_100.csv"
MANUAL_MATCHES = {
    "ALI: FEAR EATS THE SOUL": ("tt0071141", "1974"),
    "VOYAGE IN ITALY": ("tt0046511", "1954"),
    "CITY LIGHTS": ("tt0021749", "1931"),
    "RULES OF THE GAME": ("tt0031885", "1939"),
    "THE SORROW AND THE PITY": ("tt0066904", "1969"),
    "DUST IN THE WIND": ("tt0091406", "1986"),
    "WAVELENGTH": ("tt0127354", "1967"),
    "CHRONIQUE D’UN ÉTÉ": ("tt0054745", "1961"),
}


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value).casefold()
    return "".join(character for character in decomposed if character.isalnum())


def strip_markup(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", value)).split())


def download_entries() -> list[dict[str, str]]:
    request = Request(SOURCE_URL, headers={"User-Agent": "CinemaStats personal research/1.0"})
    with urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8", errors="replace")
    paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", page, flags=re.IGNORECASE | re.DOTALL)
    paragraph = next((item for item in paragraphs if re.search(r">\s*1\s*<a\b", item, flags=re.IGNORECASE)), None)
    if not paragraph:
        raise ValueError("Could not find TIFF's Essential 100 list paragraph")
    rows = re.findall(
        r"(\d+)\s*<a\b[^>]*>(.*?)</a>\s*\((.*?)\)\s*(?:<br\s*/?>|</p>)",
        paragraph,
        flags=re.IGNORECASE | re.DOTALL,
    )
    entries = [
        {"rank": rank, "tiff_title": strip_markup(title), "tiff_director": strip_markup(director)}
        for rank, title, director in rows
    ]
    ranks = [int(entry["rank"]) for entry in entries]
    if ranks != list(range(1, 101)):
        raise ValueError(f"Expected TIFF ranks 1–100, received {len(entries)} entries")
    return entries


def load_local_films(path: Path) -> dict[str, list[dict[str, str]]]:
    titles: dict[str, list[dict[str, str]]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        for film in csv.DictReader(source):
            for title in (film.get("title", ""), film.get("original_title", "")):
                key = normalize(title)
                if key:
                    titles.setdefault(key, []).append(film)
    return titles


def director_matches(tiff_director: str, imdb_director: str) -> bool:
    expected = {normalize(part) for part in re.split(r"\s+(?:and|&)\s+|,|;", tiff_director, flags=re.IGNORECASE)}
    expected.discard("")
    expected.discard("and")
    actual = normalize(imdb_director)
    return bool(expected) and all(part in actual for part in expected)


def crosswalk(entries: list[dict[str, str]], film_table: Path) -> list[dict[str, str]]:
    titles = load_local_films(film_table)
    unresolved: list[str] = []
    for entry in entries:
        manual_match = MANUAL_MATCHES.get(entry["tiff_title"].upper())
        if manual_match:
            entry["imdb_id"], entry["imdb_year"] = manual_match
            entry["match_status"] = "manual"
            continue
        candidates_by_id: dict[str, dict[str, str]] = {}
        key = normalize(entry["tiff_title"])
        for film in titles.get(key, []):
            candidates_by_id[film["imdb_id"]] = film
        candidates = list(candidates_by_id.values())
        if len(candidates) > 1:
            directed = [film for film in candidates if director_matches(entry["tiff_director"], film.get("director", ""))]
            if len(directed) == 1:
                candidates = directed
        if len(candidates) == 1:
            match = candidates[0]
            entry["imdb_id"] = match["imdb_id"]
            entry["imdb_year"] = match.get("year", "")
            entry["match_status"] = "matched"
        else:
            entry["imdb_id"] = ""
            entry["imdb_year"] = ""
            entry["match_status"] = "ambiguous" if candidates else "unmatched"
            unresolved.append(f"{entry['rank']}. {entry['tiff_title']} ({entry['match_status']})")

    if unresolved:
        print("Review these entries and fill their IMDb IDs before scoring:")
        for item in unresolved:
            print(f"- {item}")
    return entries


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film-table", type=Path, default=DEFAULT_FILM_TABLE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not args.film_table.is_file():
        raise FileNotFoundError(f"Local film table not found: {args.film_table}")
    entries = crosswalk(download_entries(), args.film_table)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = ["rank", "tiff_title", "tiff_director", "imdb_id", "imdb_year", "match_status"]
    with args.output.open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(entries)
    matched = sum(bool(entry["imdb_id"]) for entry in entries)
    manual = sum(entry["match_status"] == "manual" for entry in entries)
    print(f"Downloaded {len(entries)} TIFF entries; mapped {matched} IMDb IDs ({manual} manually reviewed); wrote {args.output}")
    print(f"Source: {SOURCE_URL}")


if __name__ == "__main__":
    main()
