"""CABA geocoding, official barrio verification (USIG), and real pedestrian routing (OSRM Foot)."""

from __future__ import annotations

import json
import math
import re
import time
import unicodedata
from pathlib import Path
from typing import Optional

import requests

from scraper.config import (
    CABA_BBOX,
    DATA_DIR,
    HTTP_HEADERS,
    REFERENCE_POINTS,
    TARGET_OFFICIAL_BARRIOS,
)
from scraper.models import RawListing, WalkRoute

GEO_CACHE_PATH = DATA_DIR / "geo_cache.json"

USIG_NORMALIZE_URL = "https://servicios.usig.buenosaires.gob.ar/normalizar/"
USIG_DATOS_UTILES_URL = "https://ws.usig.buenosaires.gob.ar/datos_utiles"
FOSSGIS_FOOT_URL = "https://routing.openstreetmap.de/routed-foot/route/v1/foot"

NON_CABA_MARKERS = (
    "san nicolas de los arroyos",
    "san nicolás de los arroyos",
    "provincia de buenos aires",
    "bs.as.",
    "gba",
    "zona norte",
    "zona sur",
    "zona oeste",
    "la plata",
    "rosario",
    "cordoba",
    "córdoba",
    "mar del plata",
    "vicente lopez",
    "san isidro",
    "tigre",
    "avellaneda",
    "lanus",
    "moron",
    "ramos mejia",
)


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text or "")
        if unicodedata.category(c) != "Mn"
    )


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", strip_accents(text).lower()).strip()


def is_inside_caba_bbox(lat: Optional[float], lon: Optional[float]) -> bool:
    if lat is None or lon is None:
        return False
    return (
        CABA_BBOX["lat_min"] <= lat <= CABA_BBOX["lat_max"]
        and CABA_BBOX["lon_min"] <= lon <= CABA_BBOX["lon_max"]
    )


def has_non_caba_marker(raw: RawListing) -> bool:
    combined = normalize_text(f"{raw.city_label} {raw.zone_label} {raw.address} {raw.title}")
    # Note: "san nicolas de los arroyos" vs "san nicolas" (CABA)
    for marker in NON_CABA_MARKERS:
        if normalize_text(marker) in combined:
            # Guard against street names in CABA like "Av. San Isidro Labrador" or "Av. Córdoba" or "Ramos Mejía"
            if marker in ("cordoba", "córdoba", "san isidro", "ramos mejia", "avellaneda"):
                # Only reject if it's in city_label or explicitly after a comma as locality
                city_norm = normalize_text(raw.city_label)
                if normalize_text(marker) in city_norm:
                    return True
            else:
                return True
    return False


