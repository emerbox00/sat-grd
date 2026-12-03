import { FormEvent, ReactNode, useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth, useRefresh, useTime } from "../context";
import { LEVEL } from "../labels";
import type { Alert, Area, Summary } from "../types";
import { LevelBadge } from "./ui";

const NAV: { to: string; label: string; icon: string }[] = [
  { to: "/", label: "Resumen general", icon: "◧" },
  { to: "/mapa", label: "Mapa global", icon: "◍" },
  { to: "/areas", label: "Áreas monitoreadas", icon: "▢" },
  { to: "/areas?domain=infraestructura", label: "Infraestructuras", icon: "⌸" },
  { to: "/areas?domain=riesgos", label: "Territorio y riesgos", icon: "⛰" },
  { to: "/areas?domain=agricultura", label: "Agricultura y ganadería", icon: "❦" },
  { to: "/areas?domain=urbano", label: "Ciudades", icon: "▦" },
  { to: "/captura", label: "Captura en campo", icon: "◉" },
  { to: "/alertas", label: "Alertas", icon: "⚠" },
  { to: "/planes", label: "Planes de acción", icon: "☑" },
  { to: "/informes", label: "Informes", icon: "⎙" },
  { to: "/fuentes", label: "Fuentes de datos", icon: "⇄" },
  { to: "/indicadores", label: "Indicadores", icon: "ƒ" },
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
    <header className="topbar">
      <button className="hamb" onClick={() => setMenu(!menu)} aria-label="Menú">☰</button>
      <Link to="/" className="brand"><span className="logo" aria-hidden>◐</span>TERRASCOPE</Link>
      <select className="org" aria-label="Organización" value={org} onChange={() => {}}><option>{org}</option></select>
      <form className="search" onSubmit={search} role="search">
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
      <Link to="/fuentes" className="datastate" title="Estado de las fuentes de datos">
        {summary ? `Fuentes ${summary.fuentes.conectadas}/${summary.fuentes.total} verificadas` : "Fuentes…"}
      </Link>
      <div className="notif">
        <button className="btn ghost" onClick={() => setOpenN(!openN)} aria-label={`${notif.length} alertas nuevas`}>🔔<span className="count">{notif.length}</span></button>
        {openN && <div className="dropdown right" onMouseLeave={() => setOpenN(false)}>
          <h4>Alertas nuevas sin revisar</h4>
          {notif.length === 0 ? <p className="muted small">No hay alertas nuevas.</p> : notif.slice(0, 8).map((a) =>
            <button key={a.id} onClick={() => { setOpenN(false); nav(`/alertas/${a.id}`); }}><LevelBadge level={a.level} /> {a.title}</button>)}
          <Link to="/alertas" onClick={() => setOpenN(false)} className="small">Ver todas</Link>
        </div>}
      </div>
      <div className="profile">
        <span title={user?.email}>{user?.name} · <i>{user?.role}</i></span>
        <button className="btn sm" onClick={logout}>Salir</button>
      </div>
    </header>
    <nav className="sidebar" onClick={() => setMenu(false)}>
      {NAV.map((n) => <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive && !n.to.includes("?") ? "on" : "")}>
        <span aria-hidden>{n.icon}</span>{n.label}</NavLink>)}
      {summary && <div className="side-sum">
        {Object.entries(summary.alertas_activas).reverse().map(([k, v]) => <div key={k}><span>{LEVEL[k]}</span><b>{v}</b></div>)}
      </div>}
      <a href="/verificador.html" target="_blank" rel="noopener"><span aria-hidden>✓</span>Verificador público</a>
      <div className="side-foot">Fase 1b · v0.2.0</div>
    </nav>
    <main className="content">{children}</main>
  </div>;
}
