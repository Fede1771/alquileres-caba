"""MercadoLibre Inmuebles scraper (SSR search + detail pages, no API token needed)."""

from __future__ import annotations

import re
from typing import Optional

from lxml import html as lhtml

from scraper.config import FETCH_CEILING_ARS, MAX_RENT_PREFILTER_ARS
from scraper.models import RawListing, SourceStatus
from scraper.sources.common import fetch_html, make_session, now_iso, parse_ars_number, parse_int_from_text

SOURCE_ID = "mercadolibre"
SOURCE_NAME = "Mercado Libre Inmuebles"
MANUAL_URL = f"https://inmuebles.mercadolibre.com.ar/departamentos/alquiler/capital-federal/recoleta/3-ambientes/_PriceRange_0ARS-{FETCH_CEILING_ARS}ARS"

ZONE_SLUGS = [
    ("recoleta", "Recoleta"),
    ("san-nicolas", "San Nicolás"),
    ("congreso", "Congreso"),
    ("microcentro", "Microcentro"),
    ("tribunales", "San Nicolás"),
]


def _parse_detail(detail_html: str, url: str, zone_hint: str) -> Optional[RawListing]:
    doc = lhtml.fromstring(detail_html)
    title = re.sub(r"\s+", " ", doc.xpath("string(//h1)")).strip()
    if not title:
        return None

    # Price & currency
    price_txt = re.sub(r"\s+", " ", doc.xpath("string(//*[contains(@class,'ui-pdp-price__second-line')])")).strip()
    currency = "USD" if ("US$" in price_txt or "U$S" in price_txt or "USD" in price_txt.upper()) else "ARS"
    rent_ars = parse_ars_number(price_txt) if currency == "ARS" else None

    # Expenses
    exp_txt = re.sub(r"\s+", " ", doc.xpath("string(//*[contains(@class,'ui-pdp-maintenance-fee')])")).strip()
    expenses_ars = parse_ars_number(exp_txt) if exp_txt else None

    # Location
    loc_block = doc.xpath("//*[contains(@class,'ui-vip-location')]")
    address = ""
    city_label = "Capital Federal"
    if loc_block:
        # Usually contains a <p class="ui-pdp-color--BLACK ui-pdp-size--SMALL ui-pdp-family--REGULAR ui-pdp-media__title">
        p_texts = [
            re.sub(r"\s+", " ", el.text_content()).strip()
            for el in loc_block[0].xpath(".//p")
            if el.text_content().strip()
        ]
        for pt in p_texts:
            if "," in pt and "distancia" not in pt.lower() and "cercano" not in pt.lower():
                parts = [x.strip() for x in pt.split(",")]
                address = parts[0]
                if len(parts) >= 2:
                    city_label = ", ".join(parts[1:])
                break

    # Specs table
    features: list[str] = []
    ambientes: Optional[int] = None
    dormitorios: Optional[int] = None
    surf_tot: Optional[int] = None
    surf_cov: Optional[int] = None

    for row in doc.xpath("//table[contains(@class,'andes-table')]//tr"):
        th = re.sub(r"\s+", " ", row.xpath("string(.//th)")).strip()
        td = re.sub(r"\s+", " ", row.xpath("string(.//td)")).strip()
        if not th:
            continue
        features.append(f"{th}: {td}")
        th_l = th.lower()
        if "ambientes" in th_l and ambientes is None:
            ambientes = parse_int_from_text(td)
        elif "dormitorios" in th_l and dormitorios is None:
            dormitorios = parse_int_from_text(td)
        elif "superficie total" in th_l and surf_tot is None:
            surf_tot = parse_int_from_text(td)
        elif "superficie cubierta" in th_l and surf_cov is None:
            surf_cov = parse_int_from_text(td)
        elif "expensas" in th_l and expenses_ars is None:
            expenses_ars = parse_ars_number(td)

    desc = re.sub(r"\s+", " ", doc.xpath("string(//*[contains(@class,'ui-pdp-description__content')])")).strip()

    # Coordinates inside Nordic SSR payload (CABA range -34.xx, -58.xx)
    lat = lon = None
    m_coord = re.search(r'"latitude"\s*:\s*"?(-34\.\d+)"?\s*,\s*"longitude"\s*:\s*"?(-58\.\d+)"?', detail_html)
    if m_coord:
        lat = float(m_coord.group(1))
        lon = float(m_coord.group(2))

    # Cover image (real mlstatic image only)
    imgs = re.findall(r"https://http2\.mlstatic\.com/D_NQ_NP_[^\"'\\\s]+", detail_html)
    cover = imgs[0] if imgs else None

    mla_match = re.search(r"(MLA-\d+)", url)
    ext_id = mla_match.group(1) if mla_match else url

    return RawListing(
        source_id=SOURCE_ID,
        source_name=SOURCE_NAME,
        external_id=ext_id,
        url=url,
        title=title,
        address=address or title,
        zone_label=zone_hint,
        city_label=city_label,
        rent_ars=rent_ars,
        currency=currency,
        expenses_ars=expenses_ars,
        expenses_text=exp_txt,
        ambientes=ambientes,
        dormitorios=dormitorios,
        surface_total_m2=surf_tot,
        surface_covered_m2=surf_cov,
        description=desc,
        features=features,
        cover_image=cover,
        lat=lat,
        lon=lon,
    )


