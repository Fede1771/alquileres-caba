"""Cross-portal duplicate detection and merging for CABA apartments."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from typing import Optional

from scraper.models import ProcessedListing, SourceLink

STREET_SYNONYMS = {
    r"\bav\.?\b": "avenida",
    r"\bavda\.?\b": "avenida",
    r"\bpte\.?\b": "presidente",
    r"\bgral\.?\b": "general",
    r"\bdr\.?\b": "doctor",
    r"\bsta\.?\b": "santa",
    r"\bcap\.?\b": "capitan",
    r"\bcnl\.?\b": "coronel",
}


def _norm(text: str) -> str:
    s = "".join(
        c for c in unicodedata.normalize("NFD", text or "")
        if unicodedata.category(c) != "Mn"
    ).lower()
    for pat, rep in STREET_SYNONYMS.items():
        s = re.sub(pat, rep, s)
    s = re.sub(r"[,.;\-–—|/]+", " ", s)
    s = re.sub(r"\b(caba|capital federal|argentina|ciudad autonoma de buenos aires)\b", "", s)
    s = re.sub(r"\b(piso|dto|depto|uf|unidad)\s*[a-z0-9]*\b", "", s)
    s = re.sub(r"\bal\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_street_and_number(address: str) -> tuple[str, Optional[int]]:
    clean = _norm(address)
    m = re.search(r"^(.*?)\s+(\d{2,5})\b", clean)
    if m:
        street = m.group(1).strip()
        num = int(m.group(2))
        return street, num
    return clean, None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _price_close(a: Optional[int], b: Optional[int], tol: float = 0.08) -> bool:
    if a is None or b is None or a == 0 or b == 0:
        return True
    return abs(a - b) / max(a, b) <= tol


def are_same_apartment(a: ProcessedListing, b: ProcessedListing) -> bool:
    if a.url == b.url:
        return True
    if a.ambientes and b.ambientes and a.ambientes != b.ambientes:
        return False

    st_a, num_a = extract_street_and_number(a.normalized_address or a.address)
    st_b, num_b = extract_street_and_number(b.normalized_address or b.address)

    # Rule 1: Same street + same block/height (±30) + similar rent
    if st_a and st_b and st_a == st_b and num_a is not None and num_b is not None:
        if abs(num_a - num_b) <= 30 and _price_close(a.rent_ars, b.rent_ars, 0.08):
            return True

    # Rule 2: Very close coordinates (<= 70m) + similar surface + similar rent
    if a.lat and a.lon and b.lat and b.lon:
        dist = haversine_m(a.lat, a.lon, b.lat, b.lon)
        if dist <= 70 and _price_close(a.rent_ars, b.rent_ars, 0.05):
            surf_a = a.surface_total_m2 or a.surface_covered_m2
            surf_b = b.surface_total_m2 or b.surface_covered_m2
            if surf_a and surf_b:
                if abs(surf_a - surf_b) <= 5:
                    return True
            elif num_a is not None and num_b is not None and abs(num_a - num_b) <= 50:
                return True

    return False


def _completeness_score(item: ProcessedListing) -> tuple:
    status_rank = {"cumple": 3, "posible_candidato": 2, "no_cumple": 1}[item.overall_status]
    return (
        status_rank,
        1 if item.expenses_ars is not None else 0,
        1 if item.cover_image else 0,
        1 if item.surface_total_m2 else 0,
        len(item.description_excerpt),
    )


def make_canonical_id(item: ProcessedListing) -> str:
    street, num = extract_street_and_number(item.normalized_address or item.address)
    block = (num // 100) * 100 if num is not None else 0
    surf = item.surface_total_m2 or item.surface_covered_m2 or 0
    seed = f"{street}|{block}|{item.ambientes or 3}|{surf}" if street else item.url
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def deduplicate_listings(listings: list[ProcessedListing]) -> list[ProcessedListing]:
    """Merge cross-portal duplicates and assign stable canonical IDs."""
    clusters: list[list[ProcessedListing]] = []
    for item in listings:
        matched_cluster = None
        for cluster in clusters:
            if any(are_same_apartment(item, existing) for existing in cluster):
                matched_cluster = cluster
                break
        if matched_cluster is not None:
            matched_cluster.append(item)
        else:
            clusters.append([item])

    merged: list[ProcessedListing] = []
    seen_canonical: set[str] = set()
    for cluster in clusters:
        cluster.sort(key=_completeness_score, reverse=True)
        primary = cluster[0]
        seen_urls = {primary.url}
        also_on: list[SourceLink] = []
        for other in cluster[1:]:
            if other.url not in seen_urls:
                seen_urls.add(other.url)
                also_on.append(SourceLink(
                    source_id=other.primary_source_id,
                    source_name=other.primary_source_name,
                    url=other.url,
                    rent_ars=other.rent_ars,
                    expenses_ars=other.expenses_ars,
                ))
            # Enrich missing cover image if another portal had one
            if not primary.cover_image and other.cover_image:
                primary.cover_image = other.cover_image

        primary.also_on = also_on
        cid = make_canonical_id(primary)
        if cid in seen_canonical:
            # Disambiguate rare collision at identical building + surface
            cid = hashlib.sha1(f"{cid}|{primary.url}".encode("utf-8")).hexdigest()[:12]
        seen_canonical.add(cid)
        primary.canonical_id = cid
        merged.append(primary)

    return merged
