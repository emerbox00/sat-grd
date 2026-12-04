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
import Login from "./pages/Login";
import NewSites from "./pages/NewSites";
import PlanDetail from "./pages/PlanDetail";
import Plans from "./pages/Plans";
import Reports from "./pages/Reports";
import Sources from "./pages/Sources";
import "./styles.css";
import { registerSW } from "virtual:pwa-register";
import { applyTheme, storedTheme } from "./theme";

registerSW({ immediate: true });
applyTheme(storedTheme());

function Gate() {
  const { user, ready } = useAuth();
  const { pathname } = useLocation();
  if (!ready) return <Loading label={L("Iniciando SAT-GRD…", "Starting SAT-GRD…")} />;
  if (pathname.startsWith("/captura")) return <CapturePage />;
  if (!user) return <Login />;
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
      <Route path="/planes" element={<Plans />} />
      <Route path="/planes/:id" element={<PlanDetail />} />
      <Route path="/informes" element={<Reports />} />
      <Route path="/fuentes" element={<Sources />} />
      <Route path="/indicadores" element={<Catalog />} />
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
