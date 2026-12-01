"""Typed data structures for the rental search pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional

CheckStatus = Literal["cumple", "pendiente", "no_cumple"]
OverallStatus = Literal["cumple", "posible_candidato", "no_cumple"]
RouteType = Literal["ruta_peatonal_real", "estimado_grilla"]


@dataclass
class RawListing:
    source_id: str
    source_name: str
    external_id: str
    url: str
    title: str
    address: str = ""
    zone_label: str = ""
    city_label: str = ""
    rent_ars: Optional[int] = None
    currency: str = "ARS"
    expenses_ars: Optional[int] = None
    expenses_text: str = ""
    ambientes: Optional[int] = None
    dormitorios: Optional[int] = None
    surface_total_m2: Optional[int] = None
    surface_covered_m2: Optional[int] = None
    description: str = ""
    features: list[str] = field(default_factory=list)
    cover_image: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    published_hint: str = ""


@dataclass
class RequirementCheck:
    key: str
    label: str
    status: CheckStatus
    detail: str


@dataclass
class WalkRoute:
    key: str
    label: str
    address: str
    minutes: int
    meters: int
    route_type: RouteType


@dataclass
class SourceLink:
    source_id: str
    source_name: str
    url: str
    rent_ars: Optional[int] = None
    expenses_ars: Optional[int] = None


@dataclass
class ProcessedListing:
    canonical_id: str
    primary_source_id: str
    primary_source_name: str
    url: str
    also_on: list[SourceLink]
    title: str
    address: str
    normalized_address: str
    zone_display: str
    official_barrio: str
    lat: Optional[float]
    lon: Optional[float]
    rent_ars: Optional[int]
    currency: str
    expenses_ars: Optional[int]
    total_ars: Optional[int]
    ambientes: Optional[int]
    dormitorios: Optional[int]
    surface_total_m2: Optional[int]
    surface_covered_m2: Optional[int]
    cover_image: Optional[str]
    overall_status: OverallStatus
    checks: list[RequirementCheck]
    confirmed_items: list[str]
    pending_questions: list[str]
    rejection_reasons: list[str]
    walk_colon: Optional[WalkRoute]
    walk_palacio: Optional[WalkRoute]
    walk_secondary: list[WalkRoute]
    min_primary_walk_min: Optional[int]
    within_10min: bool
    is_new: bool = False
    first_seen_at: str = ""
    price_change: Optional[dict] = None
    stale_source_warning: bool = False
    description_excerpt: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SourceStatus:
    source_id: str
    source_name: str
    integrated: bool
    status: Literal["ok", "partial", "blocked", "error", "not_integrated"]
    listings_found: int
    candidates_kept: int
    message: str
    manual_search_url: str
    checked_at: str

    def to_dict(self) -> dict:
        return asdict(self)
