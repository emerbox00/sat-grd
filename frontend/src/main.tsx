import { L } from "./i18n";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { AuthProvider, RefreshProvider, TimeProvider, useAuth } from "./context";
import AlertDetail from "./pages/AlertDetail";
import Alerts from "./pages/Alerts";
import AreaDetail from "./pages/AreaDetail";
import AreaNew from "./pages/AreaNew";
import Areas from "./pages/Areas";
import CapturePage from "./pages/Capture";
import Catalog from "./pages/Catalog";
import Dashboard from "./pages/Dashboard";
import GlobalMap from "./pages/GlobalMap";
import About from "./pages/About";
import Account from "./pages/Account";
import Guide from "./pages/Guide";
import Home from "./pages/Home";
import Login from "./pages/Login";
import People from "./pages/People";
import Privacy from "./pages/Privacy";
import Register from "./pages/Register";
import ModuleEntry from "./components/ModuleEntry";
import NewSites from "./pages/NewSites";
import Sources from "./pages/Sources";
import "./styles.css";
import { registerSW } from "virtual:pwa-register";
import { applyTheme, storedTheme } from "./theme";

registerSW({ immediate: true });
applyTheme(storedTheme());

/** Cuenta sin ningún rol activo (por ejemplo, si administración se los quitó). */
function Waiting() {
  const { user, logout } = useAuth();
  return <ModuleEntry id="observar"><div className="me-card">
    <h2>{L("Su cuenta no tiene un rol activo", "Your account has no active role")}</h2>
    <p>{L(`Hola, ${user!.name}. Para entrar a OBSERVAR o a CAPTURAR, su cuenta necesita el rol de observador o el de capturador.`, `Hello, ${user!.name}. To enter OBSERVE or CAPTURE your account needs the observer or the capturer role.`)}</p>
    <p className="muted small">{L("Escriba al administrador para que se lo asigne.", "Ask the administrator to assign it.")}</p>
    <button className="btn" onClick={logout}>{L("Salir", "Sign out")}</button>
  </div></ModuleEntry>;
}

function OnlyCapture() {
  const { user, logout } = useAuth();
  return <ModuleEntry id="observar"><div className="me-card">
    <h2>{L("Su cuenta es de capturador", "Your account is a capturer account")}</h2>
    <p>{L(`Hola, ${user!.name}. Con su rol se toman fotos en CAPTURAR.`, `Hello, ${user!.name}. With your role you take photos in CAPTURE.`)}{(user!.pending_roles ?? []).includes("observador") && L(" Su solicitud para ser observador está en revisión.", " Your request to be an observer is under review.")}</p>
    <a className="btn primary" href="/captura">{L("Ir a CAPTURAR", "Go to CAPTURE")}</a>
    <a className="small" href="/cuenta">{L("Mi cuenta", "My account")}</a>
    <button className="btn" onClick={logout}>{L("Salir", "Sign out")}</button>
  </div></ModuleEntry>;
}

/** Enlace directo para quien revisa el sistema: entra sin cuenta, en modo de solo lectura. */
function Visit() {
  const { user, visit } = useAuth();
  const [err, setErr] = React.useState<string | null>(null);
  const started = React.useRef(false);
  const go = React.useCallback(() => { setErr(null); visit().catch((e: Error) => setErr(e.message)); }, [visit]);
  React.useEffect(() => { if (!user && !started.current) { started.current = true; go(); } }, [user, go]);
  const toCapture = new URLSearchParams(location.search).get("modulo") === "capturar";
  if (user) return <Navigate to={toCapture ? "/captura" : "/"} replace />;
  if (!err) return <Loading label={L("Abriendo el acceso de revisión…", "Opening reviewer access…")} />;
  return <ModuleEntry id="observar"><div className="me-card">
    <h2>{L("No se pudo abrir el acceso de revisión", "Reviewer access could not be opened")}</h2>
    <div className="error-box" role="alert">{err}</div>
    <button className="btn primary" onClick={go}>{L("Intentar de nuevo", "Try again")}</button>
    <a className="small" href="/verificador.html">{L("Ir a VERIFICAR, que no necesita cuenta", "Go to VERIFY, which needs no account")}</a>
  </div></ModuleEntry>;
}

function Gate() {
  const { user, ready } = useAuth();
  const { pathname } = useLocation();
  if (!ready) return <Loading label={L("Iniciando SAT-GRD…", "Starting SAT-GRD…")} />;
  if (pathname.startsWith("/privacidad")) return <Privacy />;
  if (pathname.startsWith("/acerca")) return <About />;
  if (pathname.startsWith("/guia")) return <Guide />;
  if (pathname.startsWith("/registro")) {
    if (user) return <Navigate to={new URLSearchParams(location.search).get("modulo") === "capturar" ? "/captura" : "/"} />;
    return <Register module={new URLSearchParams(location.search).get("modulo") === "capturar" ? "capturar" : "observar"} />;
  }
  if (pathname.startsWith("/revisar")) return <Visit />;
  if (pathname.startsWith("/captura")) return <CapturePage />;
  // Sin sesión, la dirección principal presenta el sistema y deja elegir el módulo.
  if (!user && pathname === "/") return <Home />;
  if (!user) return <Login />;
  if (pathname === "/observar") return <Navigate to="/" replace />;
  const roles = user.roles ?? [];
  if (!roles.length) return <Waiting />;
  // Solo capturador: su lugar es CAPTURAR; OBSERVAR muestra datos que su rol no necesita.
  if (!roles.some((r) => r !== "capturador") && !pathname.startsWith("/cuenta")) return <OnlyCapture />;
  return <Layout>
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/mapa" element={<GlobalMap />} />
      <Route path="/areas" element={<Areas />} />
      <Route path="/areas/nueva" element={<AreaNew />} />
      <Route path="/sitios-nuevos" element={<NewSites />} />
      <Route path="/areas/:id" element={<AreaDetail />} />
      <Route path="/alertas" element={<Alerts />} />
      <Route path="/alertas/:id" element={<AlertDetail />} />
      <Route path="/fuentes" element={<Sources />} />
      <Route path="/indicadores" element={<Catalog />} />
      <Route path="/personas" element={<People />} />
      <Route path="/cuenta" element={<Account />} />
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  </Layout>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider><TimeProvider><RefreshProvider><Gate /></RefreshProvider></TimeProvider></AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
