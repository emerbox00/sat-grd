import { FormEvent, useState } from "react";
import { api } from "../api";
import { Card } from "../components/ui";
import { useAuth } from "../context";
import { L } from "../i18n";
import { RESPONSIBLE } from "../privacy";
import type { User } from "../types";
import { PrivacyText } from "./Register";

export const ROLE_LABEL: Record<string, [string, string]> = {
  administrador: ["Administrador", "Administrator"], observador: ["Observador", "Observer"],
  capturador: ["Capturador", "Capturer"], revisor: ["Revisor", "Reviewer"],
};
export const roleName = (r: string) => (ROLE_LABEL[r] ? L(...ROLE_LABEL[r]) : r);

export default function Account() {
  const { user, setUser } = useAuth();
  const [f, setF] = useState({ name: user!.name, phone: user!.phone ?? "", relation: (user!.default_relation ?? "") as string, contact: !!user!.contact_consent });
  const [pw, setPw] = useState({ cur: "", next: "" });
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const save = async (e: FormEvent) => {
    e.preventDefault(); setMsg(null);
    try {
      const body: Record<string, unknown> = { name: f.name, phone: f.phone, default_relation: f.relation, contact_consent: f.contact };
      if (pw.next) Object.assign(body, { current_password: pw.cur, new_password: pw.next });
      setUser(await api.patch<User>("/auth/me", body));
      setPw({ cur: "", next: "" });
      setMsg({ t: "ok", m: L("Cambios guardados.", "Changes saved.") });
    } catch (x) { setMsg({ t: "err", m: (x as Error).message }); }
  };
  return <div className="page">
    <h1>{L("Mi cuenta", "My account")}</h1>
    <div className="grid-2">
      <Card title={L("Mis datos", "My details")}>
        <form onSubmit={save}>
          <p className="muted">{user!.email} · {(user!.roles ?? []).map(roleName).join(", ") || L("sin rol activo", "no active role")}
            {(user!.pending_roles ?? []).length > 0 && <> · {L("pendiente de aprobación:", "awaiting approval:")} {user!.pending_roles.map(roleName).join(", ")}</>}</p>
          <label className="field"><span>{L("Nombre", "Name")}</span><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required minLength={2} /></label>
          <label className="field"><span>{L("Teléfono", "Phone")}</span><input type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} maxLength={40} /></label>
          <label className="field"><span>{L("En los lugares que fotografío suelo ser", "In the places I photograph I am usually")}</span>
            <select value={f.relation} onChange={(e) => setF({ ...f, relation: e.target.value })}>
              <option value="">{L("Sin definir", "Not set")}</option><option value="habitante">{L("Habitante", "Resident")}</option><option value="visitante">{L("Visitante", "Visitor")}</option>
            </select></label>
          <label className="check"><input type="checkbox" checked={f.contact} onChange={(e) => setF({ ...f, contact: e.target.checked })} /> {L("Autorizo que entidades públicas o privadas me contacten", "I allow public or private organisations to contact me")}</label>
          <h3 style={{ marginTop: 18 }}>{L("Cambiar contraseña", "Change password")}</h3>
          <label className="field"><span>{L("Contraseña actual", "Current password")}</span><input type="password" value={pw.cur} onChange={(e) => setPw({ ...pw, cur: e.target.value })} autoComplete="current-password" /></label>
          <label className="field"><span>{L("Contraseña nueva", "New password")}</span><input type="password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} autoComplete="new-password" minLength={8} /></label>
          {msg && <div className={msg.t === "ok" ? "ok-box" : "error-box"} role="status">{msg.m}</div>}
          <button className="btn primary">{L("Guardar", "Save")}</button>
        </form>
      </Card>
      <Card title={L("Tratamiento de datos", "Data notice")}>
        <PrivacyText />
        <p className="small">{L(`Para borrar su cuenta y sus datos personales escriba a ${RESPONSIBLE.email}.`, `To delete your account and personal data, write to ${RESPONSIBLE.email}.`)}</p>
      </Card>
    </div>
  </div>;
}
