# Theme

## Token summary (app, dark theme)
- bg #0b1117, bg2 #0e161e, panel #111b24, panel2 #16222d, raise #1b2a37, line #1f2e3b, line2 #2a3d4d
- ink #e6edf3, ink2 #b4c2cf, muted #7d8fa0
- brand (cyan) #22d3ee, brand-d #0e7490, link #67e8f9; side #080d12
- status: info #60a5fa, preventiva #f59e0b, alta #f87171, crítica #e11d48, ok #34d399, simulated #facc15
- domain colors: infraestructura #a78bfa, geodinámica #fb923c, hidrología #22d3ee, riesgos #f87171, agricultura #4ade80, urbano #94a3b8
- fonts: Inter/system sans for UI; JetBrains Mono/IBM Plex Mono/ui-monospace for numbers, codes, hashes. Base 14px. h3 card titles: .78rem uppercase letter-spacing .09em.
- radius: 6px controls, 8px small panels, 10px cards, 12px login card. Shadows minimal; glow on brand dots.
- layout: top bar 52px, sidebar 228px, content padding 20/24px. Breakpoints 1100px and 760px.
- verifier page (separate, light): see raw style.css below.

## Raw sources

### `frontend/src/styles.css`

```css
/* SAT-GRD · tema oscuro de sala de monitoreo.
   Los niveles de alerta se distinguen por texto y símbolo, además del color. */
:root {
  color-scheme: dark;
  --bg: #0b1117; --bg2: #0e161e; --panel: #111b24; --panel2: #16222d; --raise: #1b2a37;
  --line: #1f2e3b; --line2: #2a3d4d;
  --ink: #e6edf3; --ink2: #b4c2cf; --muted: #7d8fa0;
  --brand: #22d3ee; --brand-d: #0e7490; --brand-ink: #04222b; --link: #67e8f9;
  --side: #080d12; --side2: #121d27;
  --info: #60a5fa; --prev: #f59e0b; --high: #f87171; --crit: #e11d48; --ok: #34d399; --sim: #facc15;
  --mono: "JetBrains Mono", "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
  font-family: "Inter", "IBM Plex Sans", "Segoe UI", system-ui, -apple-system, sans-serif; font-size: 14px;
  color: var(--ink); background: var(--bg);
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); }
::selection { background: rgba(34, 211, 238, .3); }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
h1 { font-size: 1.4rem; margin: 0 0 4px; font-weight: 650; letter-spacing: -0.01em; }
h3 { font-size: .78rem; margin: 0; text-transform: uppercase; letter-spacing: .09em; color: var(--ink2); font-weight: 650; }
h4 { margin: 16px 0 8px; font-size: .74rem; text-transform: uppercase; letter-spacing: .09em; color: var(--muted); font-weight: 650; }
code { font-family: var(--mono); font-size: .84em; background: var(--raise); color: var(--ink2); padding: 1px 5px; border-radius: 4px; }
code.wrap { white-space: pre-wrap; word-break: break-word; }
input, select, textarea { font: inherit; padding: 7px 9px; border: 1px solid var(--line2); border-radius: 6px; background: var(--bg2); color: var(--ink); min-width: 0; }
input::placeholder, textarea::placeholder { color: #5c6f80; }
input:focus, select:focus, textarea:focus, button:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
input[type="date"]::-webkit-calendar-picker-indicator { filter: invert(.8); }
textarea { width: 100%; resize: vertical; }
fieldset { border: 0; padding: 0; margin: 0; }
.muted { color: var(--muted); } .small { font-size: .8rem; } .nowrap { white-space: nowrap; }
.row { display: flex; align-items: center; } .row.gap { gap: 8px; } .gap { gap: 8px; } .between { justify-content: space-between; } .wrap { flex-wrap: wrap; }
.stack { display: flex; flex-direction: column; gap: 0; }
.btn { font: inherit; border: 1px solid var(--line2); background: var(--panel2); color: var(--ink); padding: 6px 12px; border-radius: 6px; cursor: pointer; display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; transition: background .12s, border-color .12s; }
.btn:hover:not(:disabled) { background: var(--raise); border-color: #3a5163; text-decoration: none; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn.primary { background: var(--brand); border-color: var(--brand); color: var(--brand-ink); font-weight: 650; }
.btn.primary:hover:not(:disabled) { background: #67e8f9; border-color: #67e8f9; }
.btn.danger { color: var(--high); border-color: #5b2b2f; }
.btn.ghost { border: 0; background: transparent; color: inherit; }
.btn.sm { padding: 4px 9px; font-size: .84rem; } .btn.xs { padding: 2px 7px; font-size: .76rem; }
.link { background: none; border: 0; color: var(--link); cursor: pointer; padding: 0 6px 0 0; font: inherit; text-decoration: underline; }

/* Estructura */
.shell { background: linear-gradient(90deg, var(--side) 228px, var(--bg) 228px); display: grid; grid-template-columns: 228px 1fr; grid-template-rows: 52px 1fr; min-height: 100vh; }
.topbar { grid-column: 1 / -1; display: flex; align-items: center; gap: 14px; padding: 0 14px; background: rgba(8, 13, 18, .94); backdrop-filter: blur(6px); color: var(--ink2); position: sticky; top: 0; z-index: 20; border-bottom: 1px solid var(--line); }
.brand { color: var(--ink); font-weight: 750; letter-spacing: .14em; display: flex; align-items: center; gap: 9px; font-size: .98rem; }
.brand:hover { text-decoration: none; }
.logo { color: var(--brand); font-size: 1.2rem; text-shadow: 0 0 12px rgba(34, 211, 238, .6); }
.org { background: var(--side2); color: var(--ink2); border-color: var(--line2); max-width: 210px; font-size: .84rem; }
.search { position: relative; flex: 1; max-width: 420px; }
.search input { width: 100%; background: var(--bg2); }
.timesel { display: flex; align-items: center; gap: 4px; color: var(--muted); }
.timesel input { padding: 4px; font-size: .78rem; width: 128px; }
.datastate { color: var(--ok); font-size: .78rem; font-family: var(--mono); display: flex; align-items: center; gap: 6px; }
.datastate::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 8px var(--ok); }
.notif { position: relative; }
.notif .count { background: var(--high); color: #1a0606; font-weight: 700; border-radius: 9px; font-size: .68rem; padding: 0 5px; margin-left: 2px; }
.profile { margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: .84rem; }
.profile .btn { background: transparent; color: var(--ink2); }
.hamb { display: none; background: none; border: 0; color: var(--ink); font-size: 1.3rem; }
.dropdown { position: absolute; top: 38px; left: 0; width: 100%; min-width: 320px; background: var(--panel2); color: var(--ink); border: 1px solid var(--line2); border-radius: 8px; box-shadow: 0 16px 40px rgba(0, 0, 0, .55); padding: 8px; z-index: 50; max-height: 70vh; overflow: auto; }
.dropdown.right { left: auto; right: 0; }
.dropdown h4 { margin: 6px 4px; }
.dropdown button { display: block; width: 100%; text-align: left; background: none; border: 0; padding: 7px 6px; border-radius: 5px; cursor: pointer; font: inherit; color: var(--ink); }
.dropdown button:hover { background: var(--raise); }
.sidebar { background: var(--side); color: var(--ink2); padding: 12px 8px; display: flex; flex-direction: column; gap: 1px; position: sticky; top: 52px; height: calc(100vh - 52px); overflow: auto; border-right: 1px solid var(--line); }
.sidebar a { color: #9fb0bf; padding: 7px 10px; border-radius: 6px; display: flex; gap: 10px; align-items: center; font-size: .88rem; border-left: 2px solid transparent; }
.sidebar a span { width: 18px; text-align: center; opacity: .75; }
.sidebar a:hover { background: var(--side2); text-decoration: none; color: var(--ink); }
.sidebar a.on { background: linear-gradient(90deg, rgba(34, 211, 238, .14), transparent); color: var(--ink); border-left-color: var(--brand); }
.sidebar a.on span { color: var(--brand); opacity: 1; }
.side-sum { margin: 14px 4px 6px; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font-size: .78rem; background: var(--bg2); }
.side-sum div { display: flex; justify-content: space-between; padding: 3px 0; }
.side-sum b { font-family: var(--mono); }
.side-foot { margin-top: auto; font-size: .7rem; color: #5c6f80; padding: 8px 10px; font-family: var(--mono); }
.content { padding: 20px 24px 40px; min-width: 0; }
.page-h { margin-bottom: 16px; }
.crumbs { margin: 0 0 4px; font-size: .8rem; color: var(--muted); }

/* Paneles */
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; margin-bottom: 16px; box-shadow: 0 1px 0 rgba(255, 255, 255, .02) inset; }
.card-h { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; border-bottom: 1px solid var(--line); gap: 10px; flex-wrap: wrap; }
.card-b { padding: 13px 14px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; margin-bottom: 16px; }
.kpi { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; color: var(--ink); display: flex; flex-direction: column; gap: 3px; position: relative; overflow: hidden; }
.kpi::after { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 2px; background: var(--brand); opacity: .55; }
a.kpi:hover { border-color: var(--brand-d); text-decoration: none; }
.kpi span, .kpi .kpi-l { color: var(--muted); font-size: .74rem; text-transform: uppercase; letter-spacing: .06em; }
.kpi b, .kpi .kpi-v { font-size: 1.55rem; font-weight: 600; font-family: var(--mono); font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }
.kpi small { color: var(--muted); font-size: .72rem; font-weight: 400; margin-left: 2px; }
.kpi .kpi-n { text-transform: none; letter-spacing: 0; font-size: .72rem; }
.grid-main { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(300px, 1fr); gap: 16px; }
.grid-2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.grid-map { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 16px; }
.grid-new { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(320px, 1fr); gap: 16px; }
.sim-note { background: rgba(250, 204, 21, .08); border: 1px solid rgba(250, 204, 21, .35); color: #fde68a; border-radius: 8px; padding: 8px 12px; margin: 8px 0 0; font-size: .84rem; }

/* Insignias: texto y símbolo, no solo color */
.badge { display: inline-flex; align-items: center; gap: 3px; font-size: .72rem; font-weight: 600; padding: 2px 7px; border-radius: 4px; background: var(--raise); color: var(--ink2); border: 1px solid var(--line2); white-space: nowrap; letter-spacing: .02em; }
.badge-lv-informativa { background: rgba(96, 165, 250, .12); color: var(--info); border-color: rgba(96, 165, 250, .4); }
.badge-lv-preventiva { background: rgba(245, 158, 11, .12); color: var(--prev); border-color: rgba(245, 158, 11, .45); }
.badge-lv-alta { background: rgba(248, 113, 113, .13); color: var(--high); border-color: rgba(248, 113, 113, .5); }
.badge-lv-critica { background: var(--crit); color: #fff; border-color: var(--crit); box-shadow: 0 0 10px rgba(225, 29, 72, .5); }
.badge-sim { background: rgba(250, 204, 21, .1); color: var(--sim); border: 1px dashed rgba(250, 204, 21, .6); letter-spacing: .08em; }
.badge-rs-ok, .badge-ok, .badge-src-conectada { background: rgba(52, 211, 153, .12); color: var(--ok); border-color: rgba(52, 211, 153, .4); }
.badge-rs-requiere_validacion { background: rgba(245, 158, 11, .12); color: var(--prev); border-color: rgba(245, 158, 11, .4); }
.badge-rs-datos_insuficientes, .badge-pending { background: transparent; color: var(--muted); border: 1px dashed var(--line2); }
.badge-src-desconectada, .badge-src-error { background: rgba(248, 113, 113, .12); color: var(--high); border-color: rgba(248, 113, 113, .45); }
.badge-src-no_configurada, .badge-src-sin_verificar { background: transparent; color: var(--muted); border-style: dashed; }
.badge-st-nueva { color: var(--info); border-color: rgba(96, 165, 250, .4); }
.badge-st-confirmada, .badge-st-asignada { color: var(--high); border-color: rgba(248, 113, 113, .45); }
.badge-st-en_intervencion { color: #c4b5fd; border-color: rgba(196, 181, 253, .45); } .badge-st-resuelta { color: var(--ok); border-color: rgba(52, 211, 153, .4); }
.badge-st-descartada { color: var(--muted); text-decoration: line-through; }
.badge-pl-aprobado, .badge-pl-completado { color: var(--ok); border-color: rgba(52, 211, 153, .4); } .badge-pl-en_ejecucion { color: #c4b5fd; border-color: rgba(196, 181, 253, .45); }
.badge-auto { color: var(--prev); } .badge-base { color: var(--brand); border-color: rgba(34, 211, 238, .4); } .badge-cat { color: #a5b4fc; border-color: rgba(165, 180, 252, .4); }

/* Tablas, listas */
.tbl { width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
.tbl th { text-align: left; font-size: .7rem; text-transform: uppercase; letter-spacing: .07em; color: var(--muted); background: var(--bg2); padding: 8px 10px; border-bottom: 1px solid var(--line); font-weight: 650; }
.tbl td { padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
.tbl tbody tr:hover td { background: rgba(34, 211, 238, .035); }
.tbl.compact td, .tbl.compact th { padding: 5px 8px; }
.tbl tr.muted td { color: var(--muted); } .tbl tr.hl td { background: rgba(34, 211, 238, .06); }
.tbl tr.detail td { background: var(--bg2); }
.plain { list-style: none; padding: 0; margin: 0; } .plain li { padding: 4px 0; }
.dl { display: grid; grid-template-columns: 170px 1fr; gap: 7px 12px; margin: 0; }
.dl dt { color: var(--muted); font-size: .8rem; } .dl dd { margin: 0; }
.prio { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; max-height: 430px; overflow: auto; }
.prio a { display: flex; flex-direction: column; gap: 3px; border: 1px solid var(--line); background: var(--bg2); border-radius: 8px; padding: 9px 10px; color: var(--ink); }
.prio a:hover { border-color: var(--brand-d); text-decoration: none; }
.mini-alert { display: block; padding: 7px 0; border-bottom: 1px solid var(--line); color: var(--ink); }
.timeline { list-style: none; padding: 0; margin: 12px 0; border-left: 1px solid var(--line2); }
.timeline li { display: grid; grid-template-columns: 170px 1fr; gap: 12px; padding: 10px 0 10px 16px; position: relative; border-bottom: 1px solid var(--line); }
.timeline li::before { content: ""; position: absolute; left: -5px; top: 15px; width: 9px; height: 9px; border-radius: 50%; background: var(--brand); box-shadow: 0 0 8px rgba(34, 211, 238, .7); }
.timeline li.invalid::before { background: var(--bg); border: 2px solid var(--high); box-shadow: none; }
.timeline li.superseded { opacity: .5; }
.timeline .t-date { font-size: .84rem; display: flex; flex-direction: column; font-family: var(--mono); } .timeline .t-date small { color: var(--muted); font-family: inherit; }
.timeline .t-body { display: flex; flex-direction: column; gap: 4px; }
.events { list-style: none; padding: 0; margin: 0; } .events li { padding: 7px 0; border-bottom: 1px solid var(--line); }
.catalog details { padding: 10px 14px; } .catalog summary { cursor: pointer; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.catalog dl { margin-top: 10px; }
pre.json { background: var(--bg2); border: 1px solid var(--line); padding: 8px; border-radius: 6px; font-size: .74rem; overflow: auto; max-height: 220px; color: var(--ink2); }

/* Formularios */
.field { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; flex: 1; min-width: 0; }
.field > span { font-size: .76rem; color: var(--ink2); font-weight: 600; }
.field small { color: var(--muted); font-size: .72rem; }
.field input, .field select { width: 100%; }
.chk { display: inline-flex; gap: 6px; align-items: center; font-size: .84rem; cursor: pointer; }
.chk input { accent-color: var(--brand); }
.help { display: inline-flex; width: 16px; height: 16px; border-radius: 50%; background: var(--raise); color: var(--ink2); font-size: .68rem; align-items: center; justify-content: center; cursor: help; margin-left: 4px; border: 1px solid var(--line2); }
.src-pick, .ind-pick { display: flex; gap: 8px; align-items: flex-start; padding: 7px 0; border-bottom: 1px solid var(--line); }
.tools { margin: 8px 0; }
.coords { margin-top: 8px; } .coords summary { cursor: pointer; font-size: .84rem; color: var(--link); }
.notice { display: flex; justify-content: space-between; gap: 10px; padding: 9px 12px; border-radius: 8px; margin-bottom: 12px; font-size: .86rem; }
.notice.ok { background: rgba(52, 211, 153, .1); border: 1px solid rgba(52, 211, 153, .4); }
.notice.err { background: rgba(248, 113, 113, .1); border: 1px solid rgba(248, 113, 113, .45); }
.notice button { background: none; border: 0; cursor: pointer; font-size: 1.1rem; color: inherit; }
.error-box { background: rgba(248, 113, 113, .08); border: 1px solid rgba(248, 113, 113, .45); padding: 10px 12px; border-radius: 8px; margin: 8px 0; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.warn { background: rgba(245, 158, 11, .08); border: 1px solid rgba(245, 158, 11, .4); padding: 8px 12px; border-radius: 8px; font-size: .85rem; }
.warn ul { margin: 4px 0 0; padding-left: 18px; }
.reco { background: rgba(34, 211, 238, .06); border-left: 2px solid var(--brand); padding: 8px 10px; margin-top: 10px; font-size: .86rem; }
.danger-text { color: var(--high); }
.empty { padding: 26px; text-align: center; color: var(--muted); background: var(--bg2); border: 1px dashed var(--line2); border-radius: 10px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
.loading { display: flex; gap: 8px; align-items: center; color: var(--muted); padding: 16px; }
.spinner { width: 14px; height: 14px; border: 2px solid var(--line2); border-top-color: var(--brand); border-radius: 50%; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.tabs { display: flex; gap: 2px; border-bottom: 1px solid var(--line); margin-bottom: 16px; overflow-x: auto; }
.tab { background: none; border: 0; padding: 9px 12px; cursor: pointer; font: inherit; font-size: .88rem; color: var(--muted); border-bottom: 2px solid transparent; white-space: nowrap; }
.tab:hover { color: var(--ink); }
.tab.on { color: var(--ink); border-bottom-color: var(--brand); font-weight: 600; }
.seg { display: inline-flex; border: 1px solid var(--line2); border-radius: 6px; overflow: hidden; }
.seg button { border: 0; background: var(--bg2); color: var(--ink2); padding: 4px 10px; cursor: pointer; font: inherit; font-size: .82rem; }
.seg button + button { border-left: 1px solid var(--line2); }
.seg button.on { background: var(--brand); color: var(--brand-ink); font-weight: 650; }
.sw { display: inline-block; width: 12px; height: 12px; border-radius: 2px; vertical-align: middle; }
progress { width: 70px; vertical-align: middle; accent-color: var(--brand); }

/* Gráficos (Recharts dibuja SVG; el CSS fija los colores del tema) */
.chart { margin-bottom: 6px; }
.recharts-cartesian-grid line { stroke: var(--line) !important; }
.recharts-cartesian-axis-line, .recharts-cartesian-axis-tick-line { stroke: var(--line2) !important; }
.recharts-cartesian-axis-tick-value tspan, .recharts-text { fill: var(--muted); }
.recharts-legend-item-text { color: var(--ink2) !important; }
.recharts-default-tooltip { background: var(--panel2) !important; border: 1px solid var(--line2) !important; border-radius: 6px; font-size: .8rem; }
.recharts-tooltip-label { color: var(--ink) !important; }
.recharts-tooltip-cursor { fill: rgba(34, 211, 238, .06); }
.source-note { margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line2); }
.source-note p { margin: 3px 0; }
.live-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 8px var(--ok); margin-right: 4px; vertical-align: middle; }
.forecast { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
.fc-day { background: var(--bg2); border: 1px solid var(--line); border-radius: 8px; padding: 8px; display: flex; flex-direction: column; gap: 2px; font-size: .8rem; }
.fc-day b { font-family: var(--mono); font-size: .95rem; color: #7dd3fc; }

/* Mapa */
.map-wrap { position: relative; border-radius: 10px; overflow: hidden; border: 1px solid var(--line); background: var(--bg); }
.map { position: absolute; inset: 0; }
.map-fail { padding: 30px; color: var(--high); }
.map-tools { position: absolute; top: 8px; left: 8px; display: flex; gap: 8px; align-items: center; z-index: 2; flex-wrap: wrap; }
.map-tools .chk, .map-tools .btn { background: rgba(14, 22, 30, .88); border: 1px solid var(--line2); padding: 3px 8px; border-radius: 6px; font-size: .76rem; }
.draw-hint { background: rgba(8, 13, 18, .92); border: 1px solid var(--brand-d); color: var(--ink); padding: 5px 8px; border-radius: 6px; font-size: .78rem; display: flex; gap: 6px; align-items: center; }
.map-coords { position: absolute; bottom: 26px; left: 8px; background: rgba(8, 13, 18, .85); color: var(--ink2); font-size: .7rem; padding: 2px 6px; border-radius: 4px; z-index: 2; font-family: var(--mono); }
.map-legend { position: absolute; top: 8px; right: 50px; display: flex; flex-direction: column; gap: 3px; background: rgba(8, 13, 18, .88); border: 1px solid var(--line2); color: var(--ink2); padding: 6px 9px; border-radius: 6px; font-size: .7rem; z-index: 2; }
.map-legend:empty { display: none; }
.map-legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: middle; }
.map-legend i.dot.crit { border-radius: 50%; background: var(--high); }
.maplibregl-popup-content { font-size: .8rem; padding: 6px 10px; background: var(--panel2); color: var(--ink); border: 1px solid var(--line2); }
.maplibregl-popup-tip { border-top-color: var(--panel2) !important; border-bottom-color: var(--panel2) !important; }
.maplibregl-ctrl-group { background: var(--panel2) !important; border: 1px solid var(--line2); }
.maplibregl-ctrl-group button + button { border-top-color: var(--line2) !important; }
.maplibregl-ctrl-group button .maplibregl-ctrl-icon { filter: invert(.85); }
.maplibregl-ctrl-attrib { background: rgba(8, 13, 18, .75) !important; color: var(--muted); }
.maplibregl-ctrl-attrib a { color: var(--ink2) !important; }

/* Comparador de imágenes */
.imgcmp .stack { position: relative; margin-top: 10px; border-radius: 6px; overflow: hidden; }
.imgcmp .stack img { display: block; width: 100%; }
.imgcmp .stack img.top { position: absolute; inset: 0; height: 100%; object-fit: cover; }
.imgcmp .divider { position: absolute; top: 0; bottom: 0; width: 2px; background: var(--brand); box-shadow: 0 0 8px rgba(34, 211, 238, .8); }
.imgcmp .tag { position: absolute; bottom: 6px; background: rgba(8, 13, 18, .85); color: var(--ink); font-size: .7rem; padding: 2px 6px; border-radius: 4px; font-family: var(--mono); }
.imgcmp .tag.l { left: 6px; } .imgcmp .tag.r { right: 6px; }
.imgcmp .side { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }
.imgcmp figure { margin: 0; } .imgcmp figure img { width: 100%; border-radius: 6px; } .imgcmp figcaption { font-size: .76rem; color: var(--muted); }

/* Ingreso */
.login { min-height: 100vh; display: grid; place-items: center; background:
  radial-gradient(ellipse at 30% 20%, rgba(34, 211, 238, .12), transparent 55%),
  radial-gradient(ellipse at 80% 90%, rgba(14, 116, 144, .25), transparent 50%), var(--bg); }
.login-card { width: 390px; padding: 26px; display: flex; flex-direction: column; gap: 6px; background: var(--panel); border: 1px solid var(--line2); border-radius: 12px; box-shadow: 0 24px 60px rgba(0, 0, 0, .5); }
.login-card h1 { display: flex; gap: 9px; align-items: center; letter-spacing: .12em; }

@media (max-width: 1100px) {
  .grid-main, .grid-2, .grid-map, .grid-new, .grid-3 { grid-template-columns: 1fr; }
  .timesel, .datastate { display: none; }
  .forecast { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .shell { grid-template-columns: 1fr; background: var(--bg); }
  .sidebar { position: fixed; left: 0; top: 52px; width: 240px; transform: translateX(-100%); transition: transform .2s; z-index: 30; }
  .menu-open .sidebar { transform: none; box-shadow: 12px 0 30px rgba(0, 0, 0, .5); }
  .hamb { display: block; }
  .org, .profile span { display: none; }
  .content { padding: 14px; }
  .timeline li { grid-template-columns: 1fr; }
  .dl { grid-template-columns: 1fr; }
  .tbl { display: block; overflow-x: auto; }
  .forecast { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

/* Captura en campo (móvil) */
.cap { max-width: 560px; margin: 0 auto; padding: 0 14px 40px; }
.cap-h { display: flex; justify-content: space-between; align-items: center; padding: 12px 0; gap: 8px; flex-wrap: wrap; }
.cap-brand { font-weight: 750; letter-spacing: .14em; color: var(--ink); }
.net { font-size: .78rem; padding: 3px 9px; border-radius: 12px; font-weight: 600; }
.net.on { background: rgba(52, 211, 153, .12); color: var(--ok); } .net.off { background: rgba(245, 158, 11, .12); color: var(--prev); border: 1px dashed rgba(245, 158, 11, .5); }
.cap h1 { font-size: 1.3rem; margin: 4px 0 12px; }
.cap h2 { font-size: 1rem; margin: 18px 0 8px; }
.cap select, .cap textarea { width: 100%; font-size: 1rem; }
.cap-photo { display: grid; place-items: center; min-height: 180px; border: 2px dashed var(--line2); border-radius: 12px; background: var(--panel); cursor: pointer; overflow: hidden; margin: 6px 0; font-size: 1.15rem; color: var(--ink2); }
.cap-photo input { position: absolute; width: 1px; height: 1px; opacity: 0; }
.cap-photo img { width: 100%; max-height: 320px; object-fit: contain; }
.gps { padding: 9px 12px; border-radius: 8px; background: rgba(245, 158, 11, .1); border: 1px solid rgba(245, 158, 11, .35); margin: 8px 0 12px; font-size: .88rem; }
.gps.ok { background: rgba(52, 211, 153, .1); border-color: rgba(52, 211, 153, .4); }
.btn.big { width: 100%; justify-content: center; padding: 13px; font-size: 1.05rem; }
.mono { font-family: var(--mono); word-break: break-all; }
.cap-honest { margin: 14px 0; background: rgba(34, 211, 238, .06); border-left: 2px solid var(--brand); padding: 9px 11px; font-size: .83rem; }
.cap-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
.cap-list li { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; display: flex; flex-direction: column; gap: 3px; }
.cap-list li.pendiente { border-left: 3px solid var(--prev); } .cap-list li.enviada { border-left: 3px solid var(--ok); } .cap-list li.error { border-left: 3px solid var(--high); }
.badge-int-ok { color: var(--ok); border-color: rgba(52, 211, 153, .4); } .badge-int-bad { color: var(--high); border-color: rgba(248, 113, 113, .45); }

```

