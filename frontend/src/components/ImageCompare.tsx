import { L } from "../i18n";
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
  if (err) return <div className="error-box">{L("No se pudieron cargar las imágenes", "Could not load the images")}: {err}</div>;
  if (!ua || !ub) return <div className="loading"><span className="spinner" />{L("Cargando imágenes…", "Loading images…")}</div>;
  return <div className="imgcmp">
    <div className="row gap wrap">
      <div className="seg" role="radiogroup" aria-label={L("Modo de comparación", "Comparison mode")}>
        {(["swipe", "opacity", "side"] as const).map((m) => <button key={m} role="radio" aria-checked={mode === m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}>
          {m === "swipe" ? L("Cortina", "Swipe") : m === "opacity" ? L("Transparencia", "Opacity") : L("Lado a lado", "Side by side")}</button>)}
      </div>
      {mode !== "side" && <label className="row gap small">{mode === "swipe" ? L("Posición", "Position") : L("Opacidad de «después»", "“After” opacity")}
        <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(+e.target.value)} aria-label={L("Control de comparación", "Comparison control")} /> {pos}%</label>}
    </div>
    {mode === "side" ? <div className="side">
      <figure><img src={ua} alt={`${L("Antes", "Before")}: ${labelA}`} /><figcaption>{L("Antes", "Before")} · {labelA}</figcaption></figure>
      <figure><img src={ub} alt={`${L("Después", "After")}: ${labelB}`} /><figcaption>{L("Después", "After")} · {labelB}</figcaption></figure>
    </div> : <div className="stack">
      <img src={ua} alt={`${L("Antes", "Before")}: ${labelA}`} />
      <img src={ub} alt={`${L("Después", "After")}: ${labelB}`} className="top"
        style={mode === "swipe" ? { clipPath: `inset(0 0 0 ${pos}%)` } : { opacity: pos / 100 }} />
      {mode === "swipe" && <div className="divider" style={{ left: `${pos}%` }} />}
      <span className="tag l">{L("Antes", "Before")} · {labelA}</span><span className="tag r">{L("Después", "After")} · {labelB}</span>
    </div>}
    <p className="muted small">{L("La comparación visual no corrige diferencias de iluminación, nubes, marea, resolución ni geometría de adquisición.", "The visual comparison does not correct differences in lighting, clouds, tide, resolution or acquisition geometry.")}</p>
  </div>;
}
