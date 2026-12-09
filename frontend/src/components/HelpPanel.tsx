import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CircleHelp, X } from "lucide-react";
import { GLOSSARY, pageHelp } from "../guide";
import { L } from "../i18n";

/** Botón «Ayuda», siempre visible arriba. Abre un panel con lo que hace la pantalla actual,
 *  los términos que aparecen en ella y el enlace a la parte de la guía que la explica. */
export default function HelpButton({ path, tips = true }: { path: string; tips?: boolean }) {
  const [open, setOpen] = useState(false);
  const [hasTips, setHasTips] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const h = pageHelp(path);
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (!open) return;
    panel.current?.focus();
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); btn.current?.focus(); } };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [open]);
  const terms = (h?.terms ?? []).map((t) => GLOSSARY.find((g) => g.id === `g-${t}`)).filter(Boolean) as typeof GLOSSARY;
  return <>
    <button ref={btn} type="button" className="btn help-btn" aria-expanded={open} aria-controls="help-panel" onClick={() => { setHasTips(!!document.querySelector(".info-tip")); setOpen(!open); }}>
      <CircleHelp size={16} aria-hidden /> {L("Ayuda", "Help")}
    </button>
    {open && createPortal(<><div className="help-back" onClick={() => setOpen(false)} />
    <aside ref={panel} id="help-panel" className="help-panel" tabIndex={-1} role="dialog" aria-modal="false" aria-labelledby="help-title">
      <header>
        <div><small>{L("Ayuda", "Help")}</small><h2 id="help-title">{h?.title ?? "SAT-GRD"}</h2></div>
        <button type="button" className="btn ghost icon" onClick={() => { setOpen(false); btn.current?.focus(); }} aria-label={L("Cerrar la ayuda", "Close help")}><X size={18} /></button>
      </header>
      <p className="help-what">{h?.what ?? L("Use el menú de la izquierda para moverse entre las áreas, las alertas y el mapa.", "Use the menu on the left to move between areas, alerts and the map.")}</p>
      {h?.steps && <><h3>{L("Qué hacer aquí", "What to do here")}</h3><ol>{h.steps.map((s) => <li key={s}>{s}</li>)}</ol></>}
      {terms.length > 0 && <><h3>{L("Palabras de esta pantalla", "Words on this screen")}</h3>
        <dl>{terms.map((g) => <div key={g.id}><dt>{g.t}</dt><dd>{g.d}</dd></div>)}</dl>
        {tips && hasTips && <p className="small muted">{L("Junto a estas palabras, en la pantalla, verá una «i»: al pasar el cursor por encima (o al tocarla, en el celular) muestra la misma explicación.", "Next to these words on screen you will see an “i”: hovering over it (or tapping it, on a phone) shows the same explanation.")}</p>}</>}
      <footer>
        <a className="btn primary" href={`/guia#${h?.guide ?? "empezar"}`} target="_blank" rel="noopener">{L("Ver paso a paso en la guía", "See it step by step in the guide")} →</a>
        <a href="/guia#glosario" target="_blank" rel="noopener">{L("Glosario completo", "Full glossary")}</a>
      </footer>
    </aside></>, document.body)}
  </>;
}
