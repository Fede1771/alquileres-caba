"""Persistent history tracking for new-listing detection and price-change separation."""

from __future__ import annotations

import json
from pathlib import Path

from scraper.config import DATA_DIR
from scraper.models import ProcessedListing

HISTORY_PATH = DATA_DIR / "history.json"


def load_history(path: Path = HISTORY_PATH) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "items" in data:
                return data
        except Exception:
            pass
    return {
        "run_count": 0,
        "last_run_at": None,
        "items": {},
        "url_to_canonical": {},
    }


def save_history(history: dict, path: Path = HISTORY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_history(
    listings: list[ProcessedListing],
    history: dict,
    run_timestamp: str,
) -> tuple[dict, list[ProcessedListing], list[ProcessedListing], bool]:
    """
    Compare current listings against persisted history.
    Returns:
      (updated_history, new_listings, price_changed_listings, is_initial_selection)
    """
    is_initial = history.get("run_count", 0) == 0
    items = history.setdefault("items", {})
    url_map = history.setdefault("url_to_canonical", {})

    new_listings: list[ProcessedListing] = []
    price_changes: list[ProcessedListing] = []

    for item in listings:
        urls = [item.url] + [lnk.url for lnk in item.also_on]
        # Reuse existing canonical_id if we previously saw any of these URLs
        existing_cid = None
        if item.canonical_id in items:
            existing_cid = item.canonical_id
        else:
            for u in urls:
                if u in url_map and url_map[u] in items:
                    existing_cid = url_map[u]
                    break

        if existing_cid:
            item.canonical_id = existing_cid

        cid = item.canonical_id
        for u in urls:
            url_map[u] = cid

        prev = items.get(cid)
        if prev is None:
            item.is_new = True
            item.first_seen_at = run_timestamp
            item.price_change = None
            items[cid] = {
                "first_seen_at": run_timestamp,
                "last_seen_at": run_timestamp,
                "rent_ars": item.rent_ars,
                "expenses_ars": item.expenses_ars,
                "total_ars": item.total_ars,
                "title": item.title,
                "url": item.url,
            }
            new_listings.append(item)
        else:
            item.is_new = False
            item.first_seen_at = prev.get("first_seen_at", run_timestamp)

            prev_rent = prev.get("rent_ars")
            prev_exp = prev.get("expenses_ars")
            prev_total = prev.get("total_ars")

            changed = (
                (item.rent_ars is not None and prev_rent is not None and item.rent_ars != prev_rent)
                or (item.expenses_ars is not None and prev_exp is not None and item.expenses_ars != prev_exp)
                or (item.total_ars is not None and prev_total is not None and item.total_ars != prev_total)
            )

            if changed:
                item.price_change = {
                    "previous_rent_ars": prev_rent,
                    "previous_expenses_ars": prev_exp,
                    "previous_total_ars": prev_total,
                    "new_rent_ars": item.rent_ars,
                    "new_expenses_ars": item.expenses_ars,
                    "new_total_ars": item.total_ars,
                    "detected_at": run_timestamp,
                }
                price_changes.append(item)
            else:
                item.price_change = None

            prev["last_seen_at"] = run_timestamp
            if item.rent_ars is not None:
                prev["rent_ars"] = item.rent_ars
            if item.expenses_ars is not None:
                prev["expenses_ars"] = item.expenses_ars
            if item.total_ars is not None:
                prev["total_ars"] = item.total_ars
            prev["url"] = item.url

    history["run_count"] = history.get("run_count", 0) + 1
    history["last_run_at"] = run_timestamp
    return history, new_listings, price_changes, is_initial
