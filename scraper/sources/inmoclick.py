"""Inmoclick scraper (SSR HTML + JSON-LD RealEstateListing)."""

from __future__ import annotations

import json
import re
from typing import Optional

from lxml import html as lhtml

from scraper.config import MAX_RENT_PREFILTER_ARS
from scraper.models import RawListing, SourceStatus
from scraper.sources.common import fetch_html, make_session, now_iso, parse_ars_number, parse_int_from_text

SOURCE_ID = "inmoclick"
SOURCE_NAME = "Inmoclick"
MANUAL_URL = "https://www.inmoclick.com.ar/inmuebles/departamentos-en-alquiler-en-capital-federal-con-3-ambientes"

ZONE_SLUGS = [
    ("recoleta", "Recoleta"),
    ("san-nicolas", "San Nicolás"),
    ("congreso", "Congreso"),
]


def _parse_detail(detail_html: str, url: str, zone_hint: str) -> Optional[RawListing]:
    doc = lhtml.fromstring(detail_html)
    title = re.sub(r"\s+", " ", doc.xpath("string(//h1)")).strip()
    if not title:
        return None

    body_text = re.sub(r"\s+", " ", doc.xpath("string(//main | //body)"))

    # Check currency & price in JSON-LD or body
    currency = "ARS"
    rent_ars: Optional[int] = None
    expenses_ars: Optional[int] = None
    cover: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    desc = ""

    for ld_raw in doc.xpath('//script[@type="application/ld+json"]/text()'):
        try:
            data = json.loads(ld_raw)
        except Exception:
            continue
        graph = data.get("@graph") if isinstance(data, dict) else None
        nodes = graph if isinstance(graph, list) else ([data] if isinstance(data, dict) else [])
        for node in nodes:
            if not isinstance(node, dict):
                continue
            ntype = str(node.get("@type") or "")
            if "RealEstateListing" in ntype or "Product" in ntype or "Apartment" in ntype:
                if node.get("description"):
                    desc = str(node["description"])
                imgs = node.get("image")
                if isinstance(imgs, list) and imgs:
                    cover = imgs[0]
                elif isinstance(imgs, str) and imgs.startswith("http"):
                    cover = imgs
                offers = node.get("offers")
                if isinstance(offers, dict):
                    cur = str(offers.get("priceCurrency") or "").upper()
                    if cur in ("USD", "U$S"):
                        currency = "USD"
                    elif cur == "ARS" and offers.get("price"):
                        rent_ars = parse_ars_number(str(offers["price"]))

    # Extract visible price if JSON-LD lacked it
    if rent_ars is None and currency == "ARS":
        m_usd = re.search(r"(?:U\$S|US\$|USD)\s*[\d\.]+", body_text[:4000], re.I)
        m_ars = re.search(r"(?<!U)(?<!S)\$\s*([\d\.]{5,10})", body_text[:4000])
        if m_usd and not m_ars:
            currency = "USD"
        elif m_ars:
            rent_ars = parse_ars_number(m_ars.group(1))

    # Extract expenses
    m_exp = re.search(r"Expensas[^$\d]{0,20}\$\s*([\d\.]{4,9})", body_text, re.I)
    if m_exp:
        expenses_ars = parse_ars_number(m_exp.group(1))

    # Extract coordinates
    m_latlon = re.search(r'"latitude"\s*:\s*(-34\.\d+)\s*,\s*"longitude"\s*:\s*(-58\.\d+)', detail_html)
    if m_latlon:
        lat = float(m_latlon.group(1))
        lon = float(m_latlon.group(2))

    # Extract full description block if present
    desc_nodes = doc.xpath("//*[contains(@class,'description') or contains(@id,'descripcion')]")
    for dn in desc_nodes:
        txt = re.sub(r"\s+", " ", dn.text_content()).strip()
        if len(txt) > len(desc):
            desc = txt

    # Parse specs from body
    amb = 3 if re.search(r"\b3\s*ambientes\b", body_text, re.I) else None
    dorm = None
    m_dorm = re.search(r"\b(\d+)\s*dormitorios?\b", body_text, re.I)
    if m_dorm:
        dorm = int(m_dorm.group(1))
    surf_tot = None
    m_sup = re.search(r"\b(\d{2,4})\s*m[²2]\s*(?:totales?)?\b", body_text, re.I)
    if m_sup:
        surf_tot = parse_int_from_text(m_sup.group(1))

    # Address from title ("Departamento en Laprida al 2100")
    addr = re.sub(r"^Departamento\s+en\s+", "", title, flags=re.I).strip()

    return RawListing(
        source_id=SOURCE_ID,
        source_name=SOURCE_NAME,
        external_id=url,
        url=url,
        title=title,
        address=addr,
        zone_label=zone_hint,
        city_label="Capital Federal",
        rent_ars=rent_ars,
        currency=currency,
        expenses_ars=expenses_ars,
        ambientes=amb,
        dormitorios=dorm,
        surface_total_m2=surf_tot,
        description=desc,
        features=[],
        cover_image=cover,
        lat=lat,
        lon=lon,
    )


