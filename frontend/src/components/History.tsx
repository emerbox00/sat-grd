import { L, LOC, lang } from "../i18n";
import { InfoTip } from "./ui";
import { History as HistoryIcon, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Area } from "../types";
import { DomainBadges } from "../domains";

interface Job { id: string; estado: "en_cola" | "en_curso" | "terminado" | "fallido"; avance: number; total: number; mensaje: string | null;
  analisis: string[]; desde_anio: number; resumen: Record<string, number> | null; creado: string; terminado: string | null }
interface State { max_km2: number; km2: number; trabajos: Job[]; factores?: Record<string, { nombre: string; dominios: string[] }>;
  factores_sugeridos?: string[]; imagenes_sugeridas?: string[]; firms?: boolean }

/** Término del glosario que explica cada opción con una «i». */
const TERM: Record<string, string> = { verdor: "ndvi", radar: "sentinel" };

const OPTIONS: { id: string; label: string; hint: string; domains: string[] }[] = [
  { id: "verdor", label: L("Verdor", "Greenness"), hint: L("cuánta vegetación hay y si crece o se seca", "how much vegetation there is and whether it grows or dries out"), domains: ["agricultura", "riesgos", "geodinamica", "urbano", "infraestructura"] },
  { id: "orilla", label: L("Orillas y erosión costera", "Shorelines and coastal erosion"), hint: L("dónde está la línea entre el agua y la tierra", "where the line between water and land is"), domains: ["hidrologia"] },
  { id: "suelo", label: L("Suelo desnudo y erosión", "Bare soil and erosion"), hint: L("terreno sin cubierta: deslaves, quemas, cosechas, obras", "uncovered ground: landslides, burns, harvests, works"), domains: ["geodinamica", "riesgos", "agricultura", "infraestructura"] },
  { id: "agua", label: L("Agua", "Water"), hint: L("cuánta superficie cubre el agua: ciénagas, embalses, inundaciones", "how much surface the water covers: wetlands, reservoirs, floods"), domains: ["hidrologia", "riesgos"] },
  { id: "radar", label: L("Agua con radar", "Water with radar"), hint: L("inundaciones aunque esté nublado (Sentinel-1); mejor en tierra que en mar abierto", "floods even when cloudy (Sentinel-1); better on land than on open sea"), domains: ["hidrologia", "riesgos"] },
  { id: "quemado", label: L("Área quemada", "Burned area"), hint: L("incendios y quemas entre una imagen y la siguiente", "fires and burns between one image and the next"), domains: ["riesgos", "agricultura"] },
  { id: "construido", label: L("Superficie construida", "Built-up area"), hint: L("crecimiento de techos y pavimento, una cifra por año", "growth of roofs and pavement, one figure per year"), domains: ["urbano"] },
];
/** Registros largos del pasado (no son imágenes): explicación de cada uno. */
const FACTOR_TEXT: Record<string, [string, string]> = {
  lluvias: [L("Lluvias extremas", "Extreme rain"), L("aguaceros de 3 días y meses muy lluviosos desde 1980 (Open-Meteo)", "3-day downpours and very wet months since 1980 (Open-Meteo)")],
  rachas_secas: [L("Rachas secas largas", "Long dry spells"), L("semanas seguidas sin lluvia desde 1980", "weeks in a row without rain since 1980")],
  sequias: [L("Sequías", "Droughts"), L("meses en que faltó agua para la época: lluvia menos evaporación de 90 días", "months short of water for the season: 90-day rain minus evaporation")],
  calor: [L("Calor extremo", "Extreme heat"), L("olas de calor de 3 días o más y cuánto sube la temperatura por década", "heatwaves of 3 days or more and how much temperature rises per decade")],
  vientos: [L("Vientos fuertes", "Strong winds"), L("días con las ráfagas más fuertes desde 1980", "days with the strongest gusts since 1980")],
  crecientes: [L("Crecientes del río", "River floods"), L("cada vez que el río superó la crecida de 2 años desde 1984 (GloFAS)", "every time the river exceeded its 2-year flood since 1984 (GloFAS)")],
  oleaje: [L("Oleaje alto y mar de leva", "High waves and swell"), L("episodios de olas altas desde 1980; solo cerca del mar", "high-wave episodes since 1980; only near the sea")],
  sismos: [L("Sismos cercanos", "Nearby earthquakes"), L("magnitud 4,5 o más a 150 km o menos desde 1980 (USGS)", "magnitude 4.5 or more within 150 km since 1980 (USGS)")],
  enso: [L("El Niño y La Niña", "El Niño and La Niña"), L("fases del Pacífico desde 1980 y si aquí traen más aguaceros (NOAA)", "Pacific phases since 1980 and whether they bring more downpours here (NOAA)")],
  focos: [L("Focos de calor del último año", "Hotspots in the last year"), L("fuegos y quemas a 2 km o menos en los últimos 12 meses (NASA FIRMS)", "fires and burns within 2 km in the last 12 months (NASA FIRMS)")],
  cicatrices: [L("Cicatrices de deslizamiento o quema", "Landslide or burn scars"), L("saltos bruscos de suelo desnudo con caída del verdor en las imágenes; pide verdor y suelo", "sudden jumps of bare soil with greenness loss in the images; needs greenness and bare soil")],
};
const IMAGE_DEFAULT: Record<string, string[]> = { agricultura: ["verdor", "suelo"], hidrologia: ["agua", "orilla", "radar"], riesgos: ["verdor", "suelo", "quemado"],
  urbano: ["construido", "verdor"], geodinamica: ["verdor", "suelo"], infraestructura: ["suelo", "verdor"], otro: ["verdor", "agua", "suelo"] };

