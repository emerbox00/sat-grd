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
    <div className="page-h row between wrap"><h1>Alertas</h1>
      <div className="row gap">
        <select value={level} onChange={(e) => setLevel(e.target.value)} aria-label="Nivel"><option value="">Todos los niveles</option>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Estado"><option value="">Todos los estados</option>{Object.entries(ALERT_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <label className="chk"><input type="checkbox" checked={open} onChange={(e) => setOpen(e.target.checked)} /> Solo abiertas</label>
      </div>
    </div>
    <p className="muted small">Orden por puntuación de prioridad (configurable y explicada en cada alerta). La puntuación no es una probabilidad de falla.</p>
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : list.length === 0 ? <Empty>No hay alertas con estos filtros.</Empty> :
      <table className="tbl">
        <thead><tr><th>Prioridad</th><th>Código</th><th>Alerta</th><th>Tipo</th><th>Valor / umbral</th><th>Confianza</th><th>Estado</th><th>Responsable</th><th>Fecha</th></tr></thead>
        <tbody>{list.map((a) => <tr key={a.id}>
          <td><LevelBadge level={a.level} /><div className="small muted">{a.priority.puntuacion} pts</div></td>
          <td><Link to={`/alertas/${a.id}`}>{a.code}</Link></td>
          <td><Link to={`/alertas/${a.id}`}>{a.title}</Link> <SimBadge show={a.is_simulated} />{a.occurrences > 1 && <div className="small muted">repetida {a.occurrences} veces</div>}</td>
          <td className="small">{ALERT_TYPE[a.alert_type] ?? a.alert_type}</td>
          <td>{fmtNum(a.observed_value)} {a.unit} / {fmtNum(a.threshold)}</td>
          <td>{a.confidence}</td><td><AlertStatusBadge s={a.status} /></td><td>{a.assignee || "—"}</td><td className="nowrap small">{fmtDate(a.created_at, true)}</td>
        </tr>)}</tbody>
      </table>}
  </div>;
}
