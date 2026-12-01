"""Automated unit and integration tests for CABA apartment finder."""

from __future__ import annotations

import json
from pathlib import Path

from scraper.classifier import classify_listing
from scraper.dedup import deduplicate_listings
from scraper.emailer import build_email_content
from scraper.geo import GeoService
from scraper.history import apply_history
from scraper.models import RawListing, SourceStatus
from scraper.run import preserve_failed_source_listings, process_raw_listings


def _full_passing_listing(**overrides) -> RawListing:
    base = dict(
        source_id="zonaprop",
        source_name="Zonaprop",
        external_id="zp-1",
        url="https://www.zonaprop.com.ar/propiedades/clasificado/demo-1.html",
        title="Departamento 3 ambientes con balcón corrido en San Nicolás",
        address="Talcahuano 450",
        zone_label="San Nicolás",
        city_label="Capital Federal",
        rent_ars=700_000,
        currency="ARS",
        expenses_ars=250_000,
        ambientes=3,
        dormitorios=2,
        surface_total_m2=68,
        surface_covered_m2=62,
        description=(
            "Hermoso departamento de 3 ambientes con 2 dormitorios reales, balcón corrido al frente, "
            "conexión para lavarropas en cocina y aire acondicionado instalado en living y ambos dormitorios. "
            "Acepta mascotas pequeñas."
        ),
        lat=-34.6032,
        lon=-58.3852,
    )
    base.update(overrides)
    return RawListing(**base)


def _offline_geo(tmp_path: Path) -> GeoService:
    geo = GeoService(cache_path=tmp_path / "geo_cache.json", offline=True)
    # Seed USIG official barrio cache for deterministic offline tests
    geo.cache["barrio"]["-34.6032,-58.3852"] = "San Nicolas"
    geo.cache["barrio"]["-34.5880,-58.3930"] = "Recoleta"
    geo.cache["routes"]["-34.6032,-58.3852->colon"] = {
        "minutes": 4,
        "meters": 320,
        "route_type": "ruta_peatonal_real",
    }
    geo.cache["routes"]["-34.6032,-58.3852->palacio"] = {
        "minutes": 18,
        "meters": 1450,
        "route_type": "ruta_peatonal_real",
    }
    geo.cache["routes"]["-34.5880,-58.3930->colon"] = {
        "minutes": 21,
        "meters": 1750,
        "route_type": "ruta_peatonal_real",
    }
    geo.cache["routes"]["-34.5880,-58.3930->palacio"] = {
        "minutes": 29,
        "meters": 2400,
        "route_type": "ruta_peatonal_real",
    }
    return geo


def test_budget_sum_and_missing_expenses():
    # Exactly 950.000 -> cumple
    ok, checks, _, _, _ = classify_listing(_full_passing_listing(rent_ars=700_000, expenses_ars=250_000))
    assert ok == "cumple"

    # 700.000 + 260.000 = 960.000 -> no_cumple
    over, checks_over, _, _, rej = classify_listing(_full_passing_listing(rent_ars=700_000, expenses_ars=260_000))
    assert over == "no_cumple"
    assert any("960.000" in r for r in rej)

    # Missing expenses -> posible_candidato (never confirmed!)
    missing_exp, _, _, pending, _ = classify_listing(_full_passing_listing(rent_ars=700_000, expenses_ars=None))
    assert missing_exp == "posible_candidato"
    assert any("expensas" in q.lower() for q in pending)

    # Explicit "sin expensas" -> cumple
    no_exp, _, _, _, _ = classify_listing(
        _full_passing_listing(
            rent_ars=880_000,
            expenses_ars=None,
            description=(
                "3 ambientes, 2 dormitorios, sin expensas, balcón corrido, acepta mascotas, "
                "conexión para lavarropas, aire en living y ambos dormitorios."
            ),
        )
    )
    assert no_exp == "cumple"