def fetch_inmoclick(max_detail_fetches: int = 25) -> tuple[list[RawListing], SourceStatus]:
    session = make_session()
    seen_paths: list[tuple[str, str]] = []
    seen_set: set[str] = set()
    pages_ok = 0
    last_err = ""

    try:
        for slug, zone_hint in ZONE_SLUGS:
            url = f"https://www.inmoclick.com.ar/inmuebles/departamentos-en-alquiler-en-{slug}-de-capital-federal-con-3-ambientes"
            try:
                st, body = fetch_html(session, url, delay=0.35)
                if st != 200:
                    last_err = f"HTTP {st} en {slug}"
                    continue
                pages_ok += 1
                for path in re.findall(r'href="(/\d+-[^"]+)"', body):
                    if path not in seen_set:
                        seen_set.add(path)
                        seen_paths.append((f"https://www.inmoclick.com.ar{path}", zone_hint))
            except Exception as exc:
                last_err = str(exc)

        if pages_ok == 0:
            return [], SourceStatus(
                source_id=SOURCE_ID,
                source_name=SOURCE_NAME,
                integrated=True,
                status="error",
                listings_found=0,
                candidates_kept=0,
                message=f"No se pudo leer Inmoclick ({last_err}).",
                manual_search_url=MANUAL_URL,
                checked_at=now_iso(),
            )

        listings: list[RawListing] = []
        for durl, zone_hint in seen_paths[:max_detail_fetches]:
            try:
                st, dhtml = fetch_html(session, durl, delay=0.35)
                if st != 200:
                    continue
                raw = _parse_detail(dhtml, durl, zone_hint)
                if raw is None or raw.currency != "ARS":
                    continue
                if raw.rent_ars is not None and raw.rent_ars > MAX_RENT_PREFILTER_ARS:
                    continue
                listings.append(raw)
            except Exception:
                continue

        return listings, SourceStatus(
            source_id=SOURCE_ID,
            source_name=SOURCE_NAME,
            integrated=True,
            status="ok" if not last_err else "partial",
            listings_found=len(seen_paths),
            candidates_kept=len(listings),
            message=(
                f"{len(seen_paths)} avisos encontrados en Recoleta, San Nicolás y Congreso; "
                f"{len(listings)} prefiltrados en ARS ≤ ${MAX_RENT_PREFILTER_ARS:,.0f}.".replace(",", ".")
            ),
            manual_search_url=MANUAL_URL,
            checked_at=now_iso(),
        )
    except Exception as exc:
        return [], SourceStatus(
            source_id=SOURCE_ID,
            source_name=SOURCE_NAME,
            integrated=True,
            status="error",
            listings_found=len(seen_paths),
            candidates_kept=0,
            message=f"Error en Inmoclick: {exc}",
            manual_search_url=MANUAL_URL,
            checked_at=now_iso(),
        )
