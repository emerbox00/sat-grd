import { L } from "../i18n";
import { HazardTags } from "../components/HazardPicker";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Card, Empty, ErrorBox, Loading, SimBadge, useNotice } from "../components/ui";
import { useAuth } from "../context";
import { useState } from "react";
import { Archive, Pencil, Trash2 } from "lucide-react";
import { archiveArea, deleteArea, isOwner } from "../areaActions";
import { useAsync } from "../hooks";
import { DOMAIN, fmtDate } from "../labels";
import { DomainIcon } from "../domains";
import type { Area } from "../types";

export default function Areas() {
  const { canWrite, user } = useAuth();
  const notice = useNotice();
  const [archKey, setArchKey] = useState(0);
  const [sp, setSp] = useSearchParams();
  const domain = sp.get("domain") ?? "";
  const ids = sp.get("ids");
  const q = sp.get("q") ?? "";
  const { data, error, loading, reload } = useAsync(() => api.get<Area[]>(`/areas?${new URLSearchParams({ ...(domain && { domain }), ...(q && { q }) })}`), [domain, q]);
  const list = (data ?? []).filter((a) => ids === null || ids.split(",").includes(a.id));
  return <div className="page">
    {notice.node}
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
        <thead><tr><th>{L("Código", "Code")}</th><th>{L("Nombre", "Name")}</th><th>{L("Dominio", "Domain")}</th><th>{L("Geometría", "Geometry")}</th><th>{L("Localización", "Location")}</th><th>{L("Responsable", "Owner")}</th><th>{L("Periodicidad", "Frequency")}</th><th>{L("Creada", "Created")}</th>{canWrite && <th className="col-actions">{L("Acciones", "Actions")}</th>}</tr></thead>
        <tbody>{list.map((a) => <tr key={a.id}>
          <td><Link to={`/areas/${a.id}`}>{a.code}</Link></td>
          <td><Link to={`/areas/${a.id}`}>{a.name}</Link> <SimBadge show={a.is_simulated} /></td>
          <td><span className="row gap-s"><DomainIcon domain={a.domain} />{DOMAIN[a.domain]}</span>{a.hazards && a.hazards.length > 0 && <div className="hz-row"><HazardTags codes={a.hazards} /></div>}</td><td>{a.geometry_type}</td><td>{[a.country, a.admin_location].filter(Boolean).join(" · ") || "—"}</td>
          <td>{a.responsible || "—"}</td><td>{a.periodicity_days ? `${a.periodicity_days} ${L("días", "days")}` : "—"}</td><td>{fmtDate(a.created_at)}</td>
          {canWrite && <td className="col-actions"><div className="row-actions">
            <Link className="btn sm edit-btn" to={`/areas/${a.id}?editar=1`} aria-label={L(`Editar ${a.name}`, `Edit ${a.name}`)}><Pencil size={14} aria-hidden /> {L("Editar", "Edit")}</Link>
            {isOwner(a, user?.id) && <>
              <button type="button" className="btn sm" title={L("Archivar: deja de mostrarse y se puede restaurar", "Archive: hidden and can be restored")} aria-label={L(`Archivar ${a.name}`, `Archive ${a.name}`)}
                onClick={async () => { try { if (await archiveArea(a)) { notice.ok(L(`«${a.name}» quedó archivada.`, `“${a.name}” was archived.`)); reload(); setArchKey((k) => k + 1); } } catch (e) { notice.err((e as Error).message); } }}>
                <Archive size={14} aria-hidden /> {L("Archivar", "Archive")}</button>
              <button type="button" className="btn sm danger" title={L("Eliminar para siempre", "Delete forever")} aria-label={L(`Eliminar ${a.name}`, `Delete ${a.name}`)}
                onClick={async () => { try { if (await deleteArea(a)) { notice.ok(L(`«${a.name}» fue eliminada.`, `“${a.name}” was deleted.`)); reload(); } } catch (e) { notice.err((e as Error).message); } }}>
                <Trash2 size={14} aria-hidden /> {L("Eliminar", "Delete")}</button>
            </>}
          </div></td>}
        </tr>)}</tbody>
      </table>}
    <Archived key={archKey} onRestore={reload} />
  </div>;
}

type ArchivedArea = { id: string; code: string; name: string; domain: string; is_simulated: boolean; fotos_campo: number; registros_reales: number; updated_at: string };

/** Áreas archivadas: no se borran, solo dejan de mostrarse. La administración puede restaurarlas. */
function Archived({ onRestore }: { onRestore: () => void }) {
  const { isAdmin, canWrite } = useAuth();
  const notice = useNotice();
  const [open, setOpen] = useState(false);
  // La administración ve todas las archivadas; los demás, las que crearon.
  const q = useAsync(() => (canWrite ? api.get<ArchivedArea[]>("/areas/archivadas") : Promise.resolve([])), [canWrite, isAdmin]);
  if (!canWrite || !q.data?.length) return null;
  const restore = async (a: ArchivedArea) => {
    try { await api.post(`/areas/${a.id}/restaurar`); notice.ok(L(`«${a.name}» vuelve a estar visible, con todos sus registros.`, `“${a.name}” is visible again, with all its records.`)); q.reload(); onRestore(); }
    catch (e) { notice.err((e as Error).message); }
  };
  return <Card title={<button className="link" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "▾" : "▸"} {L(`Áreas archivadas (${q.data.length})`, `Archived areas (${q.data.length})`)}</button>}>
    {notice.node}
    {open ? <>
      <p className="small muted">{L("Archivar no borra nada: el área, sus fotos y su cadena de registros se conservan, pero dejan de mostrarse. Al restaurarla vuelve todo.", "Archiving deletes nothing: the area, its photos and its chain of records are kept, but are no longer shown. Restoring brings everything back.")}</p>
      <table className="tbl compact"><thead><tr><th>{L("Área", "Area")}</th><th>{L("Fotos de campo", "Field photos")}</th><th>{L("Registros reales", "Real records")}</th><th /></tr></thead>
        <tbody>{q.data.map((a) => <tr key={a.id}>
          <td>{a.code} · {a.name} <SimBadge show={a.is_simulated} /></td><td>{a.fotos_campo}</td><td>{a.registros_reales}</td>
          <td><button className="btn sm" onClick={() => restore(a)}>{L("Restaurar", "Restore")}</button></td>
        </tr>)}</tbody></table>
    </> : <p className="small muted">{L("Se conservan con sus fotos y registros. Ábralas para ver cuáles hay y restaurarlas.", "They are kept with their photos and records. Open to see them and restore them.")}</p>}
  </Card>;
}
