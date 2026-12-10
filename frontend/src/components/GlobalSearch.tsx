import { FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Bell, Crosshair, Globe2, MapPinned, Search } from "lucide-react";
import { api } from "../api";
import { fmtCoords, parseCoords } from "../coords";
import { L } from "../i18n";
import { LevelBadge } from "./ui";
import type { Alert, Area } from "../types";

/** Buscador de la barra superior. Se puede buscar de cinco maneras, y cada una tiene su ejemplo:
 *  todo junto, áreas (nombre o código), lugares del mapa, coordenadas (decimales o grados-minutos-segundos)
 *  y alertas (código, título o área). Áreas y alertas aparecen mientras se escribe; los lugares se consultan
 *  a un servicio externo y por eso esperan a «Buscar» o Enter. */

export type Scope = "todo" | "areas" | "lugares" | "coordenadas" | "alertas";
type Place = { name: string; detalle?: string; lat: number; lon: number; bbox?: number[] | null };
/** Lo que se eligió en el buscador. `q` es el texto escrito, para heredarlo en otra pantalla. */
export type Pick =
  | { kind: "area"; area: Area }
  | { kind: "alert"; alert: Alert }
  | { kind: "place"; q: string; name: string; lat: number; lon: number; bbox?: number[] | null };
const SCOPES: { k: Scope; label: string; ph: string }[] = [
  { k: "todo", label: L("Todo", "All"), ph: L("Área, lugar, alerta o coordenadas", "Area, place, alert or coordinates") },
  { k: "areas", label: L("Áreas", "Areas"), ph: L("Nombre o código del área (AR-…)", "Area name or code (AR-…)") },
  { k: "lugares", label: L("Lugares", "Places"), ph: L("Municipio, playa, río o dirección", "Town, beach, river or address") },
  { k: "coordenadas", label: L("Coordenadas", "Coordinates"), ph: L(`11.2452, -73.5551  o  11°14'43" N 73°33'18" O`, `11.2452, -73.5551  or  11°14'43" N 73°33'18" W`) },
  { k: "alertas", label: L("Alertas", "Alerts"), ph: L("Código (AL-…), título o área", "Code (AL-…), title or area") },
];

/** El buscador, reutilizable: `scopes` dice qué maneras de buscar se ofrecen, `onPick` qué hacer con lo elegido,
 *  `initial` permite llegar con una búsqueda ya escrita (heredada de otra pantalla) y `near` da prioridad a los
 *  lugares cercanos al mapa que se está viendo. */
