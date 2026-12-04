import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import Logo from "../components/Logo";
import { useAuth } from "../context";

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("analista@satgrd.local");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  useEffect(() => { api.get<{ aviso?: string }>("/public/signing-key").then((r) => setNotice(r.aviso ?? "")).catch(() => {}); }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await login(email, password); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  return <div className="login">
    <form onSubmit={submit} className="card login-card">
      <h1 aria-label="SAT-GRD"><Logo size={34} /></h1>
      <p className="muted">Monitoreo geoespacial de infraestructuras y territorios</p>
      {notice && <p className="sim-note">{notice}</p>}
      <label className="field"><span>Correo</span><input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
      <label className="field"><span>Contraseña</span><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
      {err && <div className="error-box" role="alert">{err}</div>}
      <button className="btn primary" disabled={busy}>{busy ? "Entrando…" : "Entrar"}</button>
      <p className="muted small">Usuarios de demostración: admin@, analista@ y observador@satgrd.local (contraseña definida en DEMO_PASSWORD).</p>
    </form>
  </div>;
}
