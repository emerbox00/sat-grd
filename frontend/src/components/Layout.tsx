import { ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth, useRefresh, useTime } from "../context";
import { DOMAIN, LEVEL, fmtDate } from "../labels";
import type { Alert, Summary } from "../types";
import { MapPinPlus, Bell, Camera, Database, LayoutGrid, LogOut, Map as MapIcon, Moon, ShieldCheck, SquareStack, Sun, TriangleAlert, Sigma, UserRound, Users, Info, BookOpen, type LucideIcon } from "lucide-react";
import { DOMAIN_ICON, DOMAIN_INFO, DOMAIN_ORDER } from "../domains";
import { useTheme } from "../theme";
import { L, lang } from "../i18n";
import Logo from "./Logo";
import HelpButton from "./HelpPanel";
import GlobalSearch from "./GlobalSearch";
import { LangSwitch, ModuleSwitch } from "./ModuleEntry";
import { HoverTip, LevelBadge } from "./ui";
import { roleName } from "../pages/Account";

type NavItem = { to: string; label: string; icon: LucideIcon; tone?: string; count?: "loose" | "people"; admin?: boolean };
const NAV: { group?: string; items: NavItem[] }[] = [
  { items: [
    { to: "/", label: L("Resumen general", "Overview"), icon: LayoutGrid },
    { to: "/mapa", label: L("Mapa global", "Global map"), icon: MapIcon },
    { to: "/areas", label: L("Áreas monitoreadas", "Monitored areas"), icon: SquareStack },
  ] },
  { group: L("Dominios", "Domains"), items: [
    // Los mismos dominios, en el mismo orden, con los mismos nombres e íconos que el selector de Áreas y el de Nueva área.
    ...DOMAIN_ORDER.map((d) => ({ to: `/areas?domain=${d}`, label: DOMAIN[d], icon: DOMAIN_ICON[d], tone: d })),
  ] },
  { group: L("Operación", "Operations"), items: [
    { to: "/captura", label: L("Capturar en campo", "Capture in the field"), icon: Camera },
    { to: "/sitios-nuevos", label: L("Fotos de sitios nuevos", "New-site photos"), icon: MapPinPlus, count: "loose" },
    { to: "/alertas", label: L("Alertas", "Alerts"), icon: TriangleAlert },
  ] },
  { group: L("Datos", "Data"), items: [
    { to: "/fuentes", label: L("Fuentes de datos", "Data sources"), icon: Database },
    { to: "/indicadores", label: L("Indicadores", "Indicators"), icon: Sigma },
  ] },
  { group: L("Cuentas", "Accounts"), items: [
    { to: "/personas", label: L("Personas", "People"), icon: Users, count: "people", admin: true },
    { to: "/cuenta", label: L("Mi cuenta", "My account"), icon: UserRound },
  ] },
];

/** Páginas que no le sirven a quien solo mira. */
const GUEST_HIDDEN = ["/sitios-nuevos", "/cuenta"];

