import { FormEvent, useState } from "react";
import InstallButton from "../components/InstallButton";
import ModuleEntry, { type ModuleId } from "../components/ModuleEntry";
import { L } from "../i18n";
import { useAuth } from "../context";

export default function Login({ module = "observar" }: { module?: ModuleId }) {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await login(email, password); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  return <ModuleEntry id={module}>
    <form onSubmit={submit} className="me-card">
      <div className="row between"><h2>{L("Iniciar sesión", "Sign in")}</h2>{module === "capturar" && <InstallButton />}</div>
      <label className="field"><span>{L("Correo", "Email")}</span><input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
      <label className="field"><span>{L("Contraseña", "Password")}</span><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
      {err && <div className="error-box" role="alert">{err}</div>}
      <button className="btn primary" disabled={busy}>{busy ? L("Entrando…", "Signing in…") : L("Entrar", "Sign in")}</button>
      <p className="small me-alt"><a href={module === "capturar" ? "/revisar?modulo=capturar" : "/revisar"}>{module === "capturar" ? L("Probar sin cuenta", "Try it without an account") : L("Entrar a mirar, sin cuenta", "Look around without an account")} →</a></p>
      <p className="small me-alt">{L("¿No tiene cuenta?", "No account?")} <a href={`/registro?modulo=${module}`}>{L("Crear una cuenta", "Create an account")}</a></p>
      <p className="small muted">{L("Si olvidó la contraseña, pídale una temporal al administrador.", "If you forgot your password, ask the administrator for a temporary one.")} <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a></p>
    </form>
  </ModuleEntry>;
}
