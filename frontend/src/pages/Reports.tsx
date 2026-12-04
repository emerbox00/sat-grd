import { L } from "../i18n";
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
    <div className="page-h row between"><h1>{L("Informes y exportación", "Reports and export")}</h1>
      <button className="btn" onClick={() => dl("/export/areas.geojson", "areas.geojson")}>{L("Todas las áreas (GeoJSON)", "All areas (GeoJSON)")}</button></div>
    {notice.node}
    {data.length === 0 ? <Empty>{L("No hay áreas.", "There are no areas.")}</Empty> : <Card>
      <table className="tbl"><thead><tr><th>{L("Área", "Area")}</th><th>{L("Dominio", "Domain")}</th><th>{L("Exportar", "Export")}</th></tr></thead>
        <tbody>{data.map((a) => <tr key={a.id}><td>{a.code} · {a.name} <SimBadge show={a.is_simulated} /></td><td>{DOMAIN[a.domain]}</td>
          <td className="row gap wrap">
            <button className="btn xs primary" onClick={() => dl(`/areas/${a.id}/report.pdf`, `${a.code}.pdf`)}>PDF</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/observations.csv`, `${a.code}_obs.csv`)}>{L("Observaciones CSV", "Observations CSV")}</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/indicators.csv`, `${a.code}_ind.csv`)}>{L("Indicadores CSV", "Indicators CSV")}</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/alerts.csv`, `${a.code}_alertas.csv`)}>{L("Alertas CSV", "Alerts CSV")}</button>
            <button className="btn xs" onClick={() => dl(`/areas/${a.id}/export/geojson`, `${a.code}.geojson`)}>GeoJSON</button>
          </td></tr>)}</tbody></table>
    </Card>}
  </div>;
}