/** Los mensajes del trabajo vienen del servidor en español; en inglés se traducen los conocidos. */
function msg(m: string | null): string {
  if (!m || lang !== "en") return m ?? "";
  const rules: [RegExp, string][] = [
    [/^En cola$/, "Queued"], [/^Buscando escenas Sentinel-2…$/, "Searching Sentinel-2 scenes…"],
    [/^(\d+) meses con escena disponible$/, "$1 months with an available scene"],
    [/^(\d+) meses con escena óptica y (\d+) con radar$/, "$1 months with an optical scene and $2 with radar"],
    [/^(\d+) meses con escena óptica$/, "$1 months with an optical scene"],
    [/^Radar (\d+) de (\d+) · (.+)$/, "Radar $1 of $2 · $3"],
    [/^Escena (\d+) de (\d+) · (.+)$/, "Scene $1 of $2 · $3"],
    [/^Listo: (\d+) meses revisados · (\d+) sin dato utilizable$/, "Done: $1 months checked · $2 without usable data"],
    [/^Interrumpido por un reinicio del servidor; puede pedirlo de nuevo$/, "Interrupted by a server restart; you can request it again"],
    [/^El área o el usuario ya no existen$/, "The area or the user no longer exists"],
    [/^(\d+) registros del pasado por consultar$/, "$1 past records to query"],
    [/^Registro (\d+) de (\d+) · (.+)$/, "Record $1 of $2 · $3"],
    [/^Listo: (.+)$/, "Done: $1"],
  ];
  for (const [re, en] of rules) if (re.test(m)) return m.replace(re, en);
  return m;
}
const THIS_YEAR = new Date().getFullYear();
const running = (j?: Job) => j && (j.estado === "en_cola" || j.estado === "en_curso");

