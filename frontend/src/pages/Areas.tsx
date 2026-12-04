import { L } from "../i18n";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Empty, ErrorBox, Loading, SimBadge } from "../components/ui";
import { useAsync } from "../hooks";
import { DOMAIN, fmtDate } from "../labels";
import type { Area } from "../types";

export default function Areas() {
  const [sp, setSp] = useSearchParams();
  const domain = sp.get("domain") ?? "";
  const ids = sp.get("ids");
  const q = sp.get("q") ?? "";
  const { data, error, loading, reload } = useAsync(() => api.get<Area[]>(`/areas?${new URLSearchParams({ ...(domain && { domain }), ...(q && { q }) })}`), [domain, q]);
  const list = (data ?? []).filter((a) => ids === null || ids.split(",").includes(a.id));
  return <div className="page">
    <div className="page-h row between wrap">
      <h1>{L("Áreas monitoreadas", "Monitored areas")} {domain && `· ${DOMAIN[domain]}`}</h1>
      <div className="row gap">
        <input placeholder={L("Filtrar por nombre o código", "Filter by name or code")} defaultValue={q} onKeyDown={(e) => { if (e.key === "Enter") setSp({ ...(domain && { domain }), q: (e.target as HTMLInputElement).value }); }} aria-label={L("Filtrar áreas", "Filter areas")} />
        <select value={domain} onChange={(e) => setSp(e.target.value ? { domain: e.target.value } : {})} aria-label={L("Dominio", "Domain")}>
          <option value="">{L("Todos los dominios", "All domains")}</option>{Object.entries(DOMAIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Link className="btn primary" to="/areas/nueva">{L("+ Nueva área", "+ New area")}</Link>
      </div>
    </div>
    {ids !== null && <p className="muted">{L("Mostrando las áreas que originan la tarjeta seleccionada", "Showing the areas behind the selected card")} ({list.length}). <Link to="/areas">{L("Ver todas", "See all")}</Link></p>}
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : list.length === 0 ? <Empty>{L("No hay áreas que coincidan.", "No matching areas.")} <Link to="/areas/nueva">{L("Crear un área", "Create an area")}</Link></Empty> :
      <table className="tbl">
        <thead><tr><th>{L("Código", "Code")}</th><th>{L("Nombre", "Name")}</th><th>{L("Dominio", "Domain")}</th><th>{L("Geometría", "Geometry")}</th><th>{L("Localización", "Location")}</th><th>{L("Responsable", "Owner")}</th><th>{L("Periodicidad", "Frequency")}</th><th>{L("Creada", "Created")}</th></tr></thead>
        <tbody>{list.map((a) => <tr key={a.id}>
          <td><Link to={`/areas/${a.id}`}>{a.code}</Link></td>
          <td><Link to={`/areas/${a.id}`}>{a.name}</Link> <SimBadge show={a.is_simulated} /></td>
          <td>{DOMAIN[a.domain]}</td><td>{a.geometry_type}</td><td>{[a.country, a.admin_location].filter(Boolean).join(" · ") || "—"}</td>
          <td>{a.responsible || "—"}</td><td>{a.periodicity_days ? `${a.periodicity_days} ${L("días", "days")}` : "—"}</td><td>{fmtDate(a.created_at)}</td>
        </tr>)}</tbody>
      </table>}
  </div>;
}
