"""Registry of all evaluated portals (active integrations + honest non-integrable status)."""

from __future__ import annotations

from scraper.models import SourceStatus
from scraper.sources.common import now_iso
from scraper.sources.inmoclick import fetch_inmoclick
from scraper.sources.mercadolibre import fetch_mercadolibre
from scraper.sources.mudafy import fetch_mudafy
from scraper.sources.zonaprop import fetch_zonaprop

ACTIVE_FETCHERS = [
    fetch_zonaprop,
    fetch_mercadolibre,
    fetch_inmoclick,
    fetch_mudafy,
]


def get_non_integrated_sources() -> list[SourceStatus]:
    ts = now_iso()
    entries = [
        (
            "argenprop",
            "Argenprop",
            "blocked",
            "Protegido por AWS WAF (HTTP 202 con desafío JavaScript); no se elude por respeto a restricciones.",
            "https://www.argenprop.com/departamentos/alquiler/recoleta-o-san-nicolas-o-congreso-o-microcentro/3-ambientes",
        ),
        (
            "buscainmueble",
            "Buscainmueble",
            "blocked",
            "Comparte plataforma sosiva451.com con AWS WAF (HTTP 202); requiere navegador manual.",
            "https://www.buscainmueble.com/departamentos-alquiler-recoleta-3-ambientes",
        ),
        (
            "inmuebles_clarin",
            "Inmuebles Clarín",
            "blocked",
            "Comparte plataforma sosiva451.com con AWS WAF (HTTP 202); sin feed público.",
            "https://www.inmuebles.clarin.com/",
        ),
        (
            "properati",
            "Properati",
            "blocked",
            "Devuelve HTTP 401 Access Denied para consultas automatizadas sin navegador.",
            "https://www.properati.com.ar/s/recoleta-capital-federal/departamento/alquiler/3-ambientes",
        ),
        (
            "remax",
            "RE/MAX Argentina",
            "blocked",
            "Aplicación SPA cuya API (api-ar.redremax.com) responde HTTP 403 Forbidden.",
            "https://www.remax.com.ar/listings/rent",
        ),
        (
            "cabaprop",
            "Cabaprop",
            "not_integrated",
            "Portal Next.js con carga dinámica privada; no expone API pública ni listado SSR.",
            "https://cabaprop.com.ar/propiedades/alquilar-departamento-san-nicolas-recoleta-congreso-3-ambientes",
        ),
        (
            "soloduenos",
            "SoloDueños",
            "not_integrated",
            "SPA respaldada por Supabase privado sin feed RSS ni endpoints públicos documentados.",
            "https://www.soloduenos.com/",
        ),
        (
            "enbuenosaires",
            "En Buenos Aires",
            "error",
            "Tiempo de espera agotado (timeout) al conectar con enbuenosaires.com.",
            "https://www.enbuenosaires.com/alquileres/departamentos/capital-federal/",
        ),
        (
            "bienesonline",
            "BienesOnline",
            "not_integrated",
            "Redirige a bienesonline.ai sin rutas de búsqueda estables para CABA.",
            "https://bienesonline.ai/es/argentina",
        ),
    ]
    return [
        SourceStatus(
            source_id=sid,
            source_name=sname,
            integrated=False,
            status=st,  # type: ignore[arg-type]
            listings_found=0,
            candidates_kept=0,
            message=msg,
            manual_search_url=url,
            checked_at=ts,
        )
        for sid, sname, st, msg, url in entries
    ]
