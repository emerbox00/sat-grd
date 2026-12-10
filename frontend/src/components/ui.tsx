import { L } from "../i18n";
import { cloneElement, isValidElement, ReactNode, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { GLOSSARY } from "../guide";
import { ALERT_STATUS, LEVEL, LEVEL_ICON, PLAN_STATUS, RESULT_STATUS, SOURCE_STATUS } from "../labels";

export const Badge = ({ kind, children, title }: { kind: string; children: ReactNode; title?: string }) =>
  <span className={`badge badge-${kind}`} title={title}>{children}</span>;

export const LevelBadge = ({ level }: { level: string }) =>
  <Badge kind={`lv-${level}`} title={`${L("Nivel", "Level")} ${LEVEL[level]}`}><b aria-hidden>{LEVEL_ICON[level]}</b> {LEVEL[level] ?? level}</Badge>;

export const AlertStatusBadge = ({ s }: { s: string }) => <Badge kind={`st-${s}`}>{ALERT_STATUS[s] ?? s}</Badge>;
export const PlanStatusBadge = ({ s }: { s: string }) => <Badge kind={`pl-${s}`}>{PLAN_STATUS[s] ?? s}</Badge>;
export const ResultBadge = ({ s }: { s: string }) =>
  <Badge kind={`rs-${s}`}>{s === "ok" ? "✓" : s === "requiere_validacion" ? "?" : s === "no_aplica" ? "–" : "∅"} {RESULT_STATUS[s] ?? s}</Badge>;
export const SourceBadge = ({ s }: { s: string }) =>
  <Badge kind={`src-${s}`}>{s === "conectada" ? "●" : s === "sin_verificar" ? "○" : "×"} {SOURCE_STATUS[s] ?? s}</Badge>;
export const SimBadge = ({ show = true }: { show?: boolean }) =>
  show ? <Badge kind="sim" title={L("Datos simulados: no usar para decisiones", "Simulated data: do not use for decisions")}>{L("SIMULADO", "SIMULATED")}</Badge> : null;

export const Loading = ({ label = L("Cargando…", "Loading…") }: { label?: string }) => <div className="loading" role="status"><span className="spinner" />{label}</div>;
export const ErrorBox = ({ error, onRetry }: { error: string; onRetry?: () => void }) =>
  <div className="error-box" role="alert"><b>{L("No se pudo completar la operación.", "The operation could not be completed.")}</b> {error}{onRetry && <button className="btn sm" onClick={onRetry}>{L("Reintentar", "Retry")}</button>}</div>;
export const Empty = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>;

export function Card({ title, children, actions, className = "" }: { title?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>
    {(title || actions) && <header className="card-h"><h3>{title}</h3><div className="row gap">{actions}</div></header>}
    <div className="card-b">{children}</div>
  </section>;
}

export function Tabs({ tabs, initial }: { tabs: { id: string; label: ReactNode; content: () => ReactNode }[]; initial?: string }) {
  const [cur, setCur] = useState(initial ?? tabs[0].id);
  const t = tabs.find((x) => x.id === cur) ?? tabs[0];
  return <div>
    <div className="tabs" role="tablist">
      {tabs.map((x) => <button key={x.id} role="tab" aria-selected={x.id === cur} className={x.id === cur ? "tab on" : "tab"} onClick={() => setCur(x.id)}>{x.label}</button>)}
    </div>
    <div className="tab-body">{t.content()}</div>
  </div>;
}

export function Field({ label, children, hint, info }: { label: ReactNode; children: ReactNode; hint?: string; info?: ReactNode }) {
  const id = useId();
  if (!info) return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
  // Con una «i» al lado, la etiqueta no puede envolver el campo: el botón le robaría la asociación.
  const own = isValidElement<{ id?: string }>(children) ? children.props.id ?? id : id;
  const child = isValidElement<{ id?: string }>(children) && !children.props.id ? cloneElement(children, { id }) : children;
  return <div className="field"><span><label htmlFor={own}>{label}</label>{info}</span>{child}{hint && <small>{hint}</small>}</div>;
}

/** Explicación corta de un dato o un campo, con la misma «i» que los términos del glosario. */
export const Help = ({ text }: { text: string }) => <InfoTip text={text} />;

export function useNotice() {
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const node = msg ? <div className={`notice ${msg.t}`} role="status">{msg.m}<button onClick={() => setMsg(null)} aria-label={L("Cerrar", "Close")}>×</button></div> : null;
  return { node, ok: (m: string) => setMsg({ t: "ok", m }), err: (m: string) => setMsg({ t: "err", m }), clear: () => setMsg(null) };
}


/** «i» junto a un término técnico: al tocarla abre, ahí mismo, la definición del glosario de la guía.
 *  Funciona con toque, clic y teclado; se cierra tocando fuera, con Esc o al desplazar la página. */
export function InfoTip({ term, text }: { term?: string; text?: string }) {
  const g = term ? GLOSSARY.find((x) => x.id === `g-${term}`) : text ? { id: "", t: "", d: text } : undefined;
  const [pos, setPos] = useState<{ top: number; left: number; up: boolean } | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const pinned = useRef(false);
  const timer = useRef<number>();
  const id = useId();
  useEffect(() => {
    if (!pos) return;
    const close = (e: Event) => {
      if (e.type === "keydown" && (e as KeyboardEvent).key !== "Escape") return;
      if (e.type === "pointerdown" && (box.current?.contains(e.target as Node) || btn.current?.contains(e.target as Node))) return;
      setPos(null); pinned.current = false;
      if (e.type === "keydown") btn.current?.focus();
    };
    const opts = { capture: true };
    document.addEventListener("pointerdown", close, opts); document.addEventListener("keydown", close, opts);
    window.addEventListener("scroll", close, opts); window.addEventListener("resize", close, opts);
    return () => {
      document.removeEventListener("pointerdown", close, opts); document.removeEventListener("keydown", close, opts);
      window.removeEventListener("scroll", close, opts); window.removeEventListener("resize", close, opts);
    };
  }, [pos]);
  if (!g) return null;
  const place = () => {
    const r = btn.current!.getBoundingClientRect();
    const W = Math.min(300, window.innerWidth - 16);
    const up = r.bottom + 190 > window.innerHeight && r.top > 200;
    setPos({ top: up ? r.top - 8 : r.bottom + 8, left: Math.max(8, Math.min(r.left + r.width / 2 - W / 2, window.innerWidth - W - 8)), up });
  };
  // Con el mouse se abre al pasar por encima; con el dedo o el teclado, al tocarla (y queda abierta).
  const enter = (e: React.PointerEvent) => { if (e.pointerType !== "mouse") return; clearTimeout(timer.current); if (!pos) place(); };
  const leave = (e: React.PointerEvent) => { if (e.pointerType !== "mouse" || pinned.current) return; timer.current = window.setTimeout(() => setPos(null), 180); };
  const toggle = (e: React.MouseEvent) => {
    // Puede estar dentro de una etiqueta de casilla: el toque no debe marcarla.
    e.preventDefault(); e.stopPropagation();
    if (pos && pinned.current) { pinned.current = false; return setPos(null); }
    pinned.current = true;
    if (!pos) place();
  };
  return <>
    <button ref={btn} type="button" className="info-tip" aria-expanded={!!pos} aria-controls={pos ? id : undefined}
      aria-label={g.t ? L(`Qué significa: ${g.t}`, `What it means: ${g.t}`) : L("Más información", "More information")} onClick={toggle}
      onPointerEnter={enter} onPointerLeave={leave}>i</button>
    {pos && createPortal(<div ref={box} id={id} role="dialog" aria-label={g.t || L("Más información", "More information")} className={`info-pop${pos.up ? " up" : ""}`}
      style={{ top: pos.top, left: pos.left }} onPointerEnter={enter} onPointerLeave={leave}>
      {g.t && <b>{g.t}</b>}
      <p>{g.d}</p>
      {term && <a href={`/guia#g-${term}`} target="_blank" rel="noopener">{L("Ver en el glosario", "See in the glossary")} →</a>}
    </div>, document.body)}
  </>;
}

/** Globo al pasar el cursor (o al enfocar con el teclado) a la derecha de un elemento; se dibuja fuera del menú para que no lo corte. */
export function HoverTip({ title, text, children }: { title?: string; text: string; children: ReactNode }) {
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const ref = useRef<HTMLSpanElement>(null);
  const id = useId();
  const show = () => {
    const r = ref.current!.getBoundingClientRect();
    const W = Math.min(260, window.innerWidth - 16);
    const right = r.right + 10 + W < window.innerWidth;
    setPos({ top: Math.min(r.top, window.innerHeight - 120), left: right ? r.right + 10 : Math.max(8, r.left) });
  };
  const hide = () => setPos(null);
  return <span ref={ref} className="hover-tip" aria-describedby={pos ? id : undefined}
    onPointerEnter={(e) => e.pointerType === "mouse" && show()} onPointerLeave={hide} onFocus={show} onBlur={hide}>
    {children}
    {pos && createPortal(<div id={id} role="tooltip" className="info-pop hover-pop" style={{ top: pos.top, left: pos.left }}>
      {title && <b>{title}</b>}{text}</div>, document.body)}
  </span>;
}
