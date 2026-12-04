#!/usr/bin/env python3
"""Build a local Russian-title table for the exported film catalog.

Reads TMDb IDs from data.js / the local TMDb cache, prefers Russian (RU)
translations, and checks RU alternative titles when no Cyrillic translation is
available. Results and the review report stay under ignored data/local/.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "data.js"
DEFAULT_METADATA = ROOT / "data/local/tmdb_metadata.json"
DEFAULT_CACHE = ROOT / "data/local/tmdb_titles_ru.json"
DEFAULT_REVIEW = ROOT / "data/local/tmdb_titles_review.csv"
DEFAULT_OVERRIDES = ROOT / "data/title_overrides_ru.json"
TOKEN_FILE = ROOT / "data/local/tmdb_access_token.txt"
API_ROOT = "https://api.themoviedb.org/3"
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
COMPLETE_STATUSES = {"ready", "alternative_review", "missing", "non_cyrillic_review", "no_tmdb_match"}


class RequestPacer:
    def __init__(self, min_interval: float = 0.12) -> None:
        self.min_interval = min_interval
        self.lock = threading.Lock()
        self.next_request = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = max(0.0, self.next_request - now)
            self.next_request = max(now, self.next_request) + self.min_interval
        if delay:
            time.sleep(delay)


def load_token() -> str:
    token = os.environ.get("TMDB_ACCESS_TOKEN", "").strip()
    if token:
        return token
    if TOKEN_FILE.is_file():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if token:
            return token
    raise RuntimeError(
        "TMDb token not found. Set TMDB_ACCESS_TOKEN or save the API Read Access Token "
        f"in {TOKEN_FILE} (this path is gitignored)."
    )


def read_films(catalog_path: Path, metadata_path: Path) -> list[dict[str, Any]]:
    text = catalog_path.read_text(encoding="utf-8")
    marker = "window.FILMS = "
    if marker not in text:
        raise ValueError(f"{catalog_path} is not a generated CinemaStats catalog")
    films = json.loads(text.split(marker, 1)[1].rsplit(";", 1)[0])
    metadata: dict[str, Any] = {}
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    for film in films:
        local = metadata.get(film.get("imdb_id", ""), {})
        film["tmdb_id"] = film.get("tmdb_id") or local.get("tmdb_id")
    return [film for film in films if film.get("imdb_id")]


def request_json(url: str, token: str, pacer: RequestPacer) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "CinemaStats/1.0 (personal catalog)",
    }
    for attempt in range(5):
        pacer.wait()
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 429 or 500 <= error.code < 600:
                retry_after = error.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                if attempt < 4:
                    time.sleep(delay)
                    continue
            raise RuntimeError(f"TMDb API returned HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < 4:
                time.sleep(2**attempt)
                continue
            raise RuntimeError(f"TMDb request failed: {error}") from error
    raise RuntimeError("TMDb request retries exhausted")


def has_cyrillic(value: str) -> bool:
    return bool(CYRILLIC.search(value))


def enrich_one(film: dict[str, Any], token: str, pacer: RequestPacer) -> tuple[str, dict[str, Any]]:
    imdb_id = film["imdb_id"]
    tmdb_id = int(film["tmdb_id"])
    translations = request_json(f"{API_ROOT}/movie/{tmdb_id}/translations", token, pacer)
    russian = [item for item in translations.get("translations", []) if item.get("iso_639_1") == "ru"]
    russian.sort(key=lambda item: (item.get("iso_3166_1") != "RU", item.get("iso_3166_1") or ""))
    ru_translation = next(
        (item for item in russian if (item.get("data", {}).get("title") or "").strip()),
        None,
    )
    title = ((ru_translation or {}).get("data", {}).get("title") or "").strip()
    source = "tmdb_translation_ru" if title else ""
    candidates: list[dict[str, str]] = []
    if title:
        candidates.append({
            "title": title,
            "source": source,
            "region": (ru_translation or {}).get("iso_3166_1", ""),
        })

    alternatives: list[dict[str, str]] = []
    if not title or not has_cyrillic(title):
        query = urllib.parse.urlencode({"country": "RU"})
        alternative_data = request_json(
            f"{API_ROOT}/movie/{tmdb_id}/alternative_titles?{query}", token, pacer
        )
        alternatives = [
            {
                "title": str(item.get("title", "")).strip(),
                "type": str(item.get("type", "")).strip(),
            }
            for item in alternative_data.get("titles", [])
            if str(item.get("title", "")).strip()
        ]
        candidates.extend({"title": item["title"], "source": "tmdb_alternative_ru", "region": "RU"}
                          for item in alternatives)
        cyrillic_alternative = next((item for item in alternatives if has_cyrillic(item["title"])), None)
        if cyrillic_alternative:
            title = cyrillic_alternative["title"]
            source = "tmdb_alternative_ru"

    if not title:
        status = "missing"
    elif source == "tmdb_alternative_ru":
        status = "alternative_review"
    elif not has_cyrillic(title):
        status = "non_cyrillic_review"
    else:
        status = "ready"

    return imdb_id, {
        "status": status,
        "title_ru": title,
        "source": source,
        "tmdb_id": tmdb_id,
        "catalog_title": film.get("title", ""),
        "original_title": film.get("original_title", ""),
        "year": film.get("year"),
        "alternatives_ru": alternatives,
        "candidates": candidates,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def save_cache(path: Path, cache: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def title_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(character for character in normalized if character.isalnum())


def has_approved_override(film: dict[str, Any], overrides: list[dict[str, Any]]) -> bool:
    film_titles = {title_key(film.get("title", "")), title_key(film.get("original_title", ""))}
    for override in overrides:
        if int(override.get("year", -1)) != int(film.get("year", -2)):
            continue
        if title_key(override.get("source_title", "")) not in film_titles:
            continue
        if override.get("director") and title_key(override["director"]) != title_key(film.get("director", "")):
            continue
        return True
    return False


def write_reports(
    cache: dict[str, Any], review_path: Path, films: list[dict[str, Any]], overrides: list[dict[str, Any]]
) -> None:
    catalog_by_id = {film.get("imdb_id"): film for film in films}
    rows = [
        {
            "year": item.get("year", ""),
            "imdb_id": imdb_id,
            "tmdb_id": item.get("tmdb_id", ""),
            "catalog_title": item.get("catalog_title", ""),
            "original_title": item.get("original_title", ""),
            "title_ru": item.get("title_ru", ""),
            "source": item.get("source", ""),
            "status": item.get("status", ""),
            "alternative_titles_ru": " | ".join(
                f"{alt.get('title', '')} [{alt.get('type', '')}]".rstrip(" []")
                for alt in item.get("alternatives_ru", [])
            ),
            "error": item.get("error", ""),
        }
        for imdb_id, item in cache.items()
    ]
    rows.sort(key=lambda row: (int(row["year"] or 0), str(row["catalog_title"]).casefold()))
    review_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "year", "imdb_id", "tmdb_id", "catalog_title", "original_title", "title_ru",
        "source", "status", "alternative_titles_ru", "error",
    ]
    with review_path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(
            row for row in rows
            if row["status"] != "ready"
            and not has_approved_override(catalog_by_id.get(row["imdb_id"], {}), overrides)
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Generated data.js")
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA, help="Local TMDb metadata cache")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="Local Russian-title cache")
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW, help="CSV report of titles needing review")
    parser.add_argument("--title-overrides", type=Path, default=DEFAULT_OVERRIDES, help="Reviewed Russian-title overrides")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent API workers (default: 4)")
    parser.add_argument("--refresh", action="store_true", help="Refetch all catalog titles")
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        raise ValueError("--workers must be between 1 and 8")
    if not args.catalog.is_file():
        raise FileNotFoundError(f"Catalog not found: {args.catalog}")

    token = load_token()
    films = read_films(args.catalog, args.metadata)
    cache: dict[str, Any] = {}
    if args.cache.is_file():
        cache = json.loads(args.cache.read_text(encoding="utf-8"))
    no_tmdb_id = [film for film in films if not film.get("tmdb_id")]
    for film in no_tmdb_id:
        cache[film["imdb_id"]] = {
            "status": "no_tmdb_match",
            "title_ru": "",
            "source": "",
            "tmdb_id": None,
            "catalog_title": film.get("title", ""),
            "original_title": film.get("original_title", ""),
            "year": film.get("year"),
            "alternatives_ru": [],
            "candidates": [],
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    pending = [
        film for film in films
        if film.get("tmdb_id") and (
            args.refresh or cache.get(film["imdb_id"], {}).get("status") not in COMPLETE_STATUSES
        )
    ]
    print(
        f"Catalog films: {len(films):,}; with TMDb IDs: {len(films) - len(no_tmdb_id):,}; "
        f"new lookups: {len(pending):,}",
        flush=True,
    )
    if pending:
        pacer = RequestPacer()
        completed = 0
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            futures = {executor.submit(enrich_one, film, token, pacer): film for film in pending}
            for future in as_completed(futures):
                film = futures[future]
                imdb_id = film["imdb_id"]
                try:
                    _, cache[imdb_id] = future.result()
                except Exception as error:  # Keep a partial cache so the next run can resume.
                    cache[imdb_id] = {
                        "status": "error",
                        "title_ru": "",
                        "catalog_title": film.get("title", ""),
                        "original_title": film.get("original_title", ""),
                        "year": film.get("year"),
                        "tmdb_id": film.get("tmdb_id"),
                        "error": str(error),
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                    }
                completed += 1
                if completed % 25 == 0 or completed == len(pending):
                    save_cache(args.cache, cache)
                    print(f"Processed {completed:,}/{len(pending):,}", flush=True)

    save_cache(args.cache, cache)
    overrides: list[dict[str, Any]] = []
    if args.title_overrides.is_file():
        overrides = json.loads(args.title_overrides.read_text(encoding="utf-8")).get("approved", [])
    write_reports(cache, args.review, films, overrides)
    counts: dict[str, int] = {}
    for item in cache.values():
        status = item.get("status", "unknown")
        counts[status] = counts.get(status, 0) + 1
    print("Statuses: " + ", ".join(f"{key}={value:,}" for key, value in sorted(counts.items())))
    print(f"Full local table: {args.cache}")
    print(f"Review report: {args.review}")


if __name__ == "__main__":
    main()