def fetch_mercadolibre(max_detail_fetches: int = 35) -> tuple[list[RawListing], SourceStatus]:
    session = make_session()
    candidate_urls: list[tuple[str, str]] = []
    seen_mla: set[str] = set()
    pages_ok = 0
    last_err = ""

    try:
        for slug, zone_hint in ZONE_SLUGS:
            url = f"https://inmuebles.mercadolibre.com.ar/departamentos/alquiler/capital-federal/{slug}/3-ambientes/_PriceRange_0ARS-{FETCH_CEILING_ARS}ARS"
            try:
                st, body = fetch_html(session, url, delay=0.35)
                if st != 200:
                    last_err = f"HTTP {st} en {slug}"
                    continue
                pages_ok += 1
                links = re.findall(
                    r'https://departamento\.mercadolibre\.com\.ar/MLA-\d+[^"#\'<>\s]*',
                    body,
                )
                for lnk in links:
                    clean = lnk.split("#")[0].split("?")[0]
                    m = re.search(r"(MLA-\d+)", clean)
                    key = m.group(1) if m else clean
                    if key not in seen_mla:
                        seen_mla.add(key)
                        candidate_urls.append((clean, zone_hint))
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
                message=f"No se pudo acceder a Mercado Libre Inmuebles ({last_err}).",
                manual_search_url=MANUAL_URL,
                checked_at=now_iso(),
            )

        if len(candidate_urls) == 0:
            return [], SourceStatus(
                source_id=SOURCE_ID,
                source_name=SOURCE_NAME,
                integrated=True,
                status="blocked",
                listings_found=0,
                candidates_kept=0,
                message=(
                    "Bloqueada desde IP de nube (0 resultados en 5 zonas de CABA). "
                    "Funciona desde red residencial o vía alertas oficiales en Gmail."
                ),
                manual_search_url=MANUAL_URL,
                checked_at=now_iso(),
            )

        listings: list[RawListing] = []
        fetched = 0
        for durl, zone_hint in candidate_urls[:max_detail_fetches]:
            try:
                st, dhtml = fetch_html(session, durl, delay=0.35)
                if st != 200:
                    continue
                fetched += 1
                raw = _parse_detail(dhtml, durl, zone_hint)
                if raw is None:
                    continue
                if raw.currency != "ARS":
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
            listings_found=len(candidate_urls),
            candidates_kept=len(listings),
            message=(
                f"{len(candidate_urls)} avisos únicos en búsqueda ARS ≤ $950k; "
                f"{fetched} fichas analizadas y {len(listings)} prefiltrados."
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
            listings_found=len(candidate_urls),
            candidates_kept=0,
            message=f"Error en Mercado Libre Inmuebles: {exc}",
            manual_search_url=MANUAL_URL,
            checked_at=now_iso(),
        )
