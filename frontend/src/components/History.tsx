import { L, LOC, lang } from "../i18n";
import { HelpLink, InfoTip } from "./ui";
import { History as HistoryIcon, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Area } from "../types";

interface Job { id: string; estado: "en_cola" | "en_curso" | "terminado" | "fallido"; avance: number; total: number; mensaje: string | null;
  analisis: string[]; desde_anio: number; resumen: Record<string, number> | null; creado: string; terminado: string | null }
interface State { max_km2: number; km2: number; trabajos: Job[] }

/** Término del glosario que explica cada opción con una «i». */
const TERM: Record<string, string> = { verdor: "ndvi", radar: "sentinel" };

const OPTIONS: { id: string; label: string; hint: string }[] = [
  { id: "verdor", label: L("Verdor", "Greenness"), hint: L("cuánta vegetación hay y si crece o se seca", "how much vegetation there is and whether it grows or dries out") },
  { id: "orilla", label: L("Orillas y erosión costera", "Shorelines and coastal erosion"), hint: L("dónde está la línea entre el agua y la tierra", "where the line between water and land is") },
  { id: "suelo", label: L("Suelo desnudo y erosión", "Bare soil and erosion"), hint: L("terreno sin cubierta: deslaves, quemas, cosechas, obras", "uncovered ground: landslides, burns, harvests, works") },
  { id: "agua", label: L("Agua", "Water"), hint: L("cuánta superficie cubre el agua: ciénagas, embalses, inundaciones", "how much surface the water covers: wetlands, reservoirs, floods") },
  { id: "radar", label: L("Agua con radar", "Water with radar"), hint: L("inundaciones aunque esté nublado (Sentinel-1); mejor en tierra que en mar abierto", "floods even when cloudy (Sentinel-1); better on land than on open sea") },
  { id: "quemado", label: L("Área quemada", "Burned area"), hint: L("incendios y quemas entre una imagen y la siguiente", "fires and burns between one image and the next") },
  { id: "construido", label: L("Superficie construida", "Built-up area"), hint: L("crecimiento de techos y pavimento, una cifra por año", "growth of roofs and pavement, one figure per year") },
];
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
  const [sel, setSel] = useState<string[]>(["verdor", "orilla", "suelo", "agua"]);  // las nuevas se eligen a mano
  const [sending, setSending] = useState(false);
  const wasRunning = useRef(false);

  const load = () => api.get<State>(`/areas/${a.id}/historico`).then(setSt).catch((e) => setErr(String(e.message ?? e)));
  useEffect(() => { load(); }, [a.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const last = st?.trabajos[0];
  useEffect(() => {
    if (running(last)) { wasRunning.current = true; const id = setTimeout(load, 4000); return () => clearTimeout(id); }
    if (wasRunning.current && last?.estado === "terminado") { wasRunning.current = false; onDone(); }
  }, [st]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    setSending(true); setErr(null);
    try { await api.post(`/areas/${a.id}/historico`, { desde_anio: year, analisis: sel }); wasRunning.current = true; await load(); setOpen(false); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    finally { setSending(false); }
  };
  const tooBig = st ? st.km2 > st.max_km2 : false;
  const months = (THIS_YEAR - year) * 12 + new Date().getMonth() + 1;

  return <section className="hist">
    <header>
      <HistoryIcon size={16} aria-hidden />
      <div><b>{L("Analizar el pasado", "Analyze the past")}</b><HelpLink to="pasado" label={L("analizar el pasado", "analyse the past")} /><span className="muted"> · {L("imágenes Sentinel-2 y Sentinel-1 desde 2018, una por mes", "Sentinel-2 and Sentinel-1 images since 2018, one per month")}</span></div>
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
      {tooBig ? <p className="hist-last bad">{L(`Esta área ocupa ${st.km2.toLocaleString(LOC)} km² contando el rectángulo que la contiene. El análisis del pasado admite hasta ${st.max_km2} km²: dibuje un área más ajustada o divídala.`, `This area covers ${st.km2.toLocaleString(LOC)} km² counting its bounding rectangle. The past analysis accepts up to ${st.max_km2} km²: draw a tighter area or split it.`)}</p> : <>
        <label className="hist-year">{L("Desde el año", "From year")}
          <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {Array.from({ length: THIS_YEAR - 2017 }, (_, i) => 2018 + i).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <small className="muted">{L(`hasta hoy · unos ${months} meses`, `to today · about ${months} months`)}</small>
        </label>
        <fieldset className="hist-opts"><legend>{L("Qué buscar", "What to look for")}</legend>
          {OPTIONS.map((o) => <label key={o.id}>
            <input type="checkbox" checked={sel.includes(o.id)} onChange={(e) => setSel(e.target.checked ? [...sel, o.id] : sel.filter((x) => x !== o.id))} />
            <span><b>{o.label}{TERM[o.id] && <InfoTip term={TERM[o.id]} />}</b><small>{o.hint}</small></span>
          </label>)}
        </fieldset>
        <p className="muted small">{L("Se toma la imagen menos nublada de cada mes. Los meses en que las nubes tapan el área quedan vacíos; no se rellenan. Puede tardar entre 2 y 15 minutos.", "The least cloudy image of each month is used. Months when clouds cover the area stay empty; they are not filled in. It can take 2 to 15 minutes.")}</p>
        <button className="btn primary" disabled={!sel.length || sending} onClick={submit}>{sending ? L("Enviando…", "Sending…") : L("Analizar", "Analyze")}</button>
      </>}
    </div>}
    {err && <p className="hist-last bad" role="alert">{err}</p>}
  </section>;
}