### `frontend/verificador/style.css`

```css
:root { --ink: #142430; --muted: #5b6b76; --line: #d9e1e6; --brand: #1f6f8b; --ok: #067647; --okbg: #e6f6ee; --bad: #b42318; --badbg: #fdecea; --na: #57636c; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; color: var(--ink); background: #f3f6f8; }
* { box-sizing: border-box; }
body { margin: 0; line-height: 1.5; }
header { background: #102a38; color: #e6eef2; padding: 28px 20px 24px; }
header > * { max-width: 920px; margin-left: auto; margin-right: auto; }
.brand { margin: 0 auto 4px; letter-spacing: .1em; font-weight: 700; color: #6cc3df; }
h1 { margin: 0 auto 8px; font-size: 1.6rem; }
.lead { margin-top: 0; color: #c9d9e1; }
main { max-width: 920px; margin: 0 auto; padding: 20px; }
.card { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 18px; margin-bottom: 18px; }
.card h2 { margin-top: 0; font-size: 1.1rem; }
.drop { display: block; border: 2px dashed #9fb7c2; border-radius: 10px; padding: 22px; text-align: center; cursor: pointer; color: var(--muted); }
.drop.over { background: #e0f2f7; border-color: var(--brand); }
.drop input { display: block; margin: 0 auto 8px; }
#pending p { margin: 6px 0; }
.fp { display: block; margin: 12px 0; font-size: .9rem; color: var(--muted); }
.fp input { display: block; width: 100%; padding: 8px; font: inherit; font-family: ui-monospace, monospace; margin-top: 4px; border: 1px solid #c3ced5; border-radius: 6px; }
.row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
button { font: inherit; padding: 9px 16px; border-radius: 6px; border: 1px solid #c3ced5; background: #fff; cursor: pointer; }
button.primary { background: var(--brand); color: #fff; border-color: var(--brand); font-weight: 600; }
button:disabled { opacity: .5; cursor: not-allowed; }
button.link { border: 0; color: var(--brand); text-decoration: underline; }
.verdict { border-radius: 10px; padding: 16px 18px; margin-bottom: 14px; }
.verdict h2 { margin: 0 0 4px; font-size: 1.2rem; }
.verdict p { margin: 0; }
.verdict.ok { background: var(--okbg); border: 1px solid #a6e1c3; color: #054f31; }
.verdict.bad { background: var(--badbg); border: 1px solid #f6b3ad; color: #7a1a12; }
.items, .limits { padding: 0; list-style: none; }
.it { display: flex; gap: 10px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; margin-bottom: 8px; background: #fff; }
.it .ic { font-weight: 700; width: 20px; flex: none; }
.it.ok .ic { color: var(--ok); } .it.bad .ic { color: var(--bad); } .it.na .ic { color: var(--na); }
.it.bad { border-color: #f6b3ad; }
.sub { font-size: .86rem; color: var(--muted); margin-top: 2px; }
.bad-t { color: var(--bad); }
.limits li { padding: 6px 0 6px 22px; position: relative; }
.limits li::before { content: "—"; position: absolute; left: 0; color: var(--muted); }
table { width: 100%; border-collapse: collapse; background: #fff; font-size: .86rem; }
th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid #edf1f3; vertical-align: top; }
th { background: #f6f8f9; font-size: .75rem; text-transform: uppercase; letter-spacing: .03em; }
tr.old td { color: var(--muted); }
.sim { background: #fff1c2; color: #7a4d00; border: 1px dashed #c48a00; font-size: .7rem; padding: 0 4px; border-radius: 4px; }
code { font-family: ui-monospace, monospace; font-size: .85em; background: #eef2f4; padding: 1px 4px; border-radius: 3px; word-break: break-all; }
#result { overflow-x: auto; }
@media (max-width: 600px) { h1 { font-size: 1.3rem; } th:nth-child(2), td:nth-child(2) { display: none; } }

```

