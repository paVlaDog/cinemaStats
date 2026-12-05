#!/usr/bin/env python3
"""Fetch TMDb poster paths for the current static catalog into the local cache."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.enrich_tmdb_details import API_ROOT, RequestPacer, load_token, read_catalog, request_json, save_cache


DEFAULT_CATALOG = ROOT / "data.js"
DEFAULT_CACHE = ROOT / "data/local/tmdb_metadata.json"


def pick_poster(images: dict[str, Any]) -> tuple[str | None, str | None]:
    posters = images.get("posters", [])
    if not posters:
        return None, None
    language_rank = {"ru": 0, "en": 1, None: 2}
    posters.sort(key=lambda item: (
        language_rank.get(item.get("iso_639_1"), 3),
        -int(item.get("vote_count") or 0),
        -float(item.get("vote_average") or 0),
        -int(item.get("width") or 0),
    ))
    poster = posters[0]
    return poster.get("file_path"), poster.get("iso_639_1")


def fetch_poster(film: dict[str, Any], token: str, pacer: RequestPacer) -> tuple[str, dict[str, Any]]:
    imdb_id = str(film["imdb_id"])
    tmdb_id = film.get("tmdb_id")
    encoded_id = quote(str(tmdb_id), safe="")
    details = request_json(f"{API_ROOT}/movie/{encoded_id}?language=en-US", token, pacer)
    poster_path = details.get("poster_path")
    poster_language = None
    if not poster_path:
        images = request_json(
            f"{API_ROOT}/movie/{encoded_id}/images?include_image_language=ru,en,null",
            token,
            pacer,
        )
        poster_path, poster_language = pick_poster(images)

    return imdb_id, {
        "poster_path": poster_path,
        "poster_language": poster_language,
        "poster_status": "found" if poster_path else "not_found",
        "poster_fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--refresh", action="store_true", help="Refetch already classified poster paths")
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        raise ValueError("--workers must be between 1 and 8")
    if not args.catalog.is_file():
        raise FileNotFoundError(args.catalog)

    token = load_token()
    films = read_catalog(args.catalog)
    cache: dict[str, dict[str, Any]] = {}
    if args.cache.is_file():
        cache = json.loads(args.cache.read_text(encoding="utf-8"))

    pending = []
    missing_tmdb = 0
    for film in films:
        entry = cache.get(film["imdb_id"], {})
        if not entry.get("tmdb_id"):
            missing_tmdb += 1
            continue
        if args.refresh or entry.get("poster_status") not in {"found", "not_found"}:
            pending.append(film)

    print(f"Catalog films: {len(films):,}; poster lookups: {len(pending):,}; no TMDb ID: {missing_tmdb:,}", flush=True)
    if not pending:
        return

    pacer = RequestPacer()
    failures = 0
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(fetch_poster, {**film, **cache.get(film["imdb_id"], {})}, token, pacer): film
            for film in pending
        }
        for future in as_completed(futures):
            film = futures[future]
            imdb_id = film["imdb_id"]
            try:
                _, result = future.result()
                cache.setdefault(imdb_id, {}).update(result)
            except Exception as error:
                failures += 1
                cache.setdefault(imdb_id, {}).update({
                    "poster_status": "error",
                    "poster_error": str(error)[:300],
                    "poster_fetched_at": datetime.now(timezone.utc).isoformat(),
                })
                print(f"Poster lookup failed for {imdb_id}: {str(error)[:160]}", flush=True)
            completed += 1
            if completed % 25 == 0 or completed == len(pending):
                save_cache(args.cache, cache)
                print(f"Processed {completed:,}/{len(pending):,}", flush=True)

    found = sum(cache.get(film["imdb_id"], {}).get("poster_status") == "found" for film in films)
    not_found = sum(cache.get(film["imdb_id"], {}).get("poster_status") == "not_found" for film in films)
    print(f"Posters found: {found:,}; no poster: {not_found:,}; lookup errors: {failures:,}")
    print(f"Saved local metadata cache: {args.cache}")


if __name__ == "__main__":
    main()
