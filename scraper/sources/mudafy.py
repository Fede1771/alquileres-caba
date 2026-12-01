"""Mudafy scraper (JSON-LD ItemList + RealEstateListing detail pages)."""

from __future__ import annotations

import json
import re
from typing import Optional

from lxml import html as lhtml

from scraper.config import MAX_RENT_PREFILTER_ARS
from scraper.models import RawListing, SourceStatus
from scraper.sources.common import fetch_html, make_session, now_iso, parse_ars_number

SOURCE_ID = "mudafy"
SOURCE_NAME = "Mudafy"
MANUAL_URL = "https://mudafy.com.ar/alquiler/departamentos/caba/recoleta"

ZONE_SLUGS = [
    ("recoleta", "Recoleta"),
    ("san-nicolas", "San Nicolás"),
    ("congreso", "Congreso"),
    ("microcentro", "Microcentro"),
]


def _parse_detail(detail_html: str, url: str, zone_hint: str) -> Optional[RawListing]:
    doc = lhtml.fromstring(detail_html)
    title = re.sub(r"\s+", " ", doc.xpath("string(//h1)")).strip()
    if not title:
        return None

    desc = ""
    currency = "ARS"
    rent_ars: Optional[int] = None
    cover: Optional[str] = None
    address = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    amb: Optional[int] = None
    dorm: Optional[int] = None
    surf_tot: Optional[int] = None

    for ld_raw in doc.xpath('//script[@type="application/ld+json"]/text()'):
        try:
            d = json.loads(ld_raw)
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        t = d.get("@type")
        if t in ("Product", "RealEstateListing", "Apartment"):
            if d.get("description") and len(str(d["description"])) > len(desc):
                desc = str(d["description"])
            imgs = d.get("image")
            if isinstance(imgs, list) and imgs and not cover:
                cover = imgs[0]
            elif isinstance(imgs, str) and imgs.startswith("http") and not cover:
                cover = imgs
            offers = d.get("offers")
            if isinstance(offers, dict):
                cur = str(offers.get("priceCurrency") or "").upper()
                if cur in ("USD", "U$S"):
                    currency = "USD"
                elif cur == "ARS" and offers.get("price"):
                    rent_ars = parse_ars_number(str(offers["price"]))
            geo = d.get("geo")
            if isinstance(geo, dict):
                try:
                    lat = float(geo["latitude"])
                    lon = float(geo["longitude"])
                except (KeyError, TypeError, ValueError):
                    pass
            addr_obj = d.get("address")
            if isinstance(addr_obj, dict) and addr_obj.get("streetAddress"):
                address = str(addr_obj["streetAddress"])

    body_text = re.sub(r"\s+", " ", doc.xpath("string(//main | //body)"))
    if rent_ars is None and currency == "ARS":
        if re.search(r"\b(?:USD|U\$S|US\$)\s*[\d\.]+", body_text[:3000], re.I):
            currency = "USD"
        else:
            m_ars = re.search(r"\$\s*([\d\.]{5,10})", body_text[:3000])
            if m_ars:
                rent_ars = parse_ars_number(m_ars.group(1))

    expenses_ars = None
    m_exp = re.search(r"Expensas[^$\d]{0,20}\$\s*([\d\.]{4,9})", body_text, re.I)
    if m_exp:
        expenses_ars = parse_ars_number(m_exp.group(1))

    m_amb = re.search(r"\b(\d+)\s*amb", f"{title} {desc} {body_text[:1500]}", re.I)
    if m_amb:
        amb = int(m_amb.group(1))
    m_dorm = re.search(r"\b(\d+)\s*dorm", f"{title} {desc} {body_text[:1500]}", re.I)
    if m_dorm:
        dorm = int(m_dorm.group(1))
    m_sup = re.search(r"\b(\d{2,4})\s*m[²2]\s*tot", body_text[:2500], re.I)
    if m_sup:
        surf_tot = int(m_sup.group(1))

    if not address:
        # Often title ends with street e.g. "Departamento 3 ambientes ... Av. Belgrano 1300"
        m_st = re.search(r"([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚáéíóúÑñ\.\s]{3,35}\s+\d{2,5})", title)
        address = m_st.group(1).strip() if m_st else title

    return RawListing(
        source_id=SOURCE_ID,
        source_name=SOURCE_NAME,
        external_id=url,
        url=url,
        title=title,
        address=address,
        zone_label=zone_hint,
        city_label="CABA",
        rent_ars=rent_ars,
        currency=currency,
        expenses_ars=expenses_ars,
        ambientes=amb,
        dormitorios=dorm,
        surface_total_m2=surf_tot,
        description=desc,
        cover_image=cover,
        lat=lat,
        lon=lon,
    )


def fetch_mudafy(max_detail_fetches: int = 20) -> tuple[list[RawListing], SourceStatus]:
    session = make_session()
    candidate_items: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    pages_ok = 0
    last_err = ""

    try:
        for slug, zone_hint in ZONE_SLUGS:
            url = f"https://mudafy.com.ar/alquiler/departamentos/caba/{slug}"
            try:
                st, body = fetch_html(session, url, delay=0.35)
                if st != 200:
                    last_err = f"HTTP {st} en {slug}"
                    continue
                pages_ok += 1
                doc = lhtml.fromstring(body)
                for ld_raw in doc.xpath('//script[@type="application/ld+json"]/text()'):
                    try:
                        d = json.loads(ld_raw)
                    except Exception:
                        continue
                    if isinstance(d, dict) and d.get("@type") == "ItemList":
                        for el in d.get("itemListElement") or []:
                            item_url = el.get("url") or ""
                            item_name = (el.get("name") or "").lower()
                            # Pre-filter 3 ambientes when title explicitly specifies another room count
                            if any(bad in item_name for bad in ("1 ambiente", "2 ambientes", "4 ambientes", "5 ambientes", "monoambiente")):
                                continue
                            if item_url and item_url not in seen_urls:
                                seen_urls.add(item_url)
                                candidate_items.append((item_url, zone_hint))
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
                message=f"No se pudo leer Mudafy ({last_err}).",
                manual_search_url=MANUAL_URL,
                checked_at=now_iso(),
            )

        listings: list[RawListing] = []
        for durl, zone_hint in candidate_items[:max_detail_fetches]:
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
            listings_found=len(candidate_items),
            candidates_kept=len(listings),
            message=(
                f"{len(candidate_items)} avisos preseleccionados en Mudafy; "
                f"{len(listings)} en ARS ≤ ${MAX_RENT_PREFILTER_ARS:,.0f}.".replace(",", ".")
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
            listings_found=len(candidate_items),
            candidates_kept=0,
            message=f"Error en Mudafy: {exc}",
            manual_search_url=MANUAL_URL,
            checked_at=now_iso(),
        )
