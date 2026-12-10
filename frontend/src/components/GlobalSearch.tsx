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

type Scope = "todo" | "areas" | "lugares" | "coordenadas" | "alertas";
type Place = { name: string; lat: number; lon: number };
const SCOPES: { k: Scope; label: string; ph: string }[] = [
  { k: "todo", label: L("Todo", "All"), ph: L("Área, lugar, alerta o coordenadas", "Area, place, alert or coordinates") },
  { k: "areas", label: L("Áreas", "Areas"), ph: L("Nombre o código del área (AR-…)", "Area name or code (AR-…)") },
  { k: "lugares", label: L("Lugares", "Places"), ph: L("Municipio, playa, río o dirección", "Town, beach, river or address") },
  { k: "coordenadas", label: L("Coordenadas", "Coordinates"), ph: L(`11.2452, -73.5551  o  11°14'43" N 73°33'18" O`, `11.2452, -73.5551  or  11°14'43" N 73°33'18" W`) },
  { k: "alertas", label: L("Alertas", "Alerts"), ph: L("Código (AL-…), título o área", "Code (AL-…), title or area") },
];

export default function GlobalSearch() {
  const nav = useNavigate();
  const [scope, setScope] = useState<Scope>("todo");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [areas, setAreas] = useState<Area[] | null>(null);
  const [alerts, setAlerts] = useState<Alert[] | null>(null);
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [placeErr, setPlaceErr] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const box = useRef<HTMLFormElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const coords = scope === "todo" || scope === "coordenadas" ? parseCoords(q) : null;
  const want = (s: Scope) => scope === "todo" || scope === s;

  // Áreas y alertas mientras se escribe.
  useEffect(() => {
    setPlaces(null); setPlaceErr(null);
    const text = q.trim();
    if (text.length < 2 || coords) { setAreas(null); setAlerts(null); return; }
    const id = window.setTimeout(async () => {
      const [a, al] = await Promise.all([
        want("areas") ? api.get<Area[]>(`/areas?q=${encodeURIComponent(text)}`).catch(() => []) : Promise.resolve(null),
        want("alertas") ? api.get<Alert[]>(`/alerts?q=${encodeURIComponent(text)}&limit=6`).catch(() => []) : Promise.resolve(null),
      ]);
      setAreas(a); setAlerts(al); setOpen(true);
    }, 250);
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

  const go = (to: string) => { setOpen(false); nav(to); };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const text = q.trim();
    if (!text) return;
    if (coords) return go(`/mapa?lat=${coords[0]}&lon=${coords[1]}`);
    if (scope === "coordenadas") { setOpen(true); return; }
    setOpen(true);
    if (!want("lugares")) return;
    setSearching(true);
    try { setPlaces(await api.get<Place[]>(`/geocode?q=${encodeURIComponent(text)}`)); setPlaceErr(null); }
    catch (err) { setPlaces([]); setPlaceErr((err as Error).message); }
    finally { setSearching(false); }
  };

  const ph = SCOPES.find((s) => s.k === scope)!.ph;
  const none = (x: unknown[] | null) => x !== null && x.length === 0;
  const text = q.trim();
  return <form ref={box} className="search" onSubmit={submit} role="search">
    <select className="search-scope" value={scope} onChange={(e) => { setScope(e.target.value as Scope); input.current?.focus(); }} aria-label={L("Qué buscar", "What to search")}>
      {SCOPES.map((s) => <option key={s.k} value={s.k}>{s.label}</option>)}
    </select>
    <div className="search-field">
      <Search size={15} className="search-ico" aria-hidden />
      <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => text && setOpen(true)} placeholder={ph} title={ph} aria-label={L("Búsqueda global", "Global search")} />
      <button type="submit" className="search-go" disabled={searching} aria-label={L("Buscar", "Search")}><span className="search-go-t">{searching ? L("Buscando…", "Searching…") : L("Buscar", "Search")}</span><ArrowRight size={16} className="search-go-i" aria-hidden /></button>
    </div>
    {open && text && <div className="dropdown search-res">
      {coords && <><h4><Crosshair size={13} aria-hidden /> {L("Coordenadas", "Coordinates")}</h4>
        <button type="button" onClick={() => go(`/mapa?lat=${coords[0]}&lon=${coords[1]}`)}>{L("Ir a este punto en el mapa", "Go to this point on the map")} · <span className="mono">{fmtCoords(coords)}</span></button></>}
      {scope === "coordenadas" && !coords && <p className="muted small">{L(`No se reconocen como coordenadas. Escriba latitud y longitud, por ejemplo 11.2452, -73.5551 o 11°14'43" N 73°33'18" O.`, `Not recognised as coordinates. Type latitude and longitude, for example 11.2452, -73.5551 or 11°14'43" N 73°33'18" W.`)}</p>}
      {areas && areas.length > 0 && <><h4><MapPinned size={13} aria-hidden /> {L("Áreas", "Areas")}</h4>{areas.slice(0, 6).map((a) =>
        <button type="button" key={a.id} onClick={() => go(`/areas/${a.id}`)}><span className="mono muted">{a.code}</span> {a.name}</button>)}</>}
      {alerts && alerts.length > 0 && <><h4><Bell size={13} aria-hidden /> {L("Alertas", "Alerts")}</h4>{alerts.map((a) =>
        <button type="button" key={a.id} onClick={() => go(`/alertas/${a.id}`)}><LevelBadge level={a.level} /> {a.title}<small className="muted"> · {a.area_name}</small></button>)}</>}
      {want("lugares") && !coords && <><h4><Globe2 size={13} aria-hidden /> {L("Lugares", "Places")}</h4>
        {places === null ? <p className="muted small">{searching ? L("Buscando en el mapa…", "Searching the map…") : L("Pulse «Buscar» o Enter para buscar este lugar en el mapa.", "Press “Search” or Enter to look up this place on the map.")}</p>
          : placeErr ? <p className="muted small">{placeErr}</p>
          : places.length === 0 ? <p className="muted small">{L("Ningún lugar con ese nombre.", "No place with that name.")}</p>
          : places.map((p, i) => <button type="button" key={i} onClick={() => go(`/mapa?lat=${p.lat}&lon=${p.lon}`)}>{p.name}</button>)}</>}
      {!coords && scope !== "coordenadas" && none(areas) && none(alerts) && scope !== "lugares" && scope !== "todo" && <p className="muted small">{L("Sin resultados.", "No results.")}</p>}
    </div>}
  </form>;
}
