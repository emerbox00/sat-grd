import { L } from "../i18n";
import { ReactNode, useState } from "react";
import { ALERT_STATUS, LEVEL, LEVEL_ICON, PLAN_STATUS, RESULT_STATUS, SOURCE_STATUS } from "../labels";

export const Badge = ({ kind, children, title }: { kind: string; children: ReactNode; title?: string }) =>
  <span className={`badge badge-${kind}`} title={title}>{children}</span>;

export const LevelBadge = ({ level }: { level: string }) =>
  <Badge kind={`lv-${level}`} title={`${L("Nivel", "Level")} ${LEVEL[level]}`}><b aria-hidden>{LEVEL_ICON[level]}</b> {LEVEL[level] ?? level}</Badge>;

export const AlertStatusBadge = ({ s }: { s: string }) => <Badge kind={`st-${s}`}>{ALERT_STATUS[s] ?? s}</Badge>;
export const PlanStatusBadge = ({ s }: { s: string }) => <Badge kind={`pl-${s}`}>{PLAN_STATUS[s] ?? s}</Badge>;
export const ResultBadge = ({ s }: { s: string }) =>
  <Badge kind={`rs-${s}`}>{s === "ok" ? "✓" : s === "requiere_validacion" ? "?" : "∅"} {RESULT_STATUS[s] ?? s}</Badge>;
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

export const Field = ({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) =>
  <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;

export const Help = ({ text }: { text: string }) => <span className="help" title={text} aria-label={text}>?</span>;

export function useNotice() {
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const node = msg ? <div className={`notice ${msg.t}`} role="status">{msg.m}<button onClick={() => setMsg(null)} aria-label={L("Cerrar", "Close")}>×</button></div> : null;
  return { node, ok: (m: string) => setMsg({ t: "ok", m }), err: (m: string) => setMsg({ t: "err", m }), clear: () => setMsg(null) };
}

/** «?» que abre la guía de uso en la sección que explica la pantalla actual, en otra pestaña para no perder el trabajo. */
export function HelpLink({ to, label }: { to: string; label: string }) {
  return <a className="help-link" href={`/guia#${to}`} target="_blank" rel="noopener"
    title={L(`Cómo se usa: ${label}`, `How to use: ${label}`)} aria-label={L(`Ayuda: ${label} (abre la guía)`, `Help: ${label} (opens the guide)`)}>?</a>;
}