/** Tarjeta para pedir el análisis del pasado con Sentinel-2 y seguir su avance. */
export default function HistoryCard({ a, onDone, compact = false }: { a: Area; onDone: () => void; compact?: boolean }) {
  const [st, setSt] = useState<State | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState(!compact);
  const [year, setYear] = useState(THIS_YEAR - 5);
  const [sel, setSel] = useState<string[] | null>(null);  // se arma con lo sugerido para el dominio al cargar
  const [sending, setSending] = useState(false);
  const wasRunning = useRef(false);

  const load = () => api.get<State>(`/areas/${a.id}/historico`).then((x) => {
    setSt(x);
    setSel((cur) => cur ?? [...(x.imagenes_sugeridas?.length ? x.imagenes_sugeridas : IMAGE_DEFAULT[a.domain] ?? IMAGE_DEFAULT.otro), ...(x.factores_sugeridos ?? []).filter((k) => k !== "focos" || x.firms)]);
  }).catch((e) => setErr(String(e.message ?? e)));
  useEffect(() => { load(); }, [a.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const last = st?.trabajos[0];
  useEffect(() => {
    if (running(last)) { wasRunning.current = true; const id = setTimeout(load, 4000); return () => clearTimeout(id); }
    if (wasRunning.current && last?.estado === "terminado") { wasRunning.current = false; onDone(); }
  }, [st]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    setSending(true); setErr(null);
    const send = (sel ?? []).filter((k) => !tooBig || !OPTIONS.some((o) => o.id === k));
    try { await api.post(`/areas/${a.id}/historico`, { desde_anio: year, analisis: send }); wasRunning.current = true; await load(); setOpen(false); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    finally { setSending(false); }
  };
  const tooBig = st ? st.km2 > st.max_km2 : false;
  const months = (THIS_YEAR - year) * 12 + new Date().getMonth() + 1;

  return <section className="hist">
    <header>
      <HistoryIcon size={16} aria-hidden />
      <div><b>{L("Analizar el pasado", "Analyze the past")}</b><span className="muted"> · {L("imágenes Sentinel-2 y Sentinel-1 desde 2018 y registros de lluvia, ríos, mar, sismos y fuego de las últimas décadas", "Sentinel-2 and Sentinel-1 images since 2018 and records of rain, rivers, sea, earthquakes and fire over recent decades")}</span></div>
      {!running(last) && compact && <button className="btn" onClick={() => setOpen(!open)}>{open ? L("Cerrar", "Close") : L("Pedir análisis", "Request analysis")}</button>}
    </header>

    {running(last) && <div className="hist-run" role="status">
      <Loader2 size={15} className="spin" aria-hidden />
      <div><b>{last!.estado === "en_cola" ? L("En cola", "Queued") : msg(last!.mensaje)}</b>
        {last!.total > 0 && <div className="hist-bar"><i style={{ width: `${(100 * last!.avance) / last!.total}%` }} /></div>}
        <small className="muted">{L("Puede seguir usando la plataforma; los resultados aparecen en la línea de tiempo al terminar.", "You can keep using the platform; the results appear in the timeline when it finishes.")}</small></div>
    </div>}

    {!running(last) && last && <p className={`hist-last ${last.estado === "fallido" ? "bad" : ""}`}>
      {last.estado === "terminado" ? L(`Último análisis (desde ${last.desde_anio}): ${last.mensaje}`, `Latest analysis (since ${last.desde_anio}): ${msg(last.mensaje)}`) : L(`El último análisis no terminó: ${last.mensaje}`, `The latest analysis did not finish: ${msg(last.mensaje)}`)}
    </p>}

    {open && !running(last) && st && <div className="hist-form">
      {tooBig && <p className="hist-last bad">{L(`Esta área ocupa ${st.km2.toLocaleString(LOC)} km² contando el rectángulo que la contiene. Las imágenes admiten hasta ${st.max_km2} km²: dibuje un área más ajustada o divídala. Los registros del pasado sí se pueden pedir.`, `This area covers ${st.km2.toLocaleString(LOC)} km² counting its bounding rectangle. Images accept up to ${st.max_km2} km²: draw a tighter area or split it. Past records can still be requested.`)}</p>}
        <label className="hist-year">{L("Imágenes desde el año", "Images from year")}
          <select value={year} onChange={(e) => setYear(Number(e.target.value))} disabled={tooBig}>
            {Array.from({ length: THIS_YEAR - 2017 }, (_, i) => 2018 + i).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <small className="muted">{L(`hasta hoy · unos ${months} meses`, `to today · about ${months} months`)}</small>
        </label>
        <p className="hist-legend small muted">{L("Los íconos muestran a qué dominios sirve cada opción. Vienen marcadas las que corresponden a este dominio:", "Icons show which domains each option serves. Those for this domain come ticked:")} <DomainBadges domains={[a.domain]} size={13} /></p>
        <fieldset className="hist-opts"><legend>{L("En las imágenes de satélite", "In satellite images")}</legend>
          {OPTIONS.map((o) => <label key={o.id} className={tooBig ? "off" : ""}>
            <input type="checkbox" disabled={tooBig} checked={!!sel?.includes(o.id)} onChange={(e) => setSel(e.target.checked ? [...(sel ?? []), o.id] : (sel ?? []).filter((x) => x !== o.id))} />
            <span><b>{o.label}{TERM[o.id] && <InfoTip term={TERM[o.id]} />}<DomainBadges domains={o.domains} /></b><small>{o.hint}</small></span>
          </label>)}
        </fieldset>
        {st.factores && <fieldset className="hist-opts"><legend>{L("En registros de las últimas décadas", "In records of recent decades")}</legend>
          {Object.entries(st.factores).map(([k, f]) => {
            const noKey = k === "focos" && !st.firms;
            return <label key={k} className={noKey ? "off" : ""}>
              <input type="checkbox" disabled={noKey} checked={!!sel?.includes(k)} onChange={(e) => setSel(e.target.checked ? [...(sel ?? []), k] : (sel ?? []).filter((x) => x !== k))} />
              <span><b>{FACTOR_TEXT[k]?.[0] ?? f.nombre}<DomainBadges domains={f.dominios} /></b>
                <small>{FACTOR_TEXT[k]?.[1]}{noKey && L(" · falta configurar la clave gratuita FIRMS_MAP_KEY en el servidor", " · the free FIRMS_MAP_KEY must be set on the server")}</small></span>
            </label>;
          })}
        </fieldset>}
        <p className="muted small">{L("De las imágenes se toma la menos nublada de cada mes; los meses tapados por nubes quedan vacíos, no se rellenan. Los registros marcan los episodios fuera de lo común en ese mismo lugar y aparecen como eventos en la línea de tiempo y en el informe. Puede tardar entre 2 y 15 minutos.", "From the images, the least cloudy one of each month is used; months covered by clouds stay empty, they are not filled in. The records mark unusual episodes at that same place and appear as events in the timeline and the report. It can take 2 to 15 minutes.")}</p>
        <button className="btn primary" disabled={!(sel ?? []).filter((k) => !tooBig || !OPTIONS.some((o) => o.id === k)).length || sending} onClick={submit}>{sending ? L("Enviando…", "Sending…") : L("Analizar", "Analyze")}</button>
    </div>}
    {err && <p className="hist-last bad" role="alert">{err}</p>}
  </section>;
}
