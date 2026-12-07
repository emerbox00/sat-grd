# SAT-GRD design system

## Product context
SAT-GRD is a territorial and infrastructure monitoring platform for communities, municipalities and technical teams in Latin America (first examples in the Colombian Caribbean: Puente Pumarejo in Barranquilla, the coast of Puerto Colombia, a banana block in Zona Bananera, the canalized "arroyo de la 84" in Barranquilla). It joins three kinds of evidence on one timeline per monitored area: field photos captured offline on a phone, satellite and open data (rain, temperature, elevation, Sentinel imagery), and technical records (inspections, measurements). Every record is hash-chained and every area can be exported as a signed dossier ("expediente") that anyone can check in a public verifier without logging in.

UI language: Spanish (Colombia). Audience: municipal engineers, community leaders, risk officers, grant evaluators. Tone: precise, calm, trustworthy, never alarmist.

## Key screens
1. Demo / Resumen general (desktop dashboard): KPIs, map of monitored areas and active alerts, prioritized situations list, charts of alerts by level, areas by domain, data freshness.
2. Captura en campo (mobile PWA, 390px): network status, area selector, big photo button, GPS fix with accuracy, short note, save button that works offline, SHA-256 shown after capture, list of pending/sent captures.
3. Verificador público (desktop + mobile, no login): drop a dossier ZIP or JSON plus photos, optional published key fingerprint, "Verificar" button, plain-language result: what was verified (chain intact, signature valid, each photo matches its hash) and what a hash cannot prove.

## Core JTBD
- "When a slope, bridge or canal changes, I want to see it on one timeline with photos and satellite data so I can decide whether to send an inspection."
- "When I'm in the field without signal, I want to record a photo that nobody can later alter without it being noticed."
- "When someone hands me a dossier, I want to check it myself without trusting the platform."

## Current visual language (direction A — baseline)
- Dark "monitoring room": bg #0b1117, panels #111b24 / #16222d, lines #1f2e3b / #2a3d4d.
- Text #e6edf3 / #b4c2cf / muted #7d8fa0. Accent cyan #22d3ee (links #67e8f9).
- Status (always text + symbol, never color alone): informativa #60a5fa (i), preventiva #f59e0b (!), alta #f87171 (!!), crítica #e11d48 (▲), ok #34d399 (✓).
- Domains: infraestructura #a78bfa, riesgos #f87171, agricultura #4ade80, urbano #94a3b8, hidrología #22d3ee.
- Type: Inter / system sans for UI; JetBrains Mono for numbers, codes, hashes and dates. Card titles uppercase 0.78rem letter-spacing .09em.
- Radius 6/8/10/12px. Minimal shadows; subtle glow on live dots.
- Map: OpenStreetMap raster inverted to dark, colored area outlines, alert circles sized by level.

## Allowed alternative directions for the visual proposals
B — "Cuaderno de campo": warm paper background #f4efe6, ink #2a2620, secondary #6b6257, rules #ddd3c3, accent terracotta #b4532a, secondary accent river green #2f6f5e; status colors as above but darkened for light background (preventiva #b45309, alta #b91c1c, crítica #7f1d1d, ok #15803d, info #1d4ed8). Type: "Source Serif 4" for headings, "Inter" for UI, "JetBrains Mono" for hashes. Photos large, polaroid-like timeline, hand-drawn-feeling dividers (CSS only), map in light natural tones.

C — "Institucional cívico": white #ffffff and #f6f7f9 surfaces, ink #0f172a, secondary #475569, rules #e2e8f0, accent deep blue #1e3a8a with signal yellow #facc15 for highlights only; status colors as in B. Type: "IBM Plex Sans" for UI and headings (bold, large numerals), "IBM Plex Mono" for hashes. Strict 12-column grid, generous whitespace, editorial headings, printable.

No other fonts or colors may be introduced beyond A, B and C.

## Motion
Subtle only: 120–200ms transitions on hover/focus, spinner for loading, pulse on "live" data dot. No decorative animation.

## Requirements
- Accessible contrast (WCAG AA), focus outlines visible.
- Numbers tabular. Hashes in monospace, wrapped or truncated with middle ellipsis.
- Mobile capture screen: thumb-reachable primary button, works one-handed, large touch targets (≥ 48px).

## Patterns (added December 2026)
- **Tool card** (`ToolCard` in `frontend/src/components/Monitor.tsx`): 32px icon tile in `--brand-soft`, title 0.98rem/600 in `--ink`, status pill on the right (mono, uppercase, tones ok/off/wait/warn from status tokens), one explanatory paragraph, details as a two-column definition list, actions in a footer row separated by `--line`. Primary action filled, the rest outlined, link-like actions as ghost. Used for every area tool: signed case file, monthly analysis, timelapse, Bitcoin seals.
- **Area tools section**: titled section ("Herramientas del área") after the timeline panels, 2×2 grid on desktop, one column under 900px. A row of status chips above the timeline links to it, so tools are discoverable without scrolling.
- **Decision buttons are verbs** ("Confirmar", "Descartar", "Poner en revisión"), never the target state with an arrow.
- **Page flow on detail pages**: left column explains (what happened, evidence, why it matters), right column acts (field check, decide, history).
- **Severity and seasonal verdicts use the status tokens** (`--ok`, `--info`, `--prev`, `--high`), so the light theme gets the darkened tones; never hard-coded dark-theme hexes.
