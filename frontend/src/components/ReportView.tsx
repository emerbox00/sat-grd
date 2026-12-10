// Informe de cinco partes del área. Lo usan la ficha del área (OBSERVAR) y el verificador (VERIFICAR), que lo
// muestra tal como vino firmado dentro del expediente.
import { L, lang } from "../i18n";
import "./report.css";

export type ReportPara = { texto: string; indicadores: string[]; fuentes: string[] };
export type ReportRec = { accion: string; urgencia: string; plazo: string; responsable: string; porque: string; indicadores: string[] };
export type Report = {
  version: string; metodo: string; generado: string; titulo: string; urgencia: string; amenaza?: string;
  secciones: { id: string; titulo: string; parrafos: ReportPara[] }[];
  recomendaciones: ReportRec[]; advertencia: string;
  redaccion_humana?: { texto: string; autor: string | null; fecha: string | null; nota?: string } | null;
};

export const URGENCY_LABEL: Record<string, string> = {
  inmediata: L("Inmediata", "Immediate"), prioritaria: L("Prioritaria", "Priority"),
  programada: L("Programada", "Scheduled"), seguimiento: L("Seguimiento", "Follow-up"),
};

const day = (iso: string | null | undefined) => iso ? new Date(iso).toLocaleDateString(lang === "en" ? "en-GB" : "es-CO", { day: "numeric", month: "long", year: "numeric" }) : "—";

/** names: código de indicador → nombre, para que los códigos que respaldan cada párrafo se lean. */
export default function ReportView({ r, names = {} }: { r: Report; names?: Record<string, string> }) {
  const refs = (codes: string[]) => codes.length > 0 && <span className="rp-refs">{codes.map((c) => <abbr key={c} title={names[c] ?? c}>{c}</abbr>)}</span>;
  return <article className={`rp rp-${r.urgencia}`}>
    <header className="rp-h">
      <span className={`rp-urg u-${r.urgencia}`}>{URGENCY_LABEL[r.urgencia] ?? r.urgencia}</span>
      <h3>{r.titulo}</h3>
      <p className="rp-meta">{L("Generado el", "Generated on")} {day(r.generado)} · {L("reglas fijas sobre los datos del área", "fixed rules over the area data")}{lang === "en" && " · the report text is written in Spanish"}</p>
    </header>
    {r.secciones.map((s, i) => <section key={s.id} className={`rp-sec rp-${s.id}`}>
      <h4><span className="rp-n">{i + 1}</span>{s.titulo}</h4>
      {s.id === "recomendaciones" ? <ol className="rp-recs">{r.recomendaciones.map((x, k) => <li key={k} className={`u-${x.urgencia}`}>
        <div className="rp-rec-h"><span className={`rp-urg sm u-${x.urgencia}`}>{URGENCY_LABEL[x.urgencia] ?? x.urgencia}</span><span className="rp-plazo">{x.plazo}</span></div>
        <p className="rp-acc">{x.accion}</p>
        <p className="rp-who"><b>{L("Responsable", "Responsible")}:</b> {x.responsable}</p>
        <p className="rp-why"><b>{L("Por qué", "Why")}:</b> {x.porque} {refs(x.indicadores)}</p>
      </li>)}</ol> : s.parrafos.map((p, k) => <p key={k}>{p.texto} {refs(p.indicadores)}</p>)}
    </section>)}
    {r.redaccion_humana && <section className="rp-human">
      <h4>{L("Nota de quien administra el área", "Note from the area's administrator")}</h4>
      <p>{r.redaccion_humana.texto}</p>
      <p className="rp-meta">{L("Escrita por", "Written by")} {r.redaccion_humana.autor ?? "—"} · {day(r.redaccion_humana.fecha)} · {L("redacción humana, no sale de las reglas del sistema", "human writing, not produced by the system's rules")}</p>
    </section>}
    <p className="rp-warn">{r.advertencia}</p>
  </article>;
}
