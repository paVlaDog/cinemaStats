#!/usr/bin/env python3
"""Fetch TMDb country-of-production and revenue metadata for the site catalog.

The API token is read from TMDB_ACCESS_TOKEN or the ignored local file
data/local/tmdb_access_token.txt. It is never written to generated output.
Only the current public top-20-per-year catalog is queried.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "data.js"
DEFAULT_CACHE = ROOT / "data/local/tmdb_metadata.json"
TOKEN_FILE = ROOT / "data/local/tmdb_access_token.txt"
API_ROOT = "https://api.themoviedb.org/3"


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


def read_catalog(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    marker = "window.FILMS = "
    if marker not in text:
        raise ValueError(f"{path} is not a generated CinemaStats catalog")
    data = text.split(marker, 1)[1].rsplit(";", 1)[0]
    films = json.loads(data)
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
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
                if attempt < 4:
                    time.sleep(delay)
                    continue
            message = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"TMDb API returned HTTP {error.code}: {message[:300]}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"TMDb request failed: {error}") from error
    raise RuntimeError("TMDb request retries exhausted")


def enrich_one(film: dict[str, Any], token: str, pacer: RequestPacer) -> tuple[str, dict[str, Any]]:
    imdb_id = film["imdb_id"]
    encoded_id = urllib.parse.quote(imdb_id, safe="")
    find_url = f"{API_ROOT}/find/{encoded_id}?external_source=imdb_id"
    found = request_json(find_url, token, pacer)
    candidates = found.get("movie_results", [])
    if not candidates:
        return imdb_id, {
            "status": "not_found",
            "tmdb_id": None,
            "production_countries": [],
            "revenue_usd": None,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    year = str(film.get("year", ""))
    candidate = next(
        (item for item in candidates if (item.get("release_date") or "").startswith(year)),
        candidates[0],
    )
    tmdb_id = candidate["id"]
    details = request_json(f"{API_ROOT}/movie/{tmdb_id}?language=en-US", token, pacer)
    countries = [
        {"name": item["name"], "code": item["iso_3166_1"]}
        for item in details.get("production_countries", [])
        if item.get("name")
    ]
    revenue = details.get("revenue")
    return imdb_id, {
        "status": "matched",
        "tmdb_id": tmdb_id,
        "production_countries": countries,
        "revenue_usd": int(revenue) if revenue else None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def save_cache(path: Path, cache: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Generated data.js catalog")
    parser.add_argument("--output", type=Path, default=DEFAULT_CACHE, help="Ignored local metadata cache")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent API workers (default: 4)")
    parser.add_argument("--refresh", action="store_true", help="Refetch entries already in the local cache")
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 8:
        raise ValueError("--workers must be between 1 and 8")
    if not args.catalog.is_file():
        raise FileNotFoundError(f"Catalog not found: {args.catalog}. Run scripts/export_top_films.py first.")

    token = load_token()
    films = read_catalog(args.catalog)
    cache: dict[str, Any] = {}
    if args.output.is_file():
        cache = json.loads(args.output.read_text(encoding="utf-8"))
    pending = [
        film for film in films
        if args.refresh or cache.get(film["imdb_id"], {}).get("status") not in {"matched", "not_found"}
    ]
    print(f"Catalog films: {len(films):,}; new TMDb lookups: {len(pending):,}")
    if not pending:
        print(f"No new lookups. Local cache: {args.output}")
        return

    pacer = RequestPacer()
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(enrich_one, film, token, pacer): film for film in pending}
        for future in as_completed(futures):
            film = futures[future]
            imdb_id = film["imdb_id"]
            try:
                _, cache[imdb_id] = future.result()
            except Exception as error:  # Keep a partial cache so a later run can resume.
                cache[imdb_id] = {
                    "status": "error",
                    "error": str(error),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
                print(f"Could not enrich {imdb_id} ({film.get('title', '')}): {error}")
            completed += 1
            if completed % 25 == 0 or completed == len(pending):
                save_cache(args.output, cache)
                print(f"Processed {completed:,}/{len(pending):,}")

    matched = sum(item.get("status") == "matched" for item in cache.values())
    with_countries = sum(bool(item.get("production_countries")) for item in cache.values())
    with_revenue = sum(item.get("revenue_usd") is not None for item in cache.values())
    print(f"TMDb matches: {matched:,}; with production countries: {with_countries:,}; with revenue: {with_revenue:,}")
    print(f"Saved local cache: {args.output}")


if __name__ == "__main__":
    main()
