"""Optional official Gmail saved-search alert ingestion from data/gmail_alerts.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from scraper.config import DATA_DIR
from scraper.models import RawListing, SourceStatus
from scraper.sources.common import now_iso

ALERTS_PATH = DATA_DIR / "gmail_alerts.json"


def load_gmail_alerts(path: Path = ALERTS_PATH) -> tuple[list[RawListing], Optional[SourceStatus]]:
    """
    Load listings parsed from official portal alert emails (via apps-script/gmail-alerts.gs).
    Returns ([], None) if no alerts file has been configured yet.
    """
    if not path.exists():
        return [], None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = payload.get("alerts") if isinstance(payload, dict) else payload
        if not isinstance(entries, list) or len(entries) == 0:
            return [], None
    except Exception as exc:
        return [], SourceStatus(
            source_id="gmail_alerts",
            source_name="Alertas oficiales (Gmail)",
            integrated=True,
            status="error",
            listings_found=0,
            candidates_kept=0,
            message=f"No se pudo leer data/gmail_alerts.json: {exc}",
            manual_search_url="https://mail.google.com/",
            checked_at=now_iso(),
        )

    listings: list[RawListing] = []
    for item in entries:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        source_name = str(item.get("portal") or "Alerta oficial")
        source_id = source_name.lower().replace(" ", "_")
        listings.append(RawListing(
            source_id=source_id,
            source_name=f"{source_name} (alerta)",
            external_id=str(item.get("url")),
            url=str(item["url"]),
            title=str(item.get("title") or "Aviso desde alerta oficial"),
            address=str(item.get("address") or ""),
            zone_label=str(item.get("zone") or ""),
            city_label="Capital Federal",
            rent_ars=int(item["rent_ars"]) if item.get("rent_ars") else None,
            currency=str(item.get("currency") or "ARS"),
            expenses_ars=int(item["expenses_ars"]) if item.get("expenses_ars") else None,
            ambientes=int(item["ambientes"]) if item.get("ambientes") else 3,
            dormitorios=int(item["dormitorios"]) if item.get("dormitorios") else None,
            description=str(item.get("snippet") or ""),
        ))

    return listings, SourceStatus(
        source_id="gmail_alerts",
        source_name="Alertas oficiales (Gmail)",
        integrated=True,
        status="ok",
        listings_found=len(entries),
        candidates_kept=len(listings),
        message=f"{len(listings)} avisos incorporados desde tus alertas oficiales de Gmail.",
        manual_search_url="https://mail.google.com/",
        checked_at=now_iso(),
    )
