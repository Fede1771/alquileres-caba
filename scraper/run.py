"""Main daily pipeline orchestrator for the CABA apartment finder."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from scraper.classifier import classify_listing
from scraper.config import (
    DATA_DIR,
    FETCH_CEILING_ARS,
    MAX_TOTAL_ARS,
    WEB_PUBLIC_DATA_DIR,
    WITHIN_10_MIN_THRESHOLD,
)
from scraper.dedup import deduplicate_listings, make_canonical_id
from scraper.emailer import build_email_content, save_email_preview, send_gmail_smtp
from scraper.geo import GeoService
from scraper.history import apply_history, load_history, save_history
from scraper.models import (
    ProcessedListing,
    RawListing,
    RequirementCheck,
    SourceLink,
    SourceStatus,
    WalkRoute,
)
from scraper.sources.common import now_iso
from scraper.sources.gmail_alerts import load_gmail_alerts
from scraper.sources.registry import ACTIVE_FETCHERS, get_non_integrated_sources


def _sort_listings(items: list[ProcessedListing]) -> None:
    status_rank = {"cumple": 0, "posible_candidato": 1, "no_cumple": 2}
    items.sort(
        key=lambda x: (
            status_rank[x.overall_status],
            0 if x.within_10min else 1,
            x.min_primary_walk_min if x.min_primary_walk_min is not None else 999,
            x.total_ars if x.total_ars is not None else (x.rent_ars or 9_999_999),
        )
    )


def _dict_to_processed_listing(d: dict) -> ProcessedListing:
    return ProcessedListing(
        canonical_id=d["canonical_id"],
        primary_source_id=d["primary_source_id"],
        primary_source_name=d["primary_source_name"],
        url=d["url"],
        also_on=[SourceLink(**lnk) for lnk in d.get("also_on", [])],
        title=d["title"],
        address=d["address"],
        normalized_address=d.get("normalized_address", d["address"]),
        zone_display=d["zone_display"],
        official_barrio=d["official_barrio"],
        lat=d.get("lat"),
        lon=d.get("lon"),
        rent_ars=d.get("rent_ars"),
        currency=d.get("currency", "ARS"),
        expenses_ars=d.get("expenses_ars"),
        total_ars=d.get("total_ars"),
        ambientes=d.get("ambientes"),
        dormitorios=d.get("dormitorios"),
        surface_total_m2=d.get("surface_total_m2"),
        surface_covered_m2=d.get("surface_covered_m2"),
        cover_image=d.get("cover_image"),
        overall_status=d["overall_status"],
        checks=[RequirementCheck(**c) for c in d.get("checks", [])],
        confirmed_items=d.get("confirmed_items", []),
        pending_questions=d.get("pending_questions", []),
        rejection_reasons=d.get("rejection_reasons", []),
        walk_colon=WalkRoute(**d["walk_colon"]) if d.get("walk_colon") else None,
        walk_palacio=WalkRoute(**d["walk_palacio"]) if d.get("walk_palacio") else None,
        walk_secondary=[WalkRoute(**r) for r in d.get("walk_secondary", [])],
        min_primary_walk_min=d.get("min_primary_walk_min"),
        within_10min=bool(d.get("within_10min", False)),
        is_new=False,
        first_seen_at=d.get("first_seen_at", ""),
        price_change=d.get("price_change"),
        stale_source_warning=True,
        description_excerpt=d.get("description_excerpt", ""),
    )


def preserve_failed_source_listings(
    current: list[ProcessedListing],
    source_statuses: list[SourceStatus],
    previous_listings_path: Path,
) -> list[ProcessedListing]:
    """Keep previously valid listings when a source fails/blocks on a cloud run."""
    failed_ids = {
        s.source_id for s in source_statuses if s.integrated and s.status in ("error", "blocked")
    }
    if not failed_ids or not previous_listings_path.exists():
        return current

    try:
        prev_payload = json.loads(previous_listings_path.read_text(encoding="utf-8"))
        prev_items = prev_payload.get("listings") or []
    except Exception:
        return current

    existing_urls = {x.url for x in current}
    for x in current:
        for lnk in x.also_on:
            existing_urls.add(lnk.url)

    carried: list[ProcessedListing] = []
    for raw_dict in prev_items:
        if raw_dict.get("primary_source_id") in failed_ids and raw_dict.get("url") not in existing_urls:
            carried.append(_dict_to_processed_listing(raw_dict))
            existing_urls.add(raw_dict["url"])

    if not carried:
        return current

    merged = deduplicate_listings(current + carried)
    _sort_listings(merged)
    return merged


def process_raw_listings(
    raw_listings: list[RawListing],
    geo: GeoService,
    max_total_ars: int = MAX_TOTAL_ARS,
) -> list[ProcessedListing]:
    """Validate CABA zone, compute walking routes, classify requirements, and deduplicate."""
    processed: list[ProcessedListing] = []
    for raw in raw_listings:
        loc = geo.resolve_and_route(raw)
        if loc is None:
            continue

        overall, checks, confirmed, pending, rejected = classify_listing(
            raw, max_total_ars=max_total_ars
        )
        effective_rent = (
            raw.rent_ars if (raw.rent_ars is not None and raw.rent_ars > 50_000) else None
        )
        total_ars = (
            (effective_rent + raw.expenses_ars)
            if (raw.currency == "ARS" and effective_rent is not None and raw.expenses_ars is not None)
            else None
        )
        if total_ars is None and raw.currency == "ARS" and effective_rent is not None:
            pres_check = next((c for c in checks if c.key == "presupuesto"), None)
            if pres_check and pres_check.status == "cumple" and "sin expensas" in pres_check.detail.lower():
                total_ars = effective_rent

        min_walk = loc["min_primary_walk_min"]
        within_10 = min_walk is not None and min_walk <= WITHIN_10_MIN_THRESHOLD

        excerpt = (raw.description or "").strip()
        if len(excerpt) > 260:
            excerpt = excerpt[:257].rstrip() + "..."

        item = ProcessedListing(
            canonical_id="",
            primary_source_id=raw.source_id,
            primary_source_name=raw.source_name,
            url=raw.url,
            also_on=[],
            title=raw.title,
            address=raw.address or loc["normalized_address"],
            normalized_address=loc["normalized_address"],
            zone_display=loc["zone_display"],
            official_barrio=loc["official_barrio"],
            lat=loc["lat"],
            lon=loc["lon"],
            rent_ars=effective_rent,
            currency=raw.currency,
            expenses_ars=raw.expenses_ars,
            total_ars=total_ars,
            ambientes=raw.ambientes,
            dormitorios=raw.dormitorios,
            surface_total_m2=raw.surface_total_m2,
            surface_covered_m2=raw.surface_covered_m2,
            cover_image=raw.cover_image,
            overall_status=overall,
            checks=checks,
            confirmed_items=confirmed,
            pending_questions=pending,
            rejection_reasons=rejected,
            walk_colon=loc["walk_colon"],
            walk_palacio=loc["walk_palacio"],
            walk_secondary=loc["walk_secondary"],
            min_primary_walk_min=min_walk,
            within_10min=within_10,
            description_excerpt=excerpt,
        )
        item.canonical_id = make_canonical_id(item)
        processed.append(item)

    deduped = deduplicate_listings(processed)
    _sort_listings(deduped)
    return deduped


def run_pipeline(
    *,
    send_email: bool = False,
    preview_email: bool = False,
    max_details_per_source: int = 35,
    max_total_ars: int = MAX_TOTAL_ARS,
    output_dir: Path = WEB_PUBLIC_DATA_DIR,
) -> dict:
    run_at = now_iso()
    geo = GeoService()

    all_raw: list[RawListing] = []
    source_statuses: list[SourceStatus] = []

    for fetcher in ACTIVE_FETCHERS:
        raw_items, status = fetcher(max_detail_fetches=max_details_per_source)
        all_raw.extend(raw_items)
        source_statuses.append(status)

    gmail_items, gmail_status = load_gmail_alerts()
    if gmail_items:
        all_raw.extend(gmail_items)
    if gmail_status:
        source_statuses.append(gmail_status)

    source_statuses.extend(get_non_integrated_sources())

    processed = process_raw_listings(all_raw, geo, max_total_ars=max_total_ars)
    geo.save_cache()

    history = load_history()
    history, new_listings, price_changes, is_initial = apply_history(processed, history, run_at)

    # Preserve last-known valid listings from any source that failed/blocked in this run
    listings_file = output_dir / "listings.json"
    processed = preserve_failed_source_listings(processed, source_statuses, listings_file)
    save_history(history)

    confirmed = [x for x in processed if x.overall_status == "cumple"]
    possible = [x for x in processed if x.overall_status == "posible_candidato"]
    rejected = [x for x in processed if x.overall_status == "no_cumple"]

    new_relevant = [x for x in new_listings if x.overall_status in ("cumple", "posible_candidato")]
    changes_relevant = [x for x in price_changes if x.overall_status in ("cumple", "posible_candidato")]
    failed_active = [s for s in source_statuses if s.integrated and s.status in ("error", "blocked")]

    output_dir.mkdir(parents=True, exist_ok=True)
    listings_payload = {
        "generated_at": run_at,
        "is_initial_selection": is_initial,
        "default_max_budget_ars": max_total_ars,
        "fetch_ceiling_ars": FETCH_CEILING_ARS,
        "counts": {
            "total": len(processed),
            "cumple": len(confirmed),
            "posible_candidato": len(possible),
            "no_cumple": len(rejected),
            "nuevos_relevantes": len(new_relevant),
            "cambios_precio_relevantes": len(changes_relevant),
            "cerca_10min": sum(1 for x in processed if x.within_10min and x.overall_status != "no_cumple"),
        },
        "listings": [x.to_dict() for x in processed],
    }
    status_payload = {
        "generated_at": run_at,
        "last_successful_check": run_at if not failed_active else history.get("last_successful_check"),
        "has_source_failures": bool(failed_active),
        "is_initial_selection": is_initial,
        "sources": [s.to_dict() for s in source_statuses],
    }
    if not failed_active:
        history["last_successful_check"] = run_at
        save_history(history)

    listings_file.write_text(
        json.dumps(listings_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "status.json").write_text(
        json.dumps(status_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    subject, plain, html_body = build_email_content(
        run_at=run_at,
        is_initial=is_initial,
        new_listings=new_listings,
        price_changes=price_changes,
        all_confirmed=confirmed,
        all_possible=possible,
        source_statuses=source_statuses,
        app_url=os.environ.get("APP_PUBLIC_URL", ""),
    )

    if preview_email:
        save_email_preview(DATA_DIR / "last_email_preview.html", subject, html_body)

    if send_email:
        send_gmail_smtp(subject, plain, html_body)

    return {
        "run_at": run_at,
        "counts": listings_payload["counts"],
        "sources": [(s.source_name, s.status, s.listings_found, s.candidates_kept) for s in source_statuses if s.integrated],
        "email_subject": subject,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Buscador personal de alquileres en CABA")
    parser.add_argument("--send-email", action="store_true", help="Enviar resumen diario por Gmail SMTP")
    parser.add_argument("--preview-email", action="store_true", help="Guardar vista previa del mail en data/last_email_preview.html")
    parser.add_argument("--max-details", type=int, default=35, help="Máximo de fichas detalle por portal")
    parser.add_argument("--max-budget", type=int, default=MAX_TOTAL_ARS, help="Tope mensual ARS (alquiler + expensas)")
    args = parser.parse_args(argv)

    summary = run_pipeline(
        send_email=args.send_email,
        preview_email=args.preview_email,
        max_details_per_source=args.max_details,
        max_total_ars=args.max_budget,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
