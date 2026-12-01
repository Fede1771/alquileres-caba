"""Zonaprop scraper using SSR window.__PRELOADED_STATE__ + detail enrichment."""

from __future__ import annotations

import html as html_lib
import json
import re
from typing import Optional

from lxml import html as lhtml

from scraper.config import FETCH_CEILING_ARS, MAX_RENT_PREFILTER_ARS
from scraper.models import RawListing, SourceStatus
from scraper.sources.common import fetch_html, make_session, now_iso, parse_int_from_text

SOURCE_ID = "zonaprop"
SOURCE_NAME = "Zonaprop"
_URL_CEILING = ((FETCH_CEILING_ARS + 99_999) // 100_000) * 100_000
MANUAL_URL = f"https://www.zonaprop.com.ar/departamentos-alquiler-recoleta-san-nicolas-congreso-3-ambientes-menos-{_URL_CEILING}-pesos.html"

SEARCH_SLUGS = [
    "recoleta",
    "san-nicolas",
    "congreso",
    "centro-microcentro",
    "tribunales",
]


def _extract_preloaded(page_html: str) -> Optional[dict]:
    idx = page_html.find("window.__PRELOADED_STATE__")
    if idx == -1:
        return None
    brace = page_html.find("{", idx)
    if brace == -1:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(page_html, brace)
        return data
    except Exception:
        return None


def _extract_price(posting: dict) -> tuple[Optional[int], str]:
    for op in posting.get("priceOperationTypes") or []:
        for p in op.get("prices") or []:
            cur = (p.get("currency") or "").upper()
            iso = (p.get("isoCode") or "").upper()
            amt = p.get("amount")
            if amt is not None:
                is_ars = cur in ("$", "ARS") or iso == "ARS" or str(p.get("currencyId")) == "1"
                return int(amt), ("ARS" if is_ars else "USD")
    return None, "ARS"


def _extract_detail_fields(detail_html: str) -> tuple[str, list[str], Optional[int]]:
    desc = ""
    features: list[str] = []
    expenses: Optional[int] = None

    m_desc = re.search(r"'description'\s*:\s*\"((?:\\.|[^\"\\])*)\"", detail_html)
    if m_desc:
        try:
            raw_desc = json.loads(f'"{m_desc.group(1)}"')
            desc = re.sub(r"<[^>]+>", " ", html_lib.unescape(raw_desc))
            desc = re.sub(r"\s+", " ", desc).strip()
        except Exception:
            pass

    if not desc:
        try:
            doc = lhtml.fromstring(detail_html)
            sec = doc.xpath('//*[@id="longDescription"] | //section[contains(@class,"article")]')
            if sec:
                desc = re.sub(r"\s+", " ", sec[0].text_content()).strip()
        except Exception:
            pass

    m_gf = re.search(r"'generalFeatures'\s*:\s*(\{.*?\})\s*,?\s*\n", detail_html)
    if m_gf:
        try:
            gf = json.loads(m_gf.group(1))
            for cat in gf.values():
                if isinstance(cat, dict):
                    for feat in cat.values():
                        if isinstance(feat, dict):
                            lbl = feat.get("label") or ""
                            val = feat.get("value") or ""
                            features.append(f"{lbl}: {val}".strip(": "))
        except Exception:
            pass

    m_exp = re.search(r"'expenses'\s*:\s*'(\d+)'", detail_html)
    if m_exp:
        expenses = int(m_exp.group(1))

    return desc, features, expenses


def fetch_zonaprop(max_detail_fetches: int = 35) -> tuple[list[RawListing], SourceStatus]:
    session = make_session()
    seen_ids: set[str] = set()
    raw_postings: list[dict] = []
    pages_ok = 0
    last_err = ""

    try:
        for slug in SEARCH_SLUGS:
            for page_num in (1, 2):
                suffix = "" if page_num == 1 else f"-pagina-{page_num}"
                url = f"https://www.zonaprop.com.ar/departamentos-alquiler-{slug}-3-ambientes-menos-{_URL_CEILING}-pesos{suffix}.html"
                try:
                    status, body = fetch_html(session, url, delay=0.35)
                    if status != 200:
                        last_err = f"HTTP {status} en {slug}"
                        break
                    data = _extract_preloaded(body)
                    if not data:
                        last_err = f"Sin datos SSR en {slug}"
                        break
                    pages_ok += 1
                    ls = data.get("listStore") or {}
                    postings = ls.get("listPostings") or []
                    for p in postings:
                        pid = str(p.get("postingId") or p.get("url") or "")
                        if pid and pid not in seen_ids:
                            seen_ids.add(pid)
                            raw_postings.append(p)
                    total = (ls.get("paging") or {}).get("total") or 0
                    if total <= 30:
                        break
                except Exception as exc:
                    last_err = str(exc)
                    break

        if pages_ok == 0:
            return [], SourceStatus(
                source_id=SOURCE_ID,
                source_name=SOURCE_NAME,
                integrated=True,
                status="error",
                listings_found=0,
                candidates_kept=0,
                message=f"No se pudo leer Zonaprop ({last_err or 'sin respuesta'}).",
                manual_search_url=MANUAL_URL,
                checked_at=now_iso(),
            )

        listings: list[RawListing] = []
        detail_count = 0
        for p in raw_postings:
            rent, cur = _extract_price(p)
            exp_obj = p.get("expenses") or {}
            exp_amt = int(exp_obj["amount"]) if exp_obj.get("amount") is not None else None
            # Keep only ARS listings within rent prefilter (and skip obvious >950k total before detail fetch)
            if cur != "ARS" or (rent is not None and rent > MAX_RENT_PREFILTER_ARS):
                continue
            if rent is not None and exp_amt is not None and (rent + exp_amt) > MAX_RENT_PREFILTER_ARS:
                continue

            loc = p.get("postingLocation") or {}
            addr = ((loc.get("address") or {}).get("name") or "").strip()
            zone_obj = loc.get("location") or {}
            zone_name = (zone_obj.get("name") or "").strip()
            parent_city = ((zone_obj.get("parent") or {}).get("name") or "CABA").strip()
            geo = (loc.get("postingGeolocation") or {}).get("geolocation") or {}
            lat = float(geo["latitude"]) if geo.get("latitude") is not None else None
            lon = float(geo["longitude"]) if geo.get("longitude") is not None else None

            mf = p.get("mainFeatures") or {}
            amb = parse_int_from_text((mf.get("CFT1") or {}).get("value"))
            dorm = parse_int_from_text((mf.get("CFT2") or {}).get("value"))
            surf_tot = parse_int_from_text((mf.get("CFT100") or {}).get("value"))
            surf_cov = parse_int_from_text((mf.get("CFT101") or {}).get("value"))

            pics = (p.get("visiblePictures") or {}).get("pictures") or []
            cover = None
            if pics:
                cover = pics[0].get("url730x532") or pics[0].get("url360x266")

            rel_url = p.get("url") or ""
            full_url = rel_url if rel_url.startswith("http") else f"https://www.zonaprop.com.ar{rel_url}"
            full_url = full_url.split("?")[0]

            desc = (p.get("descriptionNormalized") or p.get("description") or "").strip()
            features: list[str] = []
            for fv in mf.values():
                if isinstance(fv, dict) and fv.get("label"):
                    features.append(f"{fv.get('label')}: {fv.get('value') or ''} {fv.get('measure') or ''}".strip())

            if detail_count < max_detail_fetches:
                try:
                    dst, dhtml = fetch_html(session, full_url, delay=0.35)
                    if dst == 200:
                        ddesc, dfeats, dexp = _extract_detail_fields(dhtml)
                        if ddesc:
                            desc = ddesc
                        if dfeats:
                            features.extend(dfeats)
                        if exp_amt is None and dexp is not None:
                            exp_amt = dexp
                        detail_count += 1
                except Exception:
                    pass

            listings.append(RawListing(
                source_id=SOURCE_ID,
                source_name=SOURCE_NAME,
                external_id=str(p.get("postingId") or full_url),
                url=full_url,
                title=(p.get("title") or addr or "Departamento 3 ambientes").strip(),
                address=addr,
                zone_label=zone_name,
                city_label=parent_city,
                rent_ars=rent,
                currency=cur,
                expenses_ars=exp_amt,
                ambientes=amb,
                dormitorios=dorm,
                surface_total_m2=surf_tot,
                surface_covered_m2=surf_cov,
                description=desc,
                features=features,
                cover_image=cover,
                lat=lat,
                lon=lon,
            ))

        return listings, SourceStatus(
            source_id=SOURCE_ID,
            source_name=SOURCE_NAME,
            integrated=True,
            status="ok" if not last_err else "partial",
            listings_found=len(raw_postings),
            candidates_kept=len(listings),
            message=(
                f"{len(raw_postings)} avisos revisados en 5 búsquedas de zona; "
                f"{len(listings)} prefiltrados en ARS ≤ ${MAX_RENT_PREFILTER_ARS:,.0f} ({detail_count} fichas completas).".replace(",", ".")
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
            listings_found=len(raw_postings),
            candidates_kept=0,
            message=f"Error al consultar Zonaprop: {exc}",
            manual_search_url=MANUAL_URL,
            checked_at=now_iso(),
        )
