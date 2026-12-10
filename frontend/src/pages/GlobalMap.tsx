import { L } from "../i18n";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import MapView from "../components/MapView";
import { AlertStatusBadge, Card, LevelBadge, Loading, SimBadge } from "../components/ui";
import { useTime } from "../context";
import { useAsync } from "../hooks";
import { DOMAIN, LEVEL, RESULT_STATUS, fmtNum } from "../labels";
import type { Alert, Area, IndicatorResult } from "../types";
import { bboxOf } from "./Dashboard";

export default function GlobalMap() {
  const [sp] = useSearchParams();
  const { inRange } = useTime();
  const areas = useAsync(() => api.get<Area[]>("/areas"), []);
  const alerts = useAsync(() => api.get<Alert[]>("/alerts?only_open=true"), []);
  const [domain, setDomain] = useState("");
  const [level, setLevel] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const detail = useAsync(() => (sel ? api.get<IndicatorResult[]>(`/areas/${sel}/indicators`) : Promise.resolve([])), [sel]);
  const lat = sp.get("lat"), lon = sp.get("lon"), bb = sp.get("bbox");
  const fly = useMemo(() => (lat && lon ? { lat: +lat, lon: +lon, bbox: bb ? bb.split(",").map(Number) : null } : null), [lat, lon, bb]);
  // «Nueva área» hereda la búsqueda que trajo el mapa hasta aquí (texto, punto y extensión).
  const inherit = lat && lon ? `?${new URLSearchParams({ lat, lon, ...(sp.get("q") ? { q: sp.get("q")! } : {}), ...(bb ? { bbox: bb } : {}) })}` : "";
  if (!areas.data) return <Loading />;
  const fa = areas.data.filter((a) => !domain || a.domain === domain);
  const fal = (alerts.data ?? []).filter((a) => (!level || a.level === level) && fa.some((x) => x.id === a.area_id) && inRange(a.created_at));
  const area = fa.find((a) => a.id === sel);
  return <div className="page">
    <div className="page-h row between wrap"><h1>{L("Mapa global", "Global map")}</h1>
      <div className="row gap">
        <select value={domain} onChange={(e) => setDomain(e.target.value)} aria-label={L("Filtrar por dominio", "Filter by domain")}><option value="">{L("Todos los dominios", "All domains")}</option>{Object.entries(DOMAIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select value={level} onChange={(e) => setLevel(e.target.value)} aria-label={L("Filtrar por prioridad", "Filter by priority")}><option value="">{L("Todas las prioridades", "All priorities")}</option>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <Link className="btn primary" to={`/areas/nueva${inherit}`}>{L("Nueva área", "New area")}</Link>
      </div>
    </div>
    <div className="grid-map">
      <MapView areas={fa} alerts={fal} height="calc(100vh - 170px)" fitBbox={fly ? null : bboxOf(fa)} flyTo={fly} onSelectArea={setSel}
        onSelectAlert={(id) => setSel(fal.find((a) => a.id === id)?.area_id ?? null)} />
      <aside>
        {!area ? <Card title={L("Detalle", "Detail")}><p className="muted">{L("Seleccione un área o una alerta en el mapa para ver su condición, tendencias, evidencia y acciones.", "Select an area or an alert on the map to see its condition, trends, evidence and actions.")}</p></Card> :
          <Card title={<>{area.name} <SimBadge show={area.is_simulated} /></>} actions={<Link className="btn sm primary" to={`/areas/${area.id}`}>{L("Abrir ficha", "Open profile")}</Link>}>
            <p className="small muted">{area.code} · {DOMAIN[area.domain]} · {area.geometry_type}</p>
            <h4>{L("Alertas abiertas", "Open alerts")}</h4>
            {fal.filter((a) => a.area_id === area.id).map((a) => <Link key={a.id} to={`/alertas/${a.id}`} className="mini-alert"><LevelBadge level={a.level} /> <AlertStatusBadge s={a.status} /> {a.title}<br /><small>{a.recommended_action}</small></Link>)}
            {!fal.some((a) => a.area_id === area.id) && <p className="muted small">{L("Sin alertas abiertas.", "No open alerts.")}</p>}
            <h4>{L("Indicadores (último cálculo)", "Indicators (latest calculation)")}</h4>
            {detail.loading ? <Loading /> : <table className="tbl compact"><tbody>{(detail.data ?? []).map((r) =>
              <tr key={r.id}><td>{r.indicator_code}</td><td>{r.status === "ok" || r.status === "requiere_validacion" ? `${fmtNum(r.value)} ${r.unit}` : RESULT_STATUS[r.status]}</td></tr>)}</tbody></table>}
          </Card>}
      </aside>
    </div>
  </div>;
}
