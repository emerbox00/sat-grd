import { FormEvent, useState } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, Loading } from "../components/ui";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { L, LOC } from "../i18n";
import { ROLE_LABEL, roleName } from "./Account";

interface Person {
  id: string; name: string; email: string; phone: string; roles: string[]; pending_roles: string[]; active: boolean;
  self_registered: boolean; contact_consent: boolean; consent_version: string; consent_at: string | null; created_at: string;
}
const ALL = Object.keys(ROLE_LABEL);

export default function People() {
  const { user, isAdmin } = useAuth();
  const q = useAsync(() => api.get<Person[]>("/users"), []);
  const [msg, setMsg] = useState<string | null>(null);
  const [nu, setNu] = useState({ name: "", email: "", password: "", roles: ["revisor"] as string[] });
  if (!isAdmin) return <div className="page"><p>{L("Solo administración ve esta página.", "Only administrators can see this page.")}</p></div>;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    try { await fn(); setMsg(ok); q.reload(); } catch (x) { setMsg((x as Error).message); }
  };
  const setRoles = (p: Person, roles: string[]) => act(() => api.patch(`/users/${p.id}`, { roles }), L(`Roles de ${p.name} actualizados.`, `${p.name}'s roles updated.`));
  const create = (e: FormEvent) => {
    e.preventDefault();
    act(async () => { await api.post("/users", { ...nu, phone: "" }); setNu({ name: "", email: "", password: "", roles: ["revisor"] }); }, L("Cuenta creada. Entregue el correo y la contraseña por un canal privado.", "Account created. Share the email and password privately."));
  };
  const pending = (q.data ?? []).filter((p) => p.active && p.pending_roles.length);
  const when = (s: string | null) => (s ? new Date(s).toLocaleDateString(LOC, { day: "numeric", month: "short", year: "numeric" }) : "—");
  return <div className="page">
    <h1>{L("Personas", "People")}</h1>
    {msg && <div className="ok-box" role="status">{msg}</div>}
    {q.loading && !q.data ? <Loading /> : q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <>
      {pending.length > 0 && <Card title={L(`Solicitudes por aprobar (${pending.length})`, `Requests to approve (${pending.length})`)}>
        <ul className="people-pending">{pending.map((p) => <li key={p.id}>
          <div><b>{p.name}</b> · {p.email}{p.phone && <> · {p.phone}</>}<br /><small className="muted">{L("pide", "asks for")}: {p.pending_roles.map(roleName).join(", ")} · {L("registrado el", "signed up on")} {when(p.created_at)}</small></div>
          <div className="row gap">
            <button className="btn primary sm" onClick={() => setRoles(p, [...p.roles, ...p.pending_roles])}>{L("Aprobar", "Approve")}</button>
            <button className="btn sm" onClick={() => act(() => api.patch(`/users/${p.id}`, { roles: p.roles.length ? p.roles : [] }), L("Solicitud rechazada; conserva sus otros roles.", "Request declined; other roles kept."))}>{L("Rechazar", "Decline")}</button>
          </div>
        </li>)}</ul>
      </Card>}
      <Card title={L("Todas las cuentas", "All accounts")}>
        {(q.data ?? []).length === 0 ? <Empty>{L("Sin cuentas.", "No accounts.")}</Empty> : <div className="table-wrap"><table className="tbl compact people-table">
          <thead><tr><th>{L("Persona", "Person")}</th>{ALL.map((r) => <th key={r}>{roleName(r)}</th>)}<th>{L("Contacto externo", "External contact")}</th><th>{L("Aviso aceptado", "Notice accepted")}</th><th /></tr></thead>
          <tbody>{q.data!.map((p) => <tr key={p.id} className={p.active ? "" : "muted"}>
            <td><b>{p.name}</b><br /><small>{p.email}{p.phone && ` · ${p.phone}`}</small>{!p.active && <><br /><small>{L("desactivada", "disabled")}</small></>}</td>
            {ALL.map((r) => <td key={r} className="c"><input type="checkbox" aria-label={`${roleName(r)}: ${p.name}`} checked={p.roles.includes(r)} disabled={!p.active || (p.id === user!.id && r === "administrador")}
              onChange={(e) => setRoles(p, e.target.checked ? [...p.roles, r] : p.roles.filter((x) => x !== r))} />{p.pending_roles.includes(r) && <small className="pend">{L("pide", "asks")}</small>}</td>)}
            <td>{p.contact_consent ? L("autorizado", "allowed") : L("no", "no")}</td>
            <td>{p.self_registered ? when(p.consent_at) : L("creada por admin.", "created by admin")}</td>
            <td className="row gap nowrap">{p.id !== user!.id && p.active && <>
              <button className="btn xs" onClick={() => { const pw = prompt(L("Contraseña temporal (mínimo 8 caracteres). Entréguela por un canal privado:", "Temporary password (at least 8 characters). Share it privately:")); if (pw) act(() => api.post(`/users/${p.id}/password`, { password: pw }), L("Contraseña cambiada.", "Password changed.")); }}>{L("Contraseña", "Password")}</button>
              <button className="btn xs" onClick={() => act(() => api.patch(`/users/${p.id}`, { active: false }), L("Cuenta desactivada.", "Account disabled."))}>{L("Desactivar", "Disable")}</button>
              <button className="btn xs danger" onClick={() => { if (confirm(L(`¿Borrar los datos personales de ${p.name}? Sus fotos quedan sin nombre en los expedientes. No se puede deshacer.`, `Erase ${p.name}'s personal data? Their photos stay without a name in the case files. This cannot be undone.`))) act(() => api.del(`/users/${p.id}`), L("Datos borrados.", "Data erased.")); }}>{L("Borrar datos", "Erase data")}</button>
            </>}{p.id !== user!.id && !p.active && !p.email.endsWith("@satgrd.invalid") && <button className="btn xs" onClick={() => act(() => api.patch(`/users/${p.id}`, { active: true }), L("Cuenta activada.", "Account enabled."))}>{L("Activar", "Enable")}</button>}</td>
          </tr>)}</tbody>
        </table></div>}
      </Card>
      <Card title={L("Crear una cuenta", "Create an account")}>
        <p className="muted small">{L("Para cuentas que no se registran solas, como la del revisor de la convocatoria.", "For accounts that don't sign up themselves, such as the call's reviewer.")}</p>
        <form onSubmit={create} className="people-new">
          <label className="field"><span>{L("Nombre", "Name")}</span><input value={nu.name} onChange={(e) => setNu({ ...nu, name: e.target.value })} required minLength={2} /></label>
          <label className="field"><span>{L("Correo", "Email")}</span><input type="email" value={nu.email} onChange={(e) => setNu({ ...nu, email: e.target.value })} required /></label>
          <label className="field"><span>{L("Contraseña", "Password")}</span><input type="password" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} required minLength={8} autoComplete="new-password" /></label>
          <fieldset className="field"><span>{L("Roles", "Roles")}</span><div className="row gap">{ALL.map((r) => <label key={r} className="check"><input type="checkbox" checked={nu.roles.includes(r)} onChange={(e) => setNu({ ...nu, roles: e.target.checked ? [...nu.roles, r] : nu.roles.filter((x) => x !== r) })} /> {roleName(r)}</label>)}</div></fieldset>
          <button className="btn primary" disabled={!nu.roles.length}>{L("Crear", "Create")}</button>
        </form>
      </Card>
    </>}
  </div>;
}
