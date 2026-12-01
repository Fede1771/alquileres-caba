"""Strict, conservative requirement evaluator for CABA apartment listings."""

from __future__ import annotations

import re
import unicodedata

from scraper.config import MAX_TOTAL_ARS
from scraper.models import OverallStatus, RawListing, RequirementCheck


def _norm(text: str) -> str:
    no_accents = "".join(
        c for c in unicodedata.normalize("NFD", text or "")
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", no_accents.lower()).strip()


def _format_ars(amount: int) -> str:
    return f"${amount:,.0f}".replace(",", ".")


def classify_listing(
    raw: RawListing, max_total_ars: int = MAX_TOTAL_ARS
) -> tuple[OverallStatus, list[RequirementCheck], list[str], list[str], list[str]]:
    """
    Evaluate all 7 mandatory user requirements without inventing missing data.
    Returns:
      (overall_status, checks, confirmed_items, pending_questions, rejection_reasons)
    """
    full_text = _norm(" ".join([raw.title, raw.description, " ".join(raw.features), raw.expenses_text]))
    title_desc = _norm(" ".join([raw.title, raw.description]))
    checks: list[RequirementCheck] = []

    # 1. Vivienda permanente
    url_norm = _norm(raw.url)
    title_norm = _norm(raw.title)
    temp_patterns = (
        r"\balquiler\s+tempor",
        r"\btemporari[oa]\b",
        r"\btemporal\b",
        r"\bpor\s+dia\b",
        r"\bpor\s+semana\b",
        r"\bcontrato\s+de\s+3\s+meses\b",
        r"\bpaquete\s+todo\s+incluido\b",
        r"\bsolo\s+(uso\s+)?comercial\b",
        r"\buso\s+exclusivo\s+oficina\b",
        r"\bapto\s+oficina\s+solamente\b",
        r"\balquiler\s+(?:de\s+)?oficina\b",
        r"\boficina\s+en\s+alquiler\b",
    )
    is_office_only = (
        any(re.search(p, full_text) for p in temp_patterns)
        or ("alquiler-oficina" in url_norm and "departamento" not in title_norm)
        or (re.search(r"\boficina\b", title_norm) and not re.search(r"\b(?:departamento|vivienda|apto\s+vivienda)\b", title_norm))
    )
    if is_office_only:
        checks.append(RequirementCheck(
            key="vivienda_permanente",
            label="Vivienda permanente",
            status="no_cumple",
            detail="El aviso indica alquiler temporario, paquete o uso no residencial.",
        ))
    else:
        checks.append(RequirementCheck(
            key="vivienda_permanente",
            label="Vivienda permanente",
            status="cumple",
            detail="Alquiler residencial tradicional (sin mención de temporario).",
        ))

    # 2. 3 ambientes con 2 dormitorios reales
    amb = raw.ambientes
    dorm = raw.dormitorios

    if amb is None:
        m_amb = re.search(r"\b([1-9])\s*(?:ambientes?|ambs?\.?)\b", title_desc)
        if m_amb:
            amb = int(m_amb.group(1))
        elif re.search(r"\btres\s+ambientes\b", title_desc):
            amb = 3
        elif re.search(r"\bmonoambiente\b", title_desc):
            amb = 1

    if dorm is None:
        m_dorm = re.search(r"\b([1-9])\s*(?:dormitorios?|dorm\.?|habitaciones?)\b", full_text)
        if m_dorm:
            dorm = int(m_dorm.group(1))
        elif re.search(r"\bdos\s+(?:dormitorios?|habitaciones?)\b", full_text):
            dorm = 2
        elif re.search(r"\bun\s+dormitorio\b", full_text):
            dorm = 1

    if (amb is not None and amb != 3) or (dorm is not None and dorm != 2):
        checks.append(RequirementCheck(
            key="ambientes_dormitorios",
            label="3 ambientes / 2 dormitorios",
            status="no_cumple",
            detail=f"Publicado como {amb or '?'} amb. y {dorm if dorm is not None else '?'} dorm.",
        ))
    elif amb == 3 and dorm == 2:
        checks.append(RequirementCheck(
            key="ambientes_dormitorios",
            label="3 ambientes / 2 dormitorios",
            status="cumple",
            detail="3 ambientes con 2 dormitorios confirmados.",
        ))
    else:
        checks.append(RequirementCheck(
            key="ambientes_dormitorios",
            label="3 ambientes / 2 dormitorios",
            status="pendiente",
            detail="Confirmar que tenga 3 ambientes y 2 dormitorios reales (no escritorio).",
        ))

    # 3. Presupuesto <= max_total_ars (alquiler + expensas)
    no_expenses_stated = bool(re.search(r"\b(?:sin\s+expensas|no\s+paga\s+expensas|expensas\s+incluidas)\b", full_text))
    effective_expenses = 0 if (raw.expenses_ars is None and no_expenses_stated) else raw.expenses_ars
    cap_label = f"Total mensual ≤ {_format_ars(max_total_ars)}"

    if raw.currency.upper() != "ARS":
        checks.append(RequirementCheck(
            key="presupuesto",
            label=cap_label,
            status="no_cumple",
            detail=f"Publicado en {raw.currency} (se busca alquiler en pesos hasta {_format_ars(max_total_ars)}).",
        ))
    elif raw.rent_ars is None or raw.rent_ars <= 50_000:
        checks.append(RequirementCheck(
            key="presupuesto",
            label=cap_label,
            status="pendiente",
            detail="Consultar valor del alquiler y expensas.",
        ))
    elif raw.rent_ars > max_total_ars:
        checks.append(RequirementCheck(
            key="presupuesto",
            label=cap_label,
            status="no_cumple",
            detail=f"Solo el alquiler ({_format_ars(raw.rent_ars)}) supera el tope de {_format_ars(max_total_ars)}.",
        ))
    elif effective_expenses is None:
        checks.append(RequirementCheck(
            key="presupuesto",
            label=cap_label,
            status="pendiente",
            detail=f"Falta confirmar monto de expensas (alquiler {_format_ars(raw.rent_ars)}).",
        ))
    else:
        total = raw.rent_ars + effective_expenses
        if total <= max_total_ars:
            exp_note = "sin expensas" if effective_expenses == 0 else f"expensas {_format_ars(effective_expenses)}"
            checks.append(RequirementCheck(
                key="presupuesto",
                label=cap_label,
                status="cumple",
                detail=f"Total {_format_ars(total)} ({_format_ars(raw.rent_ars)} + {exp_note}).",
            ))
        else:
            checks.append(RequirementCheck(
                key="presupuesto",
                label=cap_label,
                status="no_cumple",
                detail=f"Total {_format_ars(total)} supera el máximo de {_format_ars(max_total_ars)}.",
            ))

    # 4. Balcón propio (NO balcón francés)
    has_french_balcony = bool(re.search(r"\bbalc[oó]n(?:es)?\s+franc[eé]s\b", full_text))
    no_balcony = bool(re.search(r"\bsin\s+balcon\b|\bno\s+tiene\s+balcon\b", full_text))
    # Remove "balcon frances" before checking for real balcony
    text_wo_french = re.sub(r"\bbalcon(?:es)?\s+frances(?:es)?\b", "", full_text)
    has_real_balcony = bool(re.search(r"\bbalcon(?:es)?(?:\s+(?:corrido|aterrazado|propio|al\s+frente|contrafrente|con\s+parrilla|amplio|saliente))?\b", text_wo_french))

    if no_balcony:
        checks.append(RequirementCheck(
            key="balcon",
            label="Balcón propio",
            status="no_cumple",
            detail="El aviso indica que no tiene balcón.",
        ))
    elif has_french_balcony and not has_real_balcony:
        checks.append(RequirementCheck(
            key="balcon",
            label="Balcón propio",
            status="no_cumple",
            detail="Tiene balcón francés únicamente (no equivale a balcón propio).",
        ))
    elif has_real_balcony:
        checks.append(RequirementCheck(
            key="balcon",
            label="Balcón propio",
            status="cumple",
            detail="Balcón propio mencionado en la publicación (no francés).",
        ))
    else:
        checks.append(RequirementCheck(
            key="balcon",
            label="Balcón propio",
            status="pendiente",
            detail="Confirmar si cuenta con balcón propio (no balcón francés).",
        ))

    # 5. Aceptación de perro pequeño
    pet_no = bool(re.search(
        r"\bno\s+(?:acepta|admite|permite|se\s+aceptan|se\s+admiten|se\s+permiten)\s+mascotas\b"
        r"|\bsin\s+mascotas\b|\bno\s+apto\s+mascotas\b|\badmite\s+mascotas:\s*no\b|\bacepta\s+mascotas:\s*no\b",
        full_text,
    ))
    pet_yes = bool(re.search(
        r"\b(?:acepta|admite|permite|se\s+aceptan|se\s+admiten|apto)\s+mascotas\b"
        r"|\bpet\s*-?\s*friendly\b|\bacepta\s+perro\b|\bmascotas\s+pequenas\b"
        r"|\badmite\s+mascotas:\s*si\b|\bacepta\s+mascotas:\s*si\b",
        full_text,
    ))
    if pet_no:
        checks.append(RequirementCheck(
            key="mascotas",
            label="Acepta perro pequeño",
            status="no_cumple",
            detail="La publicación indica que no acepta mascotas.",
        ))
    elif pet_yes:
        checks.append(RequirementCheck(
            key="mascotas",
            label="Acepta perro pequeño",
            status="cumple",
            detail="Indica que acepta mascotas.",
        ))
    else:
        checks.append(RequirementCheck(
            key="mascotas",
            label="Acepta perro pequeño",
            status="pendiente",
            detail="Consultar si acepta un perro pequeño.",
        ))

    # 6. Conexión para lavarropas (NO asumir "lavadero" como suficiente)
    washer_yes = bool(re.search(
        r"\b(?:conexion|instalacion|espacio|lugar|toma|salida|desague|carga)\s+(?:para\s+|de\s+)?lavarropas\b"
        r"|\blavarropas\s+(?:propio|en\s+cocina|en\s+lavadero|en\s+bano|instalado|incluido)\b"
        r"|\b(?:con|incluye|posee|tiene)\s+lavarropas\b",
        full_text,
    ))
    has_generic_lavadero = bool(re.search(r"\blavadero\b|\blaundry\b", full_text))
    if washer_yes:
        checks.append(RequirementCheck(
            key="lavarropas",
            label="Conexión para lavarropas",
            status="cumple",
            detail="Confirma conexión/espacio para lavarropas.",
        ))
    elif has_generic_lavadero:
        checks.append(RequirementCheck(
            key="lavarropas",
            label="Conexión para lavarropas",
            status="pendiente",
            detail="Menciona lavadero/laundry; confirmar conexión propia para lavarropas dentro del depto.",
        ))
    else:
        checks.append(RequirementCheck(
            key="lavarropas",
            label="Conexión para lavarropas",
            status="pendiente",
            detail="Consultar si tiene conexión para lavarropas.",
        ))

    # 7. Aire acondicionado instalado en living/comedor Y en ambos dormitorios
    ac_no = bool(re.search(r"\bsin\s+aire\s+acondicionado\b|\bsolo\s+preinstalacion\s+de\s+aire\b", full_text))
    ac_all_rooms = bool(re.search(
        r"\b(?:aire(?:s)?(?:\s+acondicionado(?:s)?)?|splits?|equipos?\s+frio\s*/?\s*calor|a/a)\s+(?:instalados?\s+)?en\s+(?:todos\s+los\s+ambientes|los\s+3\s+ambientes|los\s+tres\s+ambientes|living(?:\s*/?\s*comedor)?\s+y\s+(?:en\s+)?(?:ambos|los\s+2|los\s+dos)\s+dormitorios|living(?:\s*/?\s*comedor)?\s+y\s+dormitorios)\b"
        r"|\b(?:3|tres)\s+(?:equipos\s+de\s+)?(?:aire(?:s)?\s+acondicionado(?:s)?|splits?)\b"
        r"|\baires?\s+en\s+todos\s+los\s+ambientes\b",
        full_text,
    ))
    ac_generic = bool(re.search(r"\baire\s+acondicionado\b|\bsplit\b|\bfrio\s*/?\s*calor\b|\ba/a\b", full_text))

    if ac_no:
        checks.append(RequirementCheck(
            key="aire_acondicionado",
            label="A/A en living y 2 dormitorios",
            status="no_cumple",
            detail="Indica sin aire acondicionado o solo preinstalación.",
        ))
    elif ac_all_rooms:
        checks.append(RequirementCheck(
            key="aire_acondicionado",
            label="A/A en living y 2 dormitorios",
            status="cumple",
            detail="Confirma aire acondicionado en living y ambos dormitorios.",
        ))
    elif ac_generic:
        checks.append(RequirementCheck(
            key="aire_acondicionado",
            label="A/A en living y 2 dormitorios",
            status="pendiente",
            detail="Menciona aire acondicionado; confirmar equipos instalados en living y ambos dormitorios.",
        ))
    else:
        checks.append(RequirementCheck(
            key="aire_acondicionado",
            label="A/A en living y 2 dormitorios",
            status="pendiente",
            detail="Consultar si tiene aire acondicionado instalado en living y ambos dormitorios.",
        ))

    confirmed_items = [f"{c.label}: {c.detail}" for c in checks if c.status == "cumple"]
    pending_questions = [c.detail for c in checks if c.status == "pendiente"]
    rejection_reasons = [f"{c.label}: {c.detail}" for c in checks if c.status == "no_cumple"]

    if rejection_reasons:
        overall: OverallStatus = "no_cumple"
    elif pending_questions:
        overall = "posible_candidato"
    else:
        overall = "cumple"

    return overall, checks, confirmed_items, pending_questions, rejection_reasons
