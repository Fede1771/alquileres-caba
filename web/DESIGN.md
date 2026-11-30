# DESIGN.md — Porteño Architectural Paper & Colón Terracotta

## Aesthetic Direction
Inspired by Buenos Aires architectural monographs and editorial classifieds: warm cotton paper surfaces, deep espresso ink, Teatro Colón terracotta as the primary interactive accent, brass-gold badges for apartments within ~10 minutes on foot, botanical patina green for confirmed requirements, and warm ochre for pending questions.

## Color System (OKLCH)
- `--bg-paper`: `oklch(97.5% 0.008 78)` (warm limestone paper)
- `--bg-card`: `oklch(99.6% 0.003 78)` (raised archival card)
- `--bg-inset`: `oklch(94.8% 0.011 75)` (recessed price/walk tray)
- `--ink-primary`: `oklch(19% 0.015 48)` (deep espresso ink)
- `--ink-muted`: `oklch(46% 0.014 55)` (secondary metadata)
- `--accent-colon`: `oklch(50% 0.145 32)` (Teatro Colón terracotta — primary CTA)
- `--accent-colon-press`: `oklch(43% 0.145 32)`
- `--gold-10min`: `oklch(86% 0.13 84)` / text `oklch(24% 0.05 70)` (≤10 min highlight)
- `--ok-bg`: `oklch(94% 0.045 152)` / `--ok-ink`: `oklch(34% 0.095 155)`
- `--warn-bg`: `oklch(95% 0.055 82)` / `--warn-ink`: `oklch(38% 0.095 62)`
- `--err-bg`: `oklch(94% 0.045 25)` / `--err-ink`: `oklch(40% 0.13 25)`
- `--hairline`: `oklch(20% 0.012 50 / 0.11)`

## Typography
- Display headings: `Newsreader` (editorial serif, optical size)
- UI & cards: `Albert Sans` (clean humanist sans, legible at 14–16px)
- Prices, walking minutes, square meters: `JetBrains Mono` with `font-variant-numeric: tabular-nums`

## Anti-Slop Guardrails
- No generic purple/blue gradients or glassmorphism.
- No nested cards-inside-cards (use subtle hairline rules and recessed surface fills instead).
- No truncated/clipped text in 1-hand mobile view; no horizontal scrolling on the page.
- All interactive buttons and filter targets ≥ 44–48px height on touch screens.
