import { History as HistoryIcon, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Area } from "../types";

interface Job { id: string; estado: "en_cola" | "en_curso" | "terminado" | "fallido"; avance: number; total: number; mensaje: string | null;
  analisis: string[]; desde_anio: number; resumen: Record<string, number> | null; creado: string; terminado: string | null }
interface State { max_km2: number; km2: number; trabajos: Job[] }

const OPTIONS: { id: string; label: string; hint: string }[] = [
  { id: "verdor", label: "Verdor", hint: "cuánta vegetación hay y si crece o se seca" },
  { id: "orilla", label: "Orillas y erosión costera", hint: "dónde está la línea entre el agua y la tierra" },
  { id: "suelo", label: "Suelo desnudo y erosión", hint: "terreno sin cubierta: deslaves, quemas, cosechas, obras" },
  { id: "agua", label: "Agua", hint: "cuánta superficie cubre el agua: ciénagas, embalses, inundaciones" },
];
const THIS_YEAR = new Date().getFullYear();
const running = (j?: Job) => j && (j.estado === "en_cola" || j.estado === "en_curso");

/** Tarjeta para pedir el análisis del pasado con Sentinel-2 y seguir su avance. */
export default function HistoryCard({ a, onDone, compact = false }: { a: Area; onDone: () => void; compact?: boolean }) {
  const [st, setSt] = useState<State | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState(!compact);
  const [year, setYear] = useState(THIS_YEAR - 5);
  const [sel, setSel] = useState<string[]>(["verdor", "orilla", "suelo", "agua"]);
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
      <div><b>Analizar el pasado</b><span className="muted"> · imágenes Sentinel-2 desde 2017, una por mes</span></div>
      {!running(last) && compact && <button className="btn" onClick={() => setOpen(!open)}>{open ? "Cerrar" : "Pedir análisis"}</button>}
    </header>

    {running(last) && <div className="hist-run" role="status">
      <Loader2 size={15} className="spin" aria-hidden />
      <div><b>{last!.estado === "en_cola" ? "En cola" : last!.mensaje}</b>
        {last!.total > 0 && <div className="hist-bar"><i style={{ width: `${(100 * last!.avance) / last!.total}%` }} /></div>}
        <small className="muted">Puede seguir usando la plataforma; los resultados aparecen en la línea de tiempo al terminar.</small></div>
    </div>}

    {!running(last) && last && <p className={`hist-last ${last.estado === "fallido" ? "bad" : ""}`}>
      {last.estado === "terminado" ? `Último análisis (desde ${last.desde_anio}): ${last.mensaje}` : `El último análisis no terminó: ${last.mensaje}`}
    </p>}

    {open && !running(last) && st && <div className="hist-form">
      {tooBig ? <p className="hist-last bad">Esta área ocupa {st.km2.toLocaleString("es")} km² contando el rectángulo que la contiene. El análisis del pasado admite hasta {st.max_km2} km²: dibuje un área más ajustada o divídala.</p> : <>
        <label className="hist-year">Desde el año
          <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {Array.from({ length: THIS_YEAR - 2016 }, (_, i) => 2017 + i).map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <small className="muted">hasta hoy · unos {months} meses</small>
        </label>
        <fieldset className="hist-opts"><legend>Qué buscar</legend>
          {OPTIONS.map((o) => <label key={o.id}>
            <input type="checkbox" checked={sel.includes(o.id)} onChange={(e) => setSel(e.target.checked ? [...sel, o.id] : sel.filter((x) => x !== o.id))} />
            <span><b>{o.label}</b><small>{o.hint}</small></span>
          </label>)}
        </fieldset>
        <p className="muted small">Se toma la imagen menos nublada de cada mes. Los meses en que las nubes tapan el área quedan vacíos; no se rellenan. Puede tardar entre 2 y 15 minutos.</p>
        <button className="btn primary" disabled={!sel.length || sending} onClick={submit}>{sending ? "Enviando…" : "Analizar"}</button>
      </>}
    </div>}
    {err && <p className="hist-last bad" role="alert">{err}</p>}
  </section>;
}
