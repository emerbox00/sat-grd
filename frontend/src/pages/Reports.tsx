import { api } from "../api";
import { Card, Empty, Loading, SimBadge, useNotice } from "../components/ui";
import { useAsync } from "../hooks";
import { DOMAIN } from "../labels";
import type { Area } from "../types";

export default function Reports() {
  const notice = useNotice();
  const { data } = useAsync(() => api.get<Area[]>("/areas"), []);
  const dl = (p: string, n: string) => api.download(p, n).catch((e) => notice.err(e.message));
  if (!data) return <Loading />;
  return <div className="page">
    <div className="page-h row between"><h1>Informes y exportación</h1>
      <button className="btn" onClick={() => dl("/export/areas.geojson", "areas.geojson")}>Todas las áreas (GeoJSON)</button></div>
    {notice.node}
    {data.length === 0 ? <Empty>No hay áreas.</Empty> : <Card>
      <table className="tbl"><thead><tr><th>Área</th><th>Dominio</th><th>Exportar</th></tr></thead>
        <tbody>{data.map((a) => <tr key={a.id}><td>{a.code} · {a.name} <SimBadge show={a.is_simulated} /></td><td>{DOMAIN[a.domain]}</td>
          <td className="row gap wrap">
            <button className="btn xs primary" onClick={() => dl(`/areas/${a.id}/report.pdf`, `${a.code}.pdf`)}>PDF</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/observations.csv`, `${a.code}_obs.csv`)}>Observaciones CSV</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/indicators.csv`, `${a.code}_ind.csv`)}>Indicadores CSV</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/alerts.csv`, `${a.code}_alertas.csv`)}>Alertas CSV</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/geojson`, `${a.code}.geojson`)}>GeoJSON</button>
          </td></tr>)}</tbody></table>
    </Card>}
  </div>;
}
