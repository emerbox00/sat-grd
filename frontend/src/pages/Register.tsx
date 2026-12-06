import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import ModuleEntry, { type ModuleId } from "../components/ModuleEntry";
import { useAuth } from "../context";
import { L } from "../i18n";
import { PRIVACY_VERSION, privacySections } from "../privacy";

export function PrivacyText() {
  return <div className="privacy-text">
    <h3>{L("Aviso de tratamiento de datos personales", "Personal data notice")}</h3>
    {privacySections().map((s) => <section key={s.h}><h4>{s.h}</h4>{s.p.map((p) => <p key={p}>{p}</p>)}</section>)}
    <p className="muted small">{L("Versión", "Version")} {PRIVACY_VERSION}</p>
  </div>;
}

export default function Register({ module = "observar" }: { module?: ModuleId }) {
  const { register } = useAuth();
  const [f, setF] = useState({ name: "", email: "", password: "", phone: "", relation: "" });
  const [roles, setRoles] = useState<string[]>(["capturador"]);
  const [offered, setOffered] = useState<string[]>(["capturador"]);
  useEffect(() => { api.get<{ roles: string[] }>("/auth/registro-opciones").then((r) => setOffered(r.roles)).catch(() => {}); }, []);
  const [privacy, setPrivacy] = useState(false);
  const [contact, setContact] = useState(false);
  const [showNotice, setShowNotice] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const toggle = (r: string) => setRoles(roles.includes(r) ? roles.filter((x) => x !== r) : [...roles, r]);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    if (!roles.length) { setErr(L("Elija al menos una forma de participar.", "Choose at least one way to take part.")); return; }
    if (!privacy) { setErr(L("Para registrarse debe aceptar el aviso de tratamiento de datos.", "To sign up you must accept the data notice.")); return; }
    setBusy(true);
    try {
      await register({ name: f.name, email: f.email, password: f.password, phone: f.phone, roles, default_relation: f.relation,
        accepts_privacy: true, privacy_version: PRIVACY_VERSION, contact_consent: contact });
      history.replaceState(null, "", module === "capturar" ? "/captura" : "/");
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  return <ModuleEntry id={module}>
    <form onSubmit={submit} className="me-card reg-card">
      <h2>{L("Crear cuenta", "Create account")}</h2>
      <label className="field"><span>{L("Nombre completo", "Full name")}</span><input value={f.name} onChange={set("name")} autoComplete="name" required minLength={2} /></label>
      <label className="field"><span>{L("Correo", "Email")}</span><input type="email" value={f.email} onChange={set("email")} autoComplete="email" required /></label>
      <label className="field"><span>{L("Contraseña", "Password")}</span><input type="password" value={f.password} onChange={set("password")} autoComplete="new-password" required minLength={8} /><small>{L("Mínimo 8 caracteres.", "At least 8 characters.")}</small></label>
      <label className="field"><span>{L("Teléfono (opcional)", "Phone (optional)")}</span><input type="tel" value={f.phone} onChange={set("phone")} autoComplete="tel" maxLength={40} /></label>

      <fieldset className="reg-roles">
        <legend>{L("¿Cómo va a participar?", "How will you take part?")}</legend>
        <label><input type="checkbox" checked={roles.includes("capturador")} onChange={() => toggle("capturador")} />
          <span><b>{L("Capturador", "Capturer")}</b>{L("Toma fotos en campo con CAPTURAR. Queda activo de inmediato.", "Takes field photos with CAPTURE. Active right away.")}</span></label>
        {offered.includes("observador") ? <label><input type="checkbox" checked={roles.includes("observador")} onChange={() => toggle("observador")} />
          <span><b>{L("Observador", "Observer")}</b>{L("Crea áreas, analiza y publica expedientes en OBSERVAR. Un administrador debe aprobarlo.", "Creates areas, analyses and publishes case files in OBSERVE. An administrator must approve it.")}</span></label>
          : <small className="muted">{L("Por ahora el registro abierto es solo para tomar fotos. El rol de observador lo asigna el administrador.", "For now open sign-up is only for taking photos. The observer role is assigned by the administrator.")}</small>}
      </fieldset>

      <fieldset className="reg-roles">
        <legend>{L("Normalmente, en los lugares que fotografía usted es…", "Usually, in the places you photograph you are…")}</legend>
        <div className="row gap">
          {(["habitante", "visitante"] as const).map((r) => <label key={r} className="chip-radio"><input type="radio" name="rel" checked={f.relation === r} onChange={() => setF({ ...f, relation: r })} />{r === "habitante" ? L("Habitante", "Resident") : L("Visitante", "Visitor")}</label>)}
        </div>
        <small className="muted">{L("Lo podrá cambiar en cada foto.", "You can change it for each photo.")}</small>
      </fieldset>

      <div className="reg-consent">
        <label><input type="checkbox" checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} required />
          <span>{L("Leí y acepto el ", "I have read and accept the ")}<button type="button" className="link" onClick={() => setShowNotice(!showNotice)}>{L("aviso de tratamiento de datos", "data notice")}</button>.</span></label>
        {showNotice && <PrivacyText />}
        <label><input type="checkbox" checked={contact} onChange={(e) => setContact(e.target.checked)} />
          <span>{L("Autorizo que entidades públicas o privadas que trabajen sobre lo documentado me contacten (opcional).", "I allow public or private organisations working on what is documented to contact me (optional).")}</span></label>
      </div>

      {err && <div className="error-box" role="alert">{err}</div>}
      <button className="btn primary" disabled={busy}>{busy ? L("Creando…", "Creating…") : L("Crear cuenta", "Create account")}</button>
      <a className="small" href={module === "capturar" ? "/captura" : "/"}>{L("Ya tengo cuenta", "I already have an account")}</a>
    </form>
  </ModuleEntry>;
}
