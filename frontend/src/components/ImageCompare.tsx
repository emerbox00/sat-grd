import { useEffect, useState } from "react";
import { evidenceUrl } from "../api";

/** Comparador antes/después: cortina deslizante o superposición con transparencia. */
export default function ImageCompare({ a, b, labelA, labelB }: { a: string; b: string; labelA: string; labelB: string }) {
  const [ua, setUa] = useState<string | null>(null);
  const [ub, setUb] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [mode, setMode] = useState<"swipe" | "opacity" | "side">("swipe");
  const [pos, setPos] = useState(50);
  useEffect(() => {
    setErr(null);
    Promise.all([evidenceUrl(a), evidenceUrl(b)]).then(([x, y]) => { setUa(x); setUb(y); }).catch((e) => setErr(e.message));
  }, [a, b]);
  if (err) return <div className="error-box">No se pudieron cargar las imágenes: {err}</div>;
  if (!ua || !ub) return <div className="loading"><span className="spinner" />Cargando imágenes…</div>;
  return <div className="imgcmp">
    <div className="row gap wrap">
      <div className="seg" role="radiogroup" aria-label="Modo de comparación">
        {(["swipe", "opacity", "side"] as const).map((m) => <button key={m} role="radio" aria-checked={mode === m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}>
          {m === "swipe" ? "Cortina" : m === "opacity" ? "Transparencia" : "Lado a lado"}</button>)}
      </div>
      {mode !== "side" && <label className="row gap small">{mode === "swipe" ? "Posición" : "Opacidad de «después»"}
        <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(+e.target.value)} aria-label="Control de comparación" /> {pos}%</label>}
    </div>
    {mode === "side" ? <div className="side">
      <figure><img src={ua} alt={`Antes: ${labelA}`} /><figcaption>Antes · {labelA}</figcaption></figure>
      <figure><img src={ub} alt={`Después: ${labelB}`} /><figcaption>Después · {labelB}</figcaption></figure>
    </div> : <div className="stack">
      <img src={ua} alt={`Antes: ${labelA}`} />
      <img src={ub} alt={`Después: ${labelB}`} className="top"
        style={mode === "swipe" ? { clipPath: `inset(0 0 0 ${pos}%)` } : { opacity: pos / 100 }} />
      {mode === "swipe" && <div className="divider" style={{ left: `${pos}%` }} />}
      <span className="tag l">Antes · {labelA}</span><span className="tag r">Después · {labelB}</span>
    </div>}
    <p className="muted small">La comparación visual no corrige diferencias de iluminación, nubes, marea, resolución ni geometría de adquisición.</p>
  </div>;
}
