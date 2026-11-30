# PRODUCT.md — Buscador Personal de Alquileres CABA

## Purpose
Personal mobile-first apartment finder for a couple and their small dog looking for a permanent 3-room (2-bedroom) rental in CABA (Congreso, San Nicolás, Recoleta, Microcentro) up to ARS $950,000/month total (rent + expenses), prioritizing walking proximity to Teatro Colón (Libertad 621) and Palacio Libertad (Sarmiento 151).

## Core Audience & Context
- Primarily used on a smartphone one-handed by the user's partner (who does not check email or use Telegram).
- Must require zero unnecessary login/install barriers, allow adding to the home screen (PWA), preserve exact scroll position when opening original portal photos/listings, and sync favorites/discards across both phones at $0/month.

## Constraints & Non-Negotiables
- Zero hallucinated apartment features or fake photos.
- Strict separation between confirmed matches ("Cumple según aviso") and incomplete candidates ("Posible candidato: faltan datos"), explicitly stating what to ask before visiting.
- Honest transparency of working vs blocked/failed sources — never mask source errors as "sin novedades".
- Crisp editorial warmth ("Porteño Architectural Paper & Colón Terracotta") using Meta Astryx primitives with custom OKLCH tokens, high contrast, ≥48px touch targets, and zero horizontal overflow on 360px–430px viewports.
