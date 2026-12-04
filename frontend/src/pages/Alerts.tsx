import { L } from "../i18n";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { AlertStatusBadge, Empty, ErrorBox, LevelBadge, Loading, SimBadge } from "../components/ui";
import { useTime } from "../context";
import { useAsync } from "../hooks";
import { ALERT_STATUS, ALERT_TYPE, LEVEL, fmtDate, fmtNum } from "../labels";
import type { Alert } from "../types";

export default function Alerts() {
  const [sp] = useSearchParams();
  const { inRange } = useTime();
  const [status, setStatus] = useState("");
  const [level, setLevel] = useState("");
  const [open, setOpen] = useState(sp.get("only_open") === "1");
  const q = new URLSearchParams({ ...(status && { status }), ...(level && { level }), ...(open && { only_open: "true" }) });
  const { data, error, loading, reload } = useAsync(() => api.get<Alert[]>(`/alerts?${q}`), [status, level, open]);
  const list = (data ?? []).filter((a) => inRange(a.created_at));
  return <div className="page">
    <div className="page-h row between wrap"><h1>{L("Alertas", "Alerts")}</h1>
      <div className="row gap">
        <select value={level} onChange={(e) => setLevel(e.target.value)} aria-label={L("Nivel", "Level")}><option value="">{L("Todos los niveles", "All levels")}</option>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label={L("Estado", "Status")}><option value="">{L("Todos los estados", "All statuses")}</option>{Object.entries(ALERT_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <label className="chk"><input type="checkbox" checked={open} onChange={(e) => setOpen(e.target.checked)} /> {L("Solo abiertas", "Open only")}</label>
      </div>
    </div>
    <p className="muted small">{L("Orden por puntuación de prioridad (configurable y explicada en cada alerta). La puntuación no es una probabilidad de falla.", "Sorted by priority score (configurable and explained in each alert). The score is not a probability of failure.")}</p>
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : list.length === 0 ? <Empty>{L("No hay alertas con estos filtros.", "No alerts match these filters.")}</Empty> :
      <table className="tbl">
        <thead><tr><th>{L("Prioridad", "Priority")}</th><th>{L("Código", "Code")}</th><th>{L("Alerta", "Alert")}</th><th>{L("Tipo", "Type")}</th><th>{L("Valor / umbral", "Value / threshold")}</th><th>{L("Confianza", "Confidence")}</th><th>{L("Estado", "Status")}</th><th>{L("Responsable", "Owner")}</th><th>{L("Fecha", "Date")}</th></tr></thead>
        <tbody>{list.map((a) => <tr key={a.id}>
          <td><LevelBadge level={a.level} /><div className="small muted">{a.priority.puntuacion} pts</div></td>
          <td><Link to={`/alertas/${a.id}`}>{a.code}</Link></td>
          <td><Link to={`/alertas/${a.id}`}>{a.title}</Link> <SimBadge show={a.is_simulated} />{a.occurrences > 1 && <div className="small muted">{L(`repetida ${a.occurrences} veces`, `repeated ${a.occurrences} times`)}</div>}</td>
          <td className="small">{ALERT_TYPE[a.alert_type] ?? a.alert_type}</td>
          <td>{fmtNum(a.observed_value)} {a.unit} / {fmtNum(a.threshold)}</td>
          <td>{a.confidence}</td><td><AlertStatusBadge s={a.status} /></td><td>{a.assignee || "—"}</td><td className="nowrap small">{fmtDate(a.created_at, true)}</td>
        </tr>)}</tbody>
      </table>}
  </div>;
}