export function SearchBox({ scopes = ["todo", "areas", "lugares", "coordenadas", "alertas"], onPick, initial = "", near, className = "" }:
  { scopes?: Scope[]; onPick: (p: Pick) => void; initial?: string; near?: { lat: number; lon: number } | null; className?: string }) {
  const [scope, setScope] = useState<Scope>(scopes[0]);
  const [q, setQ] = useState(initial);
  const [sugs, setSugs] = useState<Place[] | null>(null);
  const [open, setOpen] = useState(false);
  const [areas, setAreas] = useState<Area[] | null>(null);
  const [alerts, setAlerts] = useState<Alert[] | null>(null);
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [placeErr, setPlaceErr] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const box = useRef<HTMLFormElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const coords = scope === "todo" || scope === "coordenadas" ? parseCoords(q) : null;
  const want = (s: Scope) => scopes.includes(s) && (scope === "todo" || scope === s);

  // Áreas y alertas mientras se escribe.
  useEffect(() => {
    setPlaces(null); setPlaceErr(null);
    const text = q.trim();
    if (text.length < 2 || coords) { setAreas(null); setAlerts(null); setSugs(null); return; }
    if (text === initial.trim() && !open) return; // búsqueda heredada: no abrir la lista sola
    const id = window.setTimeout(async () => {
      const nearQ = near ? `&lat=${near.lat.toFixed(3)}&lon=${near.lon.toFixed(3)}` : "";
      const [a, al, sg] = await Promise.all([
        want("areas") ? api.get<Area[]>(`/areas?q=${encodeURIComponent(text)}`).catch(() => []) : Promise.resolve(null),
        want("alertas") ? api.get<Alert[]>(`/alerts?q=${encodeURIComponent(text)}&limit=6`).catch(() => []) : Promise.resolve(null),
        // Sugerencias de lugares mientras se escribe, desde la tercera letra.
        want("lugares") && text.length >= 3 ? api.get<Place[]>(`/geocode/sugerencias?q=${encodeURIComponent(text)}${nearQ}`).catch(() => []) : Promise.resolve(null),
      ]);
      setAreas(a); setAlerts(al); setSugs(sg); setOpen(true);
    }, 300);
    return () => clearTimeout(id);
  }, [q, scope]); // eslint-disable-line react-hooks/exhaustive-deps

  // Se cierra al elegir, al tocar fuera o con Esc.
  useEffect(() => {
    if (!open) return;
    const out = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", esc); };
  }, [open]);

  const pick = (p: Pick) => { setOpen(false); onPick(p); };
  // Se hereda el nombre del lugar elegido, no lo que se alcanzó a escribir.
  const pickPlace = (p: Place) => pick({ kind: "place", q: p.name, name: p.name, lat: p.lat, lon: p.lon, bbox: p.bbox });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const text = q.trim();
    if (!text) return;
    if (coords) return pick({ kind: "place", q: text, name: fmtCoords(coords), lat: coords[0], lon: coords[1] });
    if (scope === "coordenadas") { setOpen(true); return; }
    setOpen(true);
    if (!want("lugares")) return;
    setSearching(true);
    try { setPlaces(await api.get<Place[]>(`/geocode?q=${encodeURIComponent(text)}`)); setPlaceErr(null); }
    catch (err) { setPlaces([]); setPlaceErr((err as Error).message); }
    finally { setSearching(false); }
  };

  const ph = scope === "todo" && !scopes.includes("alertas") ? L("Lugar, área o coordenadas", "Place, area or coordinates") : SCOPES.find((s) => s.k === scope)!.ph;
  const none = (x: unknown[] | null) => x !== null && x.length === 0;
  const text = q.trim();
  return <form ref={box} className={`search ${className}`} onSubmit={submit} role="search">
    <select className="search-scope" value={scope} onChange={(e) => { setScope(e.target.value as Scope); input.current?.focus(); }} aria-label={L("Qué buscar", "What to search")}>
      {SCOPES.filter((s) => scopes.includes(s.k)).map((s) => <option key={s.k} value={s.k}>{s.label}</option>)}
    </select>
    <div className="search-field">
      <Search size={15} className="search-ico" aria-hidden />
      <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => text && setOpen(true)} placeholder={ph} title={ph} aria-label={L("Búsqueda global", "Global search")} />
      <button type="submit" className="search-go" disabled={searching} aria-label={L("Buscar", "Search")}><span className="search-go-t">{searching ? L("Buscando…", "Searching…") : L("Buscar", "Search")}</span><ArrowRight size={16} className="search-go-i" aria-hidden /></button>
    </div>
    {open && text && <div className="dropdown search-res">
      {coords && <><h4><Crosshair size={13} aria-hidden /> {L("Coordenadas", "Coordinates")}</h4>
        <button type="button" onClick={() => pick({ kind: "place", q: text, name: fmtCoords(coords), lat: coords[0], lon: coords[1] })}>{L("Ir a este punto en el mapa", "Go to this point on the map")} · <span className="mono">{fmtCoords(coords)}</span></button></>}
      {scope === "coordenadas" && !coords && <p className="muted small">{L(`No se reconocen como coordenadas. Escriba latitud y longitud, por ejemplo 11.2452, -73.5551 o 11°14'43" N 73°33'18" O.`, `Not recognised as coordinates. Type latitude and longitude, for example 11.2452, -73.5551 or 11°14'43" N 73°33'18" W.`)}</p>}
      {areas && areas.length > 0 && <><h4><MapPinned size={13} aria-hidden /> {L("Áreas", "Areas")}</h4>{areas.slice(0, 6).map((a) =>
        <button type="button" key={a.id} onClick={() => pick({ kind: "area", area: a })}><span className="mono muted">{a.code}</span> {a.name}</button>)}</>}
      {alerts && alerts.length > 0 && <><h4><Bell size={13} aria-hidden /> {L("Alertas", "Alerts")}</h4>{alerts.map((a) =>
        <button type="button" key={a.id} onClick={() => pick({ kind: "alert", alert: a })}><LevelBadge level={a.level} /> {a.title}<small className="muted"> · {a.area_name}</small></button>)}</>}
      {want("lugares") && !coords && <><h4><Globe2 size={13} aria-hidden /> {L("Lugares", "Places")}</h4>
        {places === null ? <>
            {sugs && sugs.map((p, i) => <button type="button" key={`s${i}`} onClick={() => pickPlace(p)}>{p.name}{p.detalle && <small className="muted"> · {p.detalle}</small>}</button>)}
            <p className="muted small">{searching ? L("Buscando en el mapa…", "Searching the map…") : sugs && sugs.length ? L("¿No está? Pulse «Buscar» o Enter para ver más lugares.", "Not there? Press “Search” or Enter for more places.") : L("Pulse «Buscar» o Enter para buscar este lugar en el mapa.", "Press “Search” or Enter to look up this place on the map.")}</p></>
          : placeErr ? <p className="muted small">{placeErr}</p>
          : places.length === 0 ? <p className="muted small">{L("Ningún lugar con ese nombre.", "No place with that name.")}</p>
          : places.map((p, i) => <button type="button" key={i} onClick={() => pickPlace(p)}>{p.name}</button>)}</>}
      {!coords && scope !== "coordenadas" && none(areas) && (none(alerts) || alerts === null) && scope !== "lugares" && scope !== "todo" && <p className="muted small">{L("Sin resultados.", "No results.")}</p>}
    </div>}
  </form>;
}

/** El buscador de la barra superior: áreas y alertas se abren; lugares y coordenadas llevan al mapa global con la
 *  búsqueda en la dirección, para que «Nueva área» la herede. */
export default function GlobalSearch() {
  const nav = useNavigate();
  return <SearchBox onPick={(p) => {
    if (p.kind === "area") return nav(`/areas/${p.area.id}`);
    if (p.kind === "alert") return nav(`/alertas/${p.alert.id}`);
    const b = p.bbox ? `&bbox=${p.bbox.map((v) => v.toFixed(5)).join(",")}` : "";
    nav(`/mapa?lat=${p.lat}&lon=${p.lon}&q=${encodeURIComponent(p.q)}${b}`);
  }} />;
}