def test_strict_requirements_never_assume_ambiguous_text():
    # Generic "aire acondicionado" & generic "lavadero" MUST remain pendiente
    status, checks, _, pending, _ = classify_listing(
        _full_passing_listing(
            description="3 ambientes, 2 dormitorios, balcón al frente, acepta mascotas, lavadero y aire acondicionado."
        )
    )
    assert status == "posible_candidato"
    by_key = {c.key: c for c in checks}
    assert by_key["aire_acondicionado"].status == "pendiente"
    assert by_key["lavarropas"].status == "pendiente"
    assert any("living y ambos dormitorios" in q.lower() for q in pending)
    assert any("lavarropas" in q.lower() for q in pending)

    # Balcón francés -> no_cumple
    st_fr, checks_fr, _, _, _ = classify_listing(
        _full_passing_listing(
            title="3 ambientes con balcón francés",
            description="3 ambientes, 2 dormitorios, balcón francés, acepta mascotas, conexión para lavarropas, aire en living y dormitorios.",
        )
    )
    assert st_fr == "no_cumple"
    assert next(c for c in checks_fr if c.key == "balcon").status == "no_cumple"

    # No acepta mascotas -> no_cumple
    st_pet, _, _, _, _ = classify_listing(
        _full_passing_listing(
            description="3 ambientes, 2 dormitorios, balcón, no acepta mascotas, conexión para lavarropas, aire en living y dormitorios."
        )
    )
    assert st_pet == "no_cumple"

    # Alquiler temporario -> no_cumple
    st_tmp, _, _, _, _ = classify_listing(
        _full_passing_listing(
            title="Alquiler temporario 3 ambientes en Recoleta",
        )
    )
    assert st_tmp == "no_cumple"

    # Alquiler oficina -> no_cumple
    st_off, _, _, _, _ = classify_listing(
        _full_passing_listing(
            url="https://www.zonaprop.com.ar/propiedades/clasificado/alclapin-alquiler-oficina-tucuman-1400.html",
            title="Alquiler Oficina Tucuman 1400",
        )
    )
    assert st_off == "no_cumple"

    # Placeholder rent $0 -> pendiente
    st_zero, _, _, pend_zero, _ = classify_listing(_full_passing_listing(rent_ars=0))
    assert st_zero == "posible_candidato"
    assert any("consultar valor" in q.lower() for q in pend_zero)


def test_san_nicolas_de_los_arroyos_rejected_and_walking_sort(tmp_path: Path):
    geo = _offline_geo(tmp_path)
    fake_sn_arroyos = _full_passing_listing(
        external_id="arroyos",
        url="https://example.com/arroyos",
        city_label="San Nicolás de los Arroyos, Provincia de Buenos Aires",
        zone_label="San Nicolás",
        lat=-33.333,
        lon=-60.211,
    )
    near_colon = _full_passing_listing(
        external_id="near",
        url="https://example.com/near",
        lat=-34.6032,
        lon=-58.3852,
    )
    far_recoleta = _full_passing_listing(
        external_id="far",
        url="https://example.com/far",
        address="Av. Las Heras 2100",
        zone_label="Recoleta",
        lat=-34.5880,
        lon=-58.3930,
    )

    results = process_raw_listings([fake_sn_arroyos, far_recoleta, near_colon], geo)
    urls = [r.url for r in results]
    assert "https://example.com/arroyos" not in urls
    assert urls == ["https://example.com/near", "https://example.com/far"]
    assert results[0].within_10min is True
    assert results[1].within_10min is False
    assert results[0].walk_colon is not None and results[0].walk_colon.route_type == "ruta_peatonal_real"

    # Also verify grid fallback explicitly marks route_type="estimado_grilla"
    fallback_route = geo.compute_walk_route(-34.6001, -58.3901, "colon")
    assert fallback_route.route_type == "estimado_grilla"