export default function Layout({ children }: { children: ReactNode }) {
  const { user, org, logout, isAdmin, isGuest } = useAuth();
  const [pendingPeople, setPendingPeople] = useState(0);
  // El lugar que se muestra es el del área abierta; fuera de un área no se nombra ninguna región.
  const { pathname } = useLocation();
  const areaId = /^\/areas\/([0-9a-f-]{36})/.exec(pathname)?.[1] ?? null;
  const [place, setPlace] = useState<string | null>(null);
  useEffect(() => {
    setPlace(null);
    if (!areaId) return;
    let alive = true;
    api.get<{ lugar: string | null }>(`/areas/${areaId}/lugar?lang=${lang}`).then((r) => { if (alive) setPlace(r.lugar); }).catch(() => {});
    return () => { alive = false; };
  }, [areaId]);
  const { from, to, setRange } = useTime();
  const { tick } = useRefresh();
  const nav = useNavigate();
  const [notif, setNotif] = useState<Alert[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loose, setLoose] = useState(0);
  const [openN, setOpenN] = useState(false);
  const notifBox = useRef<HTMLDivElement>(null);
  // El panel de la campana se cierra al elegir, al tocar fuera o con Esc; no al mover el mouse.
  useEffect(() => {
    if (!openN) return;
    const out = (e: PointerEvent) => { if (!notifBox.current?.contains(e.target as Node)) setOpenN(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpenN(false); };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", esc); };
  }, [openN]);
  const [menu, setMenu] = useState(false);
  const [theme, setTheme] = useTheme();

  useEffect(() => {
    api.get<Alert[]>("/alerts?status=nueva").then(setNotif).catch(() => setNotif([]));
    api.get<Summary>("/dashboard/summary").then(setSummary).catch(() => setSummary(null));
    if (!isGuest) api.get<{ total: number }>("/field-captures/loose").then((r) => setLoose(r.total)).catch(() => setLoose(0));
    if (isAdmin) api.get<{ active: boolean; pending_roles: string[] }[]>("/users").then((u) => setPendingPeople(u.filter((x) => x.active && x.pending_roles.length).length)).catch(() => setPendingPeople(0));
  }, [tick, isAdmin, isGuest]);


  return <div className={`shell ${menu ? "menu-open" : ""}`}>
    <div className="status-strip" role="status">
      <ModuleSwitch current="observar" compact />
      <span className="live"><span className="live-dot" aria-hidden />{L("Datos en vivo", "Live data")}{place && <> · {place}</>}</span>
      {summary && <span>{L("Fuentes verificadas", "Verified sources")} {summary.fuentes.conectadas}/{summary.fuentes.total}</span>}
      {summary && <span>{L("Alertas abiertas", "Open alerts")} {Object.values(summary.alertas_activas).reduce((a, b) => a + b, 0)}</span>}
      <LangSwitch />
      <span className="ver">v0.3.0</span>
    </div>
    <header className="topbar">
      <button className="hamb" onClick={() => setMenu(!menu)} aria-label={L("Menú", "Menu")}>☰</button>
      <Link to="/" className="brand" aria-label={L("SAT-GRD, inicio", "SAT-GRD, home")}><Logo size={32} /></Link>
      {/* El nombre de la organización solo se muestra si es otro distinto del sistema; no hay varias entre las cuales elegir. */}
      {org && org.replace(/[\s·-]/g, "").toUpperCase() !== "SATGRD" && <span className="org" title={L("Organización", "Organization")}>{org}</span>}
      <GlobalSearch />
      <div className="timesel" title={L("Ventana temporal global: filtra series y alertas", "Global time window: filters series and alerts")}>
        <input type="date" value={from} onChange={(e) => setRange(e.target.value, to)} aria-label={L("Desde", "From")} />
        <span>→</span>
        <input type="date" value={to} onChange={(e) => setRange(from, e.target.value)} aria-label={L("Hasta", "To")} />
        {(from || to) && <button className="btn sm" onClick={() => setRange("", "")}>{L("Todo", "All")}</button>}
      </div>
      <HelpButton path={pathname} />
      <div className="notif" ref={notifBox}>
        <button className={`notif-btn tip${notif.length ? " has" : ""}`} onClick={() => setOpenN(!openN)} aria-expanded={openN} aria-haspopup="true"
          data-tip={notif.length ? L(`${notif.length} ${notif.length === 1 ? "alerta nueva" : "alertas nuevas"} sin revisar`, `${notif.length} new ${notif.length === 1 ? "alert" : "alerts"} not yet reviewed`) : L("Sin alertas nuevas", "No new alerts")}
          aria-label={notif.length ? L(`${notif.length} alertas nuevas sin revisar`, `${notif.length} new alerts not yet reviewed`) : L("Sin alertas nuevas", "No new alerts")}>
          <Bell size={19} aria-hidden />{notif.length > 0 && <span className="notif-count" aria-hidden>{notif.length > 99 ? "99+" : notif.length}</span>}
        </button>
        {openN && <div className="dropdown right notif-panel" role="dialog" aria-label={L("Alertas nuevas sin revisar", "New alerts not yet reviewed")}>
          <h4>{L("Alertas nuevas sin revisar", "New alerts not yet reviewed")}{notif.length > 0 && <span className="notif-n">{notif.length}</span>}</h4>
          {notif.length === 0 ? <p className="muted small">{L("No hay alertas nuevas. Cuando una cifra pase su umbral, aparecerá aquí.", "No new alerts. When a figure crosses its threshold, it will show up here.")}</p> : notif.slice(0, 8).map((a) =>
            <button key={a.id} className="notif-item" onClick={() => { setOpenN(false); nav(`/alertas/${a.id}`); }}>
              <LevelBadge level={a.level} /><span><b>{a.title}</b><small>{a.area_name}{a.area_name ? " · " : ""}{fmtDate(a.created_at)}</small></span></button>)}
          <Link to="/alertas" onClick={() => setOpenN(false)} className="notif-all">{L("Ver todas las alertas", "See all alerts")} →</Link>
        </div>}
      </div>
      <button className="btn ghost icon" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
        aria-label={theme === "dark" ? L("Cambiar a tema claro", "Switch to light theme") : L("Cambiar a tema oscuro", "Switch to dark theme")} title={theme === "dark" ? L("Tema claro", "Light theme") : L("Tema oscuro", "Dark theme")}>
        {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
      </button>
      <div className="profile">
        {isGuest ? <span className="who"><b>{L("Modo revisión", "Reviewer mode")}</b><small>{L("solo lectura", "read only")}</small></span>
          : <Link to="/cuenta" className="who" title={user?.email}><b>{user?.name}</b><small>{(user?.roles ?? []).map(roleName).join(" · ")}</small></Link>}
        <button className="btn ghost icon" onClick={logout} aria-label={L("Salir", "Sign out")} title={L("Salir", "Sign out")}><LogOut size={17} /></button>
      </div>
    </header>
    <nav className="sidebar" onClick={() => setMenu(false)}>
      {NAV.filter((g) => !isGuest || g.items.some((n) => !n.admin && !GUEST_HIDDEN.includes(n.to))).map((g, i) => <div key={i} className="nav-group">
        {g.group && <div className="nav-h">{g.group}</div>}
        {g.items.filter((n) => (!n.admin || isAdmin) && !(isGuest && GUEST_HIDDEN.includes(n.to))).map((n) => { const link = <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive && !n.to.includes("?") ? "on" : "")}>
          {n.tone ? <span className={`dom-badge bg-${n.tone}`} aria-hidden><n.icon size={15} className="ico" /></span>
            : <n.icon size={16} className="ico" aria-hidden />}{n.label}
          {n.count === "loose" && loose > 0 && <span className="nav-count" aria-label={L(`${loose} pendientes`, `${loose} pending`)}>{loose}</span>}
          {n.count === "people" && pendingPeople > 0 && <span className="nav-count" aria-label={L(`${pendingPeople} solicitudes`, `${pendingPeople} requests`)}>{pendingPeople}</span>}</NavLink>;
          // Cada dominio explica a qué se refiere al pasar el cursor, con el mismo texto del formulario de Nueva área.
          return n.tone && DOMAIN_INFO[n.tone] ? <HoverTip key={n.to} title={n.label} text={DOMAIN_INFO[n.tone].def}>{link}</HoverTip> : link; })}
      </div>)}
      {summary && <div className="side-sum">
        {Object.entries(summary.alertas_activas).reverse().map(([k, v]) => <div key={k}><span>{LEVEL[k]}</span><b>{v}</b></div>)}
      </div>}
      <a href="/verificador.html"><ShieldCheck size={16} className="ico" aria-hidden />{L("Verificar expedientes", "Verify case files")}</a>
      <a href="/guia" target="_blank" rel="noopener"><BookOpen size={16} className="ico" aria-hidden />{L("Guía de uso", "User guide")}</a>
      <a href="/acerca"><Info size={16} className="ico" aria-hidden />{L("Qué es SAT-GRD", "What is SAT-GRD")}</a>
      <div className="side-foot">{L("Fase 1c", "Phase 1c")} · v0.3.0</div>
    </nav>
    <main className="content">
      {isGuest && <p className="guest-bar" role="note">{L("Está en SAT-GRD sin cuenta. Los tres módulos están abiertos:", "You are in SAT-GRD without an account. All three modules are open:")} <b>{L("OBSERVAR", "OBSERVE")}</b> {L("(esta página, solo lectura)", "(this page, read only)")} · <a href="/captura">{L("CAPTURAR", "CAPTURE")}</a> {L("(modo de prueba)", "(trial mode)")} · <a href="/verificador.html">{L("VERIFICAR", "VERIFY")}</a>. {L("Las fotos de campo aparecen cuando alguien las revisó y publicó.", "Field photos appear once someone has reviewed and published them.")}</p>}
      {children}</main>
  </div>;
}
