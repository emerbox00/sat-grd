import { FormEvent, ReactNode, useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth, useRefresh, useTime } from "../context";
import { LEVEL } from "../labels";
import type { Alert, Area, Summary } from "../types";
import { Bell, Building2, Camera, ClipboardCheck, Database, FileText, LayoutGrid, LogOut, Map as MapIcon, Moon, Mountain, Search, ShieldCheck, SquareStack, Sprout, Sun, TriangleAlert, Waypoints, Sigma, type LucideIcon } from "lucide-react";
import { useTheme } from "../theme";
import Logo from "./Logo";
import { LevelBadge } from "./ui";

type NavItem = { to: string; label: string; icon: LucideIcon; tone?: string };
const NAV: { group?: string; items: NavItem[] }[] = [
  { items: [
    { to: "/", label: "Resumen general", icon: LayoutGrid },
    { to: "/mapa", label: "Mapa global", icon: MapIcon },
    { to: "/areas", label: "Áreas monitoreadas", icon: SquareStack },
  ] },
  { group: "Dominios", items: [
    { to: "/areas?domain=infraestructura", label: "Infraestructuras", icon: Waypoints, tone: "infra" },
    { to: "/areas?domain=riesgos", label: "Territorio y riesgos", icon: Mountain, tone: "riesgos" },
    { to: "/areas?domain=agricultura", label: "Agricultura y ganadería", icon: Sprout, tone: "agri" },
    { to: "/areas?domain=urbano", label: "Ciudades", icon: Building2, tone: "urbano" },
  ] },
  { group: "Operación", items: [
    { to: "/captura", label: "Captura en campo", icon: Camera },
    { to: "/alertas", label: "Alertas", icon: TriangleAlert },
    { to: "/planes", label: "Planes de acción", icon: ClipboardCheck },
    { to: "/informes", label: "Informes", icon: FileText },
  ] },
  { group: "Datos", items: [
    { to: "/fuentes", label: "Fuentes de datos", icon: Database },
    { to: "/indicadores", label: "Indicadores", icon: Sigma },
  ] },
];

export default function Layout({ children }: { children: ReactNode }) {
  const { user, org, logout } = useAuth();
  const { from, to, setRange } = useTime();
  const { tick } = useRefresh();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [results, setResults] = useState<{ areas: Area[]; places: { name: string; lat: number; lon: number }[]; error?: string } | null>(null);
  const [notif, setNotif] = useState<Alert[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [openN, setOpenN] = useState(false);
  const [menu, setMenu] = useState(false);
  const [theme, setTheme] = useTheme();

  useEffect(() => {
    api.get<Alert[]>("/alerts?status=nueva").then(setNotif).catch(() => setNotif([]));
    api.get<Summary>("/dashboard/summary").then(setSummary).catch(() => setSummary(null));
  }, [tick]);

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    const areas = await api.get<Area[]>(`/areas?q=${encodeURIComponent(q)}`).catch(() => []);
    try {
      const places = await api.get<{ name: string; lat: number; lon: number }[]>(`/geocode?q=${encodeURIComponent(q)}`);
      setResults({ areas, places });
    } catch (err) { setResults({ areas, places: [], error: (err as Error).message }); }
  };

  return <div className={`shell ${menu ? "menu-open" : ""}`}>
    <div className="status-strip" role="status">
      <span className="live"><span className="live-dot" aria-hidden />Datos en vivo · Caribe colombiano</span>
      {summary && <span>Fuentes verificadas {summary.fuentes.conectadas}/{summary.fuentes.total}</span>}
      {summary && <span>Alertas abiertas {Object.values(summary.alertas_activas).reduce((a, b) => a + b, 0)}</span>}
      <span className="ver">v0.3.0</span>
    </div>
    <header className="topbar">
      <button className="hamb" onClick={() => setMenu(!menu)} aria-label="Menú">☰</button>
      <Link to="/" className="brand" aria-label="SAT-GRD, inicio"><Logo size={26} /></Link>
      <select className="org" aria-label="Organización" value={org} onChange={() => {}}><option>{org}</option></select>
      <form className="search" onSubmit={search} role="search">
        <Search size={15} className="search-ico" aria-hidden />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar área, lugar o «lat, lon»" aria-label="Búsqueda global" />
        {results && <div className="dropdown" onMouseLeave={() => setResults(null)}>
          {results.areas.length > 0 && <><h4>Áreas</h4>{results.areas.slice(0, 6).map((a) => <button type="button" key={a.id} onClick={() => { setResults(null); nav(`/areas/${a.id}`); }}>{a.code} · {a.name}</button>)}</>}
          <h4>Lugares</h4>
          {results.error ? <p className="muted small">{results.error}</p> : results.places.length === 0 ? <p className="muted small">Sin resultados</p> :
            results.places.map((p, i) => <button type="button" key={i} onClick={() => { setResults(null); nav(`/mapa?lat=${p.lat}&lon=${p.lon}`); }}>{p.name}</button>)}
        </div>}
      </form>
      <div className="timesel" title="Ventana temporal global: filtra series y alertas">
        <input type="date" value={from} onChange={(e) => setRange(e.target.value, to)} aria-label="Desde" />
        <span>→</span>
        <input type="date" value={to} onChange={(e) => setRange(from, e.target.value)} aria-label="Hasta" />
        {(from || to) && <button className="btn sm" onClick={() => setRange("", "")}>Todo</button>}
      </div>
      <div className="notif">
        <button className="btn ghost icon" onClick={() => setOpenN(!openN)} aria-label={`${notif.length} alertas nuevas`}><Bell size={18} />{notif.length > 0 && <span className="count">{notif.length}</span>}</button>
        {openN && <div className="dropdown right" onMouseLeave={() => setOpenN(false)}>
          <h4>Alertas nuevas sin revisar</h4>
          {notif.length === 0 ? <p className="muted small">No hay alertas nuevas.</p> : notif.slice(0, 8).map((a) =>
            <button key={a.id} onClick={() => { setOpenN(false); nav(`/alertas/${a.id}`); }}><LevelBadge level={a.level} /> {a.title}</button>)}
          <Link to="/alertas" onClick={() => setOpenN(false)} className="small">Ver todas</Link>
        </div>}
      </div>
      <button className="btn ghost icon" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
        aria-label={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"} title={theme === "dark" ? "Tema claro" : "Tema oscuro"}>
        {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
      </button>
      <div className="profile">
        <span className="who" title={user?.email}><b>{user?.name}</b><small>{user?.role}</small></span>
        <button className="btn ghost icon" onClick={logout} aria-label="Salir" title="Salir"><LogOut size={17} /></button>
      </div>
    </header>
    <nav className="sidebar" onClick={() => setMenu(false)}>
      {NAV.map((g, i) => <div key={i} className="nav-group">
        {g.group && <div className="nav-h">{g.group}</div>}
        {g.items.map((n) => <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive && !n.to.includes("?") ? "on" : "")}>
          <n.icon size={16} className={n.tone ? `ico tone-${n.tone}` : "ico"} aria-hidden />{n.label}</NavLink>)}
      </div>)}
      {summary && <div className="side-sum">
        {Object.entries(summary.alertas_activas).reverse().map(([k, v]) => <div key={k}><span>{LEVEL[k]}</span><b>{v}</b></div>)}
      </div>}
      <a href="/verificador.html" target="_blank" rel="noopener"><ShieldCheck size={16} className="ico" aria-hidden />Verificador público</a>
      <div className="side-foot">Fase 1c · v0.3.0</div>
    </nav>
    <main className="content">{children}</main>
  </div>;
}