def test_cross_portal_duplicate_merge_and_history_price_changes(tmp_path: Path):
    geo = _offline_geo(tmp_path)
    zp = _full_passing_listing(
        source_id="zonaprop",
        source_name="Zonaprop",
        url="https://www.zonaprop.com.ar/propiedades/talcahuano-450.html",
        address="Talcahuano al 450",
        rent_ars=700_000,
        expenses_ars=200_000,
    )
    ml = _full_passing_listing(
        source_id="mercadolibre",
        source_name="Mercado Libre Inmuebles",
        url="https://departamento.mercadolibre.com.ar/MLA-12345",
        address="Talcahuano 452",
        rent_ars=700_000,
        expenses_ars=None,  # less complete than ZP
    )
    merged = process_raw_listings([ml, zp], geo)
    assert len(merged) == 1
    assert merged[0].primary_source_id == "zonaprop"
    assert len(merged[0].also_on) == 1
    assert merged[0].also_on[0].source_id == "mercadolibre"

    # Run 1 -> initial selection
    hist = {"run_count": 0, "last_run_at": None, "items": {}, "url_to_canonical": {}}
    hist, new1, changes1, init1 = apply_history(merged, hist, "2026-11-30T09:00:00-03:00")
    assert init1 is True
    assert len(new1) == 1
    assert len(changes1) == 0

    # Run 2 with price drop -> appears in price_changes, NOT new_listings
    merged_drop = process_raw_listings(
        [_full_passing_listing(url=zp.url, rent_ars=650_000, expenses_ars=200_000)],
        geo,
    )
    hist, new2, changes2, init2 = apply_history(merged_drop, hist, "2026-12-01T09:00:00-03:00")
    assert init2 is False
    assert len(new2) == 0
    assert len(changes2) == 1
    assert changes2[0].price_change["previous_total_ars"] == 900_000
    assert changes2[0].price_change["new_total_ars"] == 850_000


def test_email_never_claims_sin_novedades_when_source_fails():
    failed = SourceStatus(
        source_id="zonaprop",
        source_name="Zonaprop",
        integrated=True,
        status="error",
        listings_found=0,
        candidates_kept=0,
        message="HTTP 503",
        manual_search_url="https://www.zonaprop.com.ar",
        checked_at="2026-12-01T09:00:00-03:00",
    )
    subject, plain, html_body = build_email_content(
        run_at="2026-12-01T09:00:00-03:00",
        is_initial=False,
        new_listings=[],
        price_changes=[],
        all_confirmed=[],
        all_possible=[],
        source_statuses=[failed],
    )
    assert "Sin novedades" not in subject
    assert "Revisión incompleta" in subject
    assert "Zonaprop" in plain
    assert "fallaron fuentes activas" in html_body


def test_dynamic_budget_override_and_failed_source_preservation(tmp_path: Path):
    geo = _offline_geo(tmp_path)
    # 700k + 300k = 1.000.000: fails at 950k, passes at 1.050.000
    listing = _full_passing_listing(rent_ars=700_000, expenses_ars=300_000)
    st_950, _, _, _, _ = classify_listing(listing, max_total_ars=950_000)
    st_1050, _, _, _, _ = classify_listing(listing, max_total_ars=1_050_000)
    assert st_950 == "no_cumple"
    assert st_1050 == "cumple"

    # Preserve Zonaprop listing if Zonaprop fails on a later cloud run
    prev_processed = process_raw_listings([listing], geo, max_total_ars=1_050_000)
    prev_path = tmp_path / "listings.json"
    prev_path.write_text(json.dumps({"listings": [x.to_dict() for x in prev_processed]}), encoding="utf-8")

    failed_zp = SourceStatus(
        source_id="zonaprop",
        source_name="Zonaprop",
        integrated=True,
        status="error",
        listings_found=0,
        candidates_kept=0,
        message="HTTP 403",
        manual_search_url="https://www.zonaprop.com.ar",
        checked_at="2026-12-01T09:00:00-03:00",
    )
    carried = preserve_failed_source_listings([], [failed_zp], prev_path)
    assert len(carried) == 1
    assert carried[0].stale_source_warning is True
    assert carried[0].is_new is False

