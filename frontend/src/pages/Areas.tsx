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
      <h1>Áreas monitoreadas {domain && `· ${DOMAIN[domain]}`}</h1>
      <div className="row gap">
        <input placeholder="Filtrar por nombre o código" defaultValue={q} onKeyDown={(e) => { if (e.key === "Enter") setSp({ ...(domain && { domain }), q: (e.target as HTMLInputElement).value }); }} aria-label="Filtrar áreas" />
        <select value={domain} onChange={(e) => setSp(e.target.value ? { domain: e.target.value } : {})} aria-label="Dominio">
          <option value="">Todos los dominios</option>{Object.entries(DOMAIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Link className="btn primary" to="/areas/nueva">+ Nueva área</Link>
      </div>
    </div>
    {ids !== null && <p className="muted">Mostrando las áreas que originan la tarjeta seleccionada ({list.length}). <Link to="/areas">Ver todas</Link></p>}
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : list.length === 0 ? <Empty>No hay áreas que coincidan. <Link to="/areas/nueva">Crear un área</Link></Empty> :
      <table className="tbl">
        <thead><tr><th>Código</th><th>Nombre</th><th>Dominio</th><th>Geometría</th><th>Localización</th><th>Responsable</th><th>Periodicidad</th><th>Creada</th></tr></thead>
        <tbody>{list.map((a) => <tr key={a.id}>
          <td><Link to={`/areas/${a.id}`}>{a.code}</Link></td>
          <td><Link to={`/areas/${a.id}`}>{a.name}</Link> <SimBadge show={a.is_simulated} /></td>
          <td>{DOMAIN[a.domain]}</td><td>{a.geometry_type}</td><td>{[a.country, a.admin_location].filter(Boolean).join(" · ") || "—"}</td>
          <td>{a.responsible || "—"}</td><td>{a.periodicity_days ? `${a.periodicity_days} días` : "—"}</td><td>{fmtDate(a.created_at)}</td>
        </tr>)}</tbody>
      </table>}
  </div>;
}
