"""Configuration constants and verified reference coordinates for CABA."""

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
WEB_PUBLIC_DATA_DIR = ROOT_DIR / "web" / "public" / "data"

MAX_TOTAL_ARS = int(os.environ.get("MAX_TOTAL_ARS", "950000"))
FETCH_CEILING_ARS = int(
    os.environ.get("FETCH_CEILING_ARS", str(max(MAX_TOTAL_ARS + 450_000, 1_400_000)))
)
MAX_RENT_PREFILTER_ARS = FETCH_CEILING_ARS
WITHIN_10_MIN_THRESHOLD = 11  # Approx. 10 min walk highlight

# Bounding box strictly covering Ciudad Autónoma de Buenos Aires (CABA)
CABA_BBOX = {
    "lat_min": -34.710,
    "lat_max": -34.525,
    "lon_min": -58.535,
    "lon_max": -58.330,
}

# Verified USIG GCBA coordinates
REFERENCE_POINTS = {
    "colon": {
        "key": "colon",
        "label": "Teatro Colón",
        "address": "Libertad 621, CABA",
        "lat": -34.601203,
        "lon": -58.383903,
        "priority": "primary",
    },
    "palacio": {
        "key": "palacio",
        "label": "Palacio Libertad",
        "address": "Sarmiento 151, CABA",
        "lat": -34.604238,
        "lon": -58.369377,
        "priority": "primary",
    },
    "retiro_sm": {
        "key": "retiro_sm",
        "label": "Tren San Martín (Retiro)",
        "address": "Av. Dr. José María Ramos Mejía 1500, CABA",
        "lat": -34.590128,
        "lon": -58.373280,
        "priority": "secondary",
    },
    "trabajo": {
        "key": "trabajo",
        "label": "Trabajo (Av. Santa Fe 1500)",
        "address": "Av. Santa Fe 1500, CABA",
        "lat": -34.595842,
        "lon": -58.388251,
        "priority": "secondary",
    },
    "uai": {
        "key": "uai",
        "label": "UAI (Av. San Juan 951)",
        "address": "Av. San Juan 951, CABA",
        "lat": -34.622032,
        "lon": -58.379286,
        "priority": "secondary",
    },
}

# Target zones requested by the user:
# - Recoleta (official barrio: Recoleta)
# - San Nicolás (official barrio: San Nicolas)
# - Microcentro (eastern San Nicolas + northern Monserrat)
# - Congreso (eastern Balvanera, western San Nicolas, northern Monserrat around Callao/Entre Ríos/Rivadavia)
TARGET_OFFICIAL_BARRIOS = {"recoleta", "san nicolas", "monserrat", "balvanera"}

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9",
}
