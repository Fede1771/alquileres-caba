"""Daily email digest renderer and Gmail SMTP sender."""

from __future__ import annotations

import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

from scraper.models import ProcessedListing, SourceStatus


def _ars(val: Optional[int]) -> str:
    if val is None:
        return "Sin informar"
    return f"${val:,.0f}".replace(",", ".")


def build_email_content(
    *,
    run_at: str,
    is_initial: bool,
    new_listings: list[ProcessedListing],
    price_changes: list[ProcessedListing],
    all_confirmed: list[ProcessedListing],
    all_possible: list[ProcessedListing],
    source_statuses: list[SourceStatus],
    app_url: str = "",
) -> tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body)."""
    failed_sources = [s for s in source_statuses if s.integrated and s.status in ("error", "blocked")]
    partial_sources = [s for s in source_statuses if s.integrated and s.status == "partial"]

    relevant_new = [x for x in new_listings if x.overall_status in ("cumple", "posible_candidato")]
    relevant_changes = [x for x in price_changes if x.overall_status in ("cumple", "posible_candidato")]

    date_short = run_at[:10]
    if is_initial:
        subject = f"[Alquileres CABA] Selección inicial ({len(relevant_new)} candidatos) — {date_short}"
    elif failed_sources and not relevant_new and not relevant_changes:
        names = ", ".join(s.source_name for s in failed_sources)
        subject = f"[Alquileres CABA] Revisión incompleta (falló {names}) — {date_short}"
    elif not relevant_new and not relevant_changes:
        subject = f"[Alquileres CABA] Sin novedades hoy — {date_short}"
    else:
        parts = []
        if relevant_new:
            parts.append(f"{len(relevant_new)} nuevo{'s' if len(relevant_new) != 1 else ''}")
        if relevant_changes:
            parts.append(f"{len(relevant_changes)} cambio{'s' if len(relevant_changes) != 1 else ''} de precio")
        subject = f"[Alquileres CABA] {' · '.join(parts)} — {date_short}"

    if failed_sources:
        subject += " [ATENCIÓN FUENTES]"

    lines: list[str] = []
    if is_initial:
        lines.append("SELECCIÓN INICIAL DE ALQUILERES EN CABA")
        lines.append("Primer relevamiento automático para confirmar criterios y comparar próximas novedades.")
    else:
        lines.append("RESUMEN DIARIO DE ALQUILERES EN CABA")
        lines.append("Nota: 'Nuevo' significa detectado por primera vez desde la revisión anterior.")
    lines.append(f"Última revisión: {run_at}")
    if app_url:
        lines.append(f"Abrir buscador móvil: {app_url}")
    lines.append("")

    if failed_sources:
        lines.append("⚠ ADVERTENCIA — FUENTES CON FALLAS (no tomar como 'sin novedades' completas):")
        for s in failed_sources:
            lines.append(f"  - {s.source_name}: {s.message}")
        lines.append("")

    if partial_sources:
        lines.append("ℹ FUENTES PARCIALES:")
        for s in partial_sources:
            lines.append(f"  - {s.source_name}: {s.message}")
        lines.append("")

    if not relevant_new and not relevant_changes:
        if failed_sources:
            lines.append("No se detectaron avisos nuevos en las fuentes que respondieron, pero hubo errores en portales activos.")
        else:
            lines.append("Sin novedades: no aparecieron departamentos nuevos ni cambios de precio desde la revisión anterior.")
        lines.append(f"Resumen vigente: {len(all_confirmed)} confirmados y {len(all_possible)} posibles candidatos.")
    else:
        new_confirmed = [x for x in relevant_new if x.overall_status == "cumple"]
        new_possible = [x for x in relevant_new if x.overall_status == "posible_candidato"]

        if new_confirmed:
            lines.append(f"=== AVISOS NUEVOS QUE CUMPLEN ({len(new_confirmed)}) ===")
            for item in new_confirmed:
                lines.append(_format_text_item(item))
        if new_possible:
            lines.append(f"=== AVISOS NUEVOS — POSIBLES CANDIDATOS (FALTAN DATOS) ({len(new_possible)}) ===")
            for item in new_possible:
                lines.append(_format_text_item(item))
        if relevant_changes:
            lines.append(f"=== CAMBIOS DE PRECIO ({len(relevant_changes)}) ===")
            for item in relevant_changes:
                pc = item.price_change or {}
                lines.append(
                    f"- {item.address} ({item.zone_display}) | Antes total {_ars(pc.get('previous_total_ars'))} -> "
                    f"Ahora {_ars(item.total_ars)} | {item.url}"
                )

    plain = "\n".join(lines)

    # HTML version
    html_parts: list[str] = [
        "<!DOCTYPE html><html lang='es'><body style='font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f7f4ef;color:#1e1b18;margin:0;padding:16px;'>",
        "<div style='max-width:600px;margin:0 auto;background:#fffdf9;border:1px solid #e4ddd3;border-radius:12px;padding:20px;'>",
        f"<p style='font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#9d3d28;font-weight:700;margin:0 0 6px;'>{'Selección inicial' if is_initial else 'Resumen diario automático'}</p>",
        "<h1 style='font-size:20px;margin:0 0 8px;'>Buscador de Alquileres · CABA</h1>",
        f"<p style='font-size:13px;color:#5c554c;margin:0 0 14px;'>Revisión: {html.escape(run_at)}. {'Primer relevamiento base.' if is_initial else '“Nuevo” = detectado por primera vez desde la revisión anterior.'}</p>",
    ]
    if app_url:
        html_parts.append(
            f"<p style='margin:0 0 16px;'><a href='{html.escape(app_url)}' style='display:inline-block;background:#9d3d28;color:#fff;text-decoration:none;padding:10px 16px;border-radius:8px;font-weight:600;font-size:14px;'>Abrir tarjetas en el celular ↗</a></p>"
        )

    if failed_sources:
        html_parts.append("<div style='background:#fef2f2;border:1px solid #fecaca;border-radius:8px;padding:12px;margin-bottom:14px;'>")
        html_parts.append("<strong style='color:#991b1b;'>Atención: fallaron fuentes activas</strong><ul style='margin:6px 0 0;padding-left:18px;font-size:13px;color:#7f1d1d;'>")
        for s in failed_sources:
            html_parts.append(f"<li><strong>{html.escape(s.source_name)}:</strong> {html.escape(s.message)}</li>")
        html_parts.append("</ul></div>")

    if not relevant_new and not relevant_changes:
        msg = (
            "No hubo novedades en los portales que respondieron, aunque fallaron fuentes activas."
            if failed_sources
            else "Sin novedades desde la última revisión. Seguimos monitoreando."
        )
        html_parts.append(f"<p style='padding:12px;background:#f4efe7;border-radius:8px;font-size:14px;'>{html.escape(msg)}</p>")
        html_parts.append(f"<p style='font-size:13px;color:#5c554c;'>Vigentes en cartera: <strong>{len(all_confirmed)}</strong> confirmados y <strong>{len(all_possible)}</strong> posibles candidatos.</p>")
    else:
        new_confirmed = [x for x in relevant_new if x.overall_status == "cumple"]
        new_possible = [x for x in relevant_new if x.overall_status == "posible_candidato"]
        if new_confirmed:
            html_parts.append(f"<h2 style='font-size:16px;margin:18px 0 10px;color:#14532d;'>Nuevos que cumplen ({len(new_confirmed)})</h2>")
            html_parts.extend(_render_html_card(x) for x in new_confirmed)
        if new_possible:
            html_parts.append(f"<h2 style='font-size:16px;margin:18px 0 10px;color:#854d0e;'>Nuevos posibles — faltan datos ({len(new_possible)})</h2>")
            html_parts.extend(_render_html_card(x) for x in new_possible)
        if relevant_changes:
            html_parts.append(f"<h2 style='font-size:16px;margin:18px 0 10px;color:#1d4ed8;'>Cambios de precio ({len(relevant_changes)})</h2>")
            html_parts.extend(_render_html_card(x, is_price_change=True) for x in relevant_changes)

    html_parts.append("</div></body></html>")
    return subject, plain, "".join(html_parts)


def _format_text_item(item: ProcessedListing) -> str:
    colon_m = f"{item.walk_colon.minutes}m" if item.walk_colon else "?"
    pal_m = f"{item.walk_palacio.minutes}m" if item.walk_palacio else "?"
    pending = f" | Faltan datos: {'; '.join(item.pending_questions)}" if item.pending_questions else ""
    return (
        f"- [{item.primary_source_name}] {item.address} ({item.zone_display}) | "
        f"Alq {_ars(item.rent_ars)} + Exp {_ars(item.expenses_ars)} = {_ars(item.total_ars)} | "
        f"Colón {colon_m} / Palacio {pal_m}{pending}\n  {item.url}"
    )


def _render_html_card(item: ProcessedListing, is_price_change: bool = False) -> str:
    colon = f"{item.walk_colon.minutes} min" if item.walk_colon else "—"
    palacio = f"{item.walk_palacio.minutes} min" if item.walk_palacio else "—"
    badge = "≤ 10 min" if item.within_10min else ""
    pending_html = ""
    if item.pending_questions:
        items_li = "".join(f"<li>{html.escape(q)}</li>" for q in item.pending_questions)
        pending_html = f"<div style='margin-top:8px;padding:8px 10px;background:#fef9c3;border-radius:6px;font-size:12px;color:#713f12;'><strong>Falta consultar:</strong><ul style='margin:4px 0 0;padding-left:16px;'>{items_li}</ul></div>"
    change_html = ""
    if is_price_change and item.price_change:
        pc = item.price_change
        change_html = f"<p style='margin:4px 0;font-size:12px;color:#1d4ed8;font-weight:600;'>Antes total: {_ars(pc.get('previous_total_ars'))} -> Ahora: {_ars(item.total_ars)}</p>"

    return (
        "<div style='border:1px solid #e4ddd3;border-radius:10px;padding:12px;margin-bottom:10px;background:#fff;'>"
        f"<div style='font-size:12px;color:#6e655b;margin-bottom:4px;'>{html.escape(item.primary_source_name)} · {html.escape(item.zone_display)} {'· <strong style=\"color:#9d3d28;\">"+badge+"</strong>' if badge else ''}</div>"
        f"<div style='font-size:15px;font-weight:700;margin-bottom:4px;'>{html.escape(item.address)}</div>"
        f"<div style='font-size:13px;margin-bottom:6px;'>Alquiler <strong>{_ars(item.rent_ars)}</strong> + Expensas <strong>{_ars(item.expenses_ars)}</strong> = Total <strong>{_ars(item.total_ars)}</strong></div>"
        f"{change_html}"
        f"<div style='font-size:12px;color:#5c554c;'>A pie: Colón <strong>{colon}</strong> · Palacio Libertad <strong>{palacio}</strong></div>"
        f"{pending_html}"
        f"<p style='margin:10px 0 0;'><a href='{html.escape(item.url)}' style='color:#9d3d28;font-weight:700;font-size:13px;'>Ver publicación y fotos ↗</a></p>"
        "</div>"
    )


def save_email_preview(path: Path, subject: str, html_body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    banner = f"<!-- SUBJECT: {subject} -->\n"
    path.write_text(banner + html_body, encoding="utf-8")


def send_gmail_smtp(subject: str, plain_body: str, html_body: str) -> None:
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_APP_PASSWORD", "").strip()
    email_to = os.environ.get("EMAIL_TO", "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "465"))

    if not (smtp_user and smtp_pass and email_to):
        raise RuntimeError("Faltan variables de entorno SMTP_USER, SMTP_APP_PASSWORD o EMAIL_TO.")

    recipients = [r.strip() for r in email_to.split(",") if r.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_user, recipients, msg.as_string())