class GeoService:
    """Cached USIG + FOSSGIS pedestrian routing client."""

    def __init__(self, cache_path: Path = GEO_CACHE_PATH, offline: bool = False) -> None:
        self.cache_path = cache_path
        self.offline = offline
        self.session = requests.Session()
        self.session.headers.update(HTTP_HEADERS)
        self._last_request_ts = 0.0
        self.cache = self._load_cache()
        self._dirty = False

    def _load_cache(self) -> dict:
        if self.cache_path.exists():
            try:
                return json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"normalize": {}, "barrio": {}, "routes": {}}

    def save_cache(self) -> None:
        if not self._dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self.cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._dirty = False

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < 0.22:
            time.sleep(0.22 - elapsed)
        self._last_request_ts = time.monotonic()

    def normalize_caba_address(self, address: str) -> Optional[dict]:
        """Normalize an address via USIG GCBA and return {direccion, lat, lon}."""
        clean = re.sub(r"\s+", " ", address or "").strip()
        if not clean:
            return None
        # Strip floor/apt and cross-streets that confuse USIG parser
        clean = re.sub(r"\b(piso|dto|depto|unidad|uf)\b.*$", "", clean, flags=re.I).strip()
        clean = re.sub(r"\bentre\b.*$", "", clean, flags=re.I).strip()
        clean = re.sub(r"\bal\s+(\d+)\b", r" \1", clean, flags=re.I).strip()
        clean = clean.rstrip(".,;- ")
        if not clean:
            return None

        key = normalize_text(clean)
        if key in self.cache["normalize"]:
            return self.cache["normalize"][key]

        if self.offline:
            return None

        self._throttle()
        try:
            resp = self.session.get(
                USIG_NORMALIZE_URL,
                params={"direccion": f"{clean}, CABA", "geocodificar": "true"},
                timeout=8,
            )
            if resp.status_code == 200:
                items = resp.json().get("direccionesNormalizadas") or []
                for item in items:
                    coords = item.get("coordenadas") or {}
                    try:
                        lat = float(coords["y"])
                        lon = float(coords["x"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if is_inside_caba_bbox(lat, lon):
                        result = {
                            "direccion": item.get("direccion") or clean,
                            "lat": lat,
                            "lon": lon,
                        }
                        self.cache["normalize"][key] = result
                        self._dirty = True
                        return result
        except Exception:
            return None

        self.cache["normalize"][key] = None
        self._dirty = True
        return None

    def get_official_barrio(self, lat: float, lon: float) -> Optional[str]:
        """Query USIG datos_utiles to obtain the official GCBA barrio name."""
        if not is_inside_caba_bbox(lat, lon):
            return None
        key = f"{lat:.4f},{lon:.4f}"
        if key in self.cache["barrio"]:
            return self.cache["barrio"][key]

        if self.offline:
            return None

        self._throttle()
        try:
            resp = self.session.get(
                USIG_DATOS_UTILES_URL,
                params={"x": f"{lon:.6f}", "y": f"{lat:.6f}"},
                timeout=8,
            )
            if resp.status_code == 200:
                barrio = (resp.json().get("barrio") or "").strip()
                if barrio:
                    self.cache["barrio"][key] = barrio
                    self._dirty = True
                    return barrio
        except Exception:
            return None
        return None

    def classify_zone_eligibility(
        self, official_barrio: Optional[str], lat: Optional[float], lon: Optional[float], zone_hint: str = ""
    ) -> tuple[bool, str]:
        """
        Verify if the coordinate + official barrio belongs to the user's 4 target zones:
        Congreso, San Nicolás, Recoleta, Microcentro.
        """
        if not is_inside_caba_bbox(lat, lon):
            return False, "Fuera de CABA"

        barrio_norm = normalize_text(official_barrio or "")
        if barrio_norm not in TARGET_OFFICIAL_BARRIOS:
            return False, official_barrio or "Barrio fuera de zona"

        assert lat is not None and lon is not None
        hint_norm = normalize_text(zone_hint)

        if barrio_norm == "recoleta":
            return True, "Recoleta"

        if barrio_norm == "san nicolas":
            if "microcentro" in hint_norm or lon >= -58.381:
                return True, "Microcentro"
            if "congreso" in hint_norm and lon <= -58.389:
                return True, "Congreso"
            return True, "San Nicolás"

        if barrio_norm == "monserrat":
            # Only northern/eastern Monserrat (Microcentro / Congreso area), not Constitución border
            if lat >= -34.6185 and lon >= -58.404:
                if lon >= -58.381:
                    return True, "Microcentro"
                return True, "Congreso"
            return False, "Monserrat (sur)"

        if barrio_norm == "balvanera":
            # Only Congreso side of Balvanera (east of Pasco/Uriburu ~ -58.405, north of Belgrano ~ -34.616)
            if lat >= -34.616 and lon >= -58.405:
                return True, "Congreso"
            return False, "Balvanera (Once/Abasto)"

        return False, official_barrio or "Fuera de zona"

    def compute_walk_route(self, lat: float, lon: float, ref_key: str) -> WalkRoute:
        """Compute real pedestrian walk route via FOSSGIS OSRM foot router, with explicit fallback."""
        ref = REFERENCE_POINTS[ref_key]
        cache_key = f"{lat:.4f},{lon:.4f}->{ref_key}"
        if cache_key in self.cache["routes"]:
            cached = self.cache["routes"][cache_key]
            return WalkRoute(
                key=ref_key,
                label=ref["label"],
                address=ref["address"],
                minutes=int(cached["minutes"]),
                meters=int(cached["meters"]),
                route_type=cached["route_type"],
            )

        if not self.offline:
            self._throttle()
            try:
                url = f"{FOSSGIS_FOOT_URL}/{lon:.6f},{lat:.6f};{ref['lon']:.6f},{ref['lat']:.6f}"
                resp = self.session.get(url, params={"overview": "false"}, timeout=8)
                if resp.status_code == 200:
                    payload = resp.json()
                    routes = payload.get("routes") or []
                    if payload.get("code") == "Ok" and routes:
                        meters = max(1, round(float(routes[0]["distance"])))
                        seconds = float(routes[0]["duration"])
                        # OSRM foot speed can be slightly brisk (~5 km/h); ensure sane >= 1 min
                        minutes = max(1, round(seconds / 60.0))
                        self.cache["routes"][cache_key] = {
                            "minutes": minutes,
                            "meters": meters,
                            "route_type": "ruta_peatonal_real",
                        }
                        self._dirty = True
                        return WalkRoute(
                            key=ref_key,
                            label=ref["label"],
                            address=ref["address"],
                            minutes=minutes,
                            meters=meters,
                            route_type="ruta_peatonal_real",
                        )
            except Exception:
                pass

        # Honest Manhattan street-grid fallback (NEVER labeled as real pedestrian route)
        dlat_m = abs(lat - ref["lat"]) * 111_320.0
        dlon_m = abs(lon - ref["lon"]) * (111_320.0 * math.cos(math.radians(lat)))
        meters = max(50, round(dlat_m + dlon_m))
        minutes = max(1, round(meters / 75.0))  # ~4.5 km/h urban walking speed
        return WalkRoute(
            key=ref_key,
            label=ref["label"],
            address=ref["address"],
            minutes=minutes,
            meters=meters,
            route_type="estimado_grilla",
        )

    def resolve_and_route(self, raw: RawListing) -> Optional[dict]:
        """
        Validate location in CABA + target zones and compute walking routes.
        Returns None if outside CABA or outside target zones.
        """
        if has_non_caba_marker(raw):
            return None

        lat, lon = raw.lat, raw.lon
        norm_addr = raw.address.strip()

        if not is_inside_caba_bbox(lat, lon):
            # Reject obviously non-CABA coordinates (e.g., San Nicolás de los Arroyos at -33.33)
            if lat is not None and lon is not None:
                return None
            # Try USIG geocoding from address
            geo = self.normalize_caba_address(raw.address)
            if not geo:
                return None
            lat = geo["lat"]
            lon = geo["lon"]
            norm_addr = geo["direccion"]
        elif norm_addr:
            # Optionally clean up address casing via cache if available
            geo = self.normalize_caba_address(norm_addr)
            if geo and geo.get("direccion"):
                norm_addr = geo["direccion"]

        assert lat is not None and lon is not None
        official_barrio = self.get_official_barrio(lat, lon)
        if not official_barrio:
            return None

        eligible, zone_display = self.classify_zone_eligibility(
            official_barrio, lat, lon, raw.zone_label
        )
        if not eligible:
            return None

        walk_colon = self.compute_walk_route(lat, lon, "colon")
        walk_palacio = self.compute_walk_route(lat, lon, "palacio")
        walk_secondary = [
            self.compute_walk_route(lat, lon, "retiro_sm"),
            self.compute_walk_route(lat, lon, "trabajo"),
            self.compute_walk_route(lat, lon, "uai"),
        ]
        min_walk = min(walk_colon.minutes, walk_palacio.minutes)

        return {
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "official_barrio": official_barrio,
            "zone_display": zone_display,
            "normalized_address": norm_addr or raw.address or raw.title,
            "walk_colon": walk_colon,
            "walk_palacio": walk_palacio,
            "walk_secondary": walk_secondary,
            "min_primary_walk_min": min_walk,
        }
