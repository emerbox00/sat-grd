import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import Logo from "../components/Logo";
import { Capture as Cap, queue, syncPending } from "../capture/queue";
import { newUuid, recordHash } from "../capture/record";
import { useAuth } from "../context";
import { sha256Hex } from "../verify/core";
import type { Area } from "../types";

type AreaLite = { id: string; code: string; name: string; is_simulated: boolean };
type Pos = { lat: number; lon: number; acc: number; at: number };
const MARCA: Record<string, string> = {
  hash_archivo_no_coincide: "la foto que llegó no es la que se resumió en el teléfono",
  hash_registro_no_coincide: "los datos cambiaron entre el teléfono y el servidor",
  hora_dispositivo_en_el_futuro: "la hora del teléfono estaba adelantada",
  sin_precision_gps: "sin precisión de GPS",
};

export default function CapturePage() {
  const { user, canWrite, logout } = useAuth();
  const [online, setOnline] = useState(navigator.onLine);
  const [areas, setAreas] = useState<AreaLite[]>([]);
  const [areaId, setAreaId] = useState("");
  const [photo, setPhoto] = useState<{ file: File; sha: string; at: string; url: string } | null>(null);
  const [pos, setPos] = useState<Pos | null>(null);
  const [gpsErr, setGpsErr] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [items, setItems] = useState<Cap[]>([]);
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const watch = useRef<number | null>(null);

  const reload = useCallback(async () => setItems((await queue.all()).sort((a, b) => b.captured_at.localeCompare(a.captured_at))), []);

  const sync = useCallback(async () => {
    const r = await syncPending(reload);
    await reload();
    if (r.sent || r.failed) setMsg({ t: r.failed ? "err" : "ok", m: `${r.sent} captura(s) enviada(s)${r.failed ? `, ${r.failed} con error` : ""}.` });
    else if (r.stopped && navigator.onLine) setMsg({ t: "err", m: r.stopped });
  }, [reload]);

  useEffect(() => {
    const on = () => { setOnline(true); sync(); };
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    (async () => {
      const cached = (await queue.getKV<AreaLite[]>("areas")) ?? [];
      setAreas(cached);
      setAreaId((await queue.getKV<string>("lastArea")) ?? cached[0]?.id ?? "");
      if (navigator.onLine) {
        try {
          const fresh = (await api.get<Area[]>("/areas")).map((a) => ({ id: a.id, code: a.code, name: a.name, is_simulated: a.is_simulated }));
          setAreas(fresh); await queue.setKV("areas", fresh);
          setAreaId((cur) => (fresh.some((a) => a.id === cur) ? cur : fresh[0]?.id ?? ""));
        } catch { /* se usan las áreas guardadas */ }
      }
      await reload();
      sync();
    })();
    if ("geolocation" in navigator) {
      watch.current = navigator.geolocation.watchPosition(
        (p) => { setPos({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, at: p.timestamp }); setGpsErr(null); },
        (e) => setGpsErr(e.code === 1 ? "Permiso de ubicación denegado. Actívelo en el navegador para registrar la posición." : "Buscando señal GPS…"),
        { enableHighAccuracy: true, maximumAge: 10000, timeout: 30000 });
    } else setGpsErr("Este navegador no ofrece GPS.");
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); if (watch.current != null) navigator.geolocation.clearWatch(watch.current); };
  }, []);

  const onPhoto = async (f: File | undefined) => {
    if (!f) return;
    const at = new Date().toISOString();  // momento en que la foto entra a la app
    setBusy(true);
    try {
      const sha = await sha256Hex(new Uint8Array(await f.arrayBuffer()));
      setPhoto({ file: f, sha, at, url: URL.createObjectURL(f) });
    } finally { setBusy(false); }
  };

  const save = async () => {
    if (!photo || !pos || !areaId) return;
    setBusy(true);
    try {
      const area = areas.find((a) => a.id === areaId)!;
      const base = { client_uuid: newUuid(), area_id: areaId, captured_at: photo.at, lat: pos.lat.toFixed(7), lon: pos.lon.toFixed(7),
        accuracy: pos.acc.toFixed(1), photo_sha256: photo.sha, note: note.trim().slice(0, 500) };
      const c: Cap = { ...base, area_name: area.name, record_hash: await recordHash(base), photo: photo.file,
        photo_name: photo.file.name || "captura.jpg", photo_type: photo.file.type || "image/jpeg",
        device_info: `${navigator.userAgent.slice(0, 200)} · foto modificada ${new Date(photo.file.lastModified).toISOString()} · gps ${new Date(pos.at).toISOString()}`,
        status: "pendiente" };
      await queue.put(c);
      await queue.setKV("lastArea", areaId);
      setPhoto(null); setNote("");
      setMsg({ t: "ok", m: `Guardada en el teléfono. Hash ${c.photo_sha256.slice(0, 12)}…${navigator.onLine ? " Enviando…" : " Se enviará cuando haya señal."}` });
      await reload();
      if (navigator.onLine) sync();
    } catch (e) { setMsg({ t: "err", m: `No se pudo guardar: ${(e as Error).message}` }); }
    finally { setBusy(false); }
  };

  if (!user) return <div className="cap"><h1>Captura en campo</h1><p>Inicie sesión con conexión al menos una vez en este teléfono. Después podrá capturar sin señal.</p><Link className="btn primary" to="/">Iniciar sesión</Link></div>;
  if (!canWrite) return <div className="cap"><h1>Captura en campo</h1><p>Su rol ({user.role}) no permite registrar observaciones.</p></div>;
  const pending = items.filter((i) => i.status !== "enviada").length;

  return <div className="cap">
    <header className="cap-h">
      <Link to="/" className="cap-brand" aria-label="SAT-GRD, inicio"><Logo size={24} /></Link>
      <span className={`net ${online ? "on" : "off"}`} role="status">{online ? "● Con conexión" : "○ Sin conexión: se guarda en el teléfono"}</span>
    </header>
    <h1>Captura en campo</h1>
    {msg && <div className={`notice ${msg.t}`} role="status">{msg.m}<button onClick={() => setMsg(null)} aria-label="Cerrar">×</button></div>}

    <label className="field"><span>Área</span>
      <select value={areaId} onChange={(e) => { setAreaId(e.target.value); queue.setKV("lastArea", e.target.value); }} aria-label="Área">
        {areas.length === 0 && <option value="">No hay áreas guardadas en el teléfono</option>}
        {areas.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}
      </select>
    </label>

    <label className="cap-photo">
      <input type="file" accept="image/*" capture="environment" onChange={(e) => onPhoto(e.target.files?.[0])} aria-label="Tomar foto" />
      {photo ? <img src={photo.url} alt="Foto capturada" /> : <span>📷 Tomar foto</span>}
    </label>
    {photo && <p className="small mono">SHA-256 calculado en este teléfono: {photo.sha}</p>}

    <div className={`gps ${pos ? "ok" : ""}`}>
      {pos ? <>📍 {pos.lat.toFixed(6)}, {pos.lon.toFixed(6)} · precisión ±{Math.round(pos.acc)} m</> : <>📍 {gpsErr ?? "Buscando señal GPS…"}</>}
    </div>

    <label className="field"><span>Nota corta ({note.length}/500)</span>
      <textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Qué se ve, dónde exactamente, desde cuándo" />
    </label>

    <button className="btn primary big" disabled={!photo || !pos || !areaId || busy} onClick={save}>{busy ? "Procesando…" : "Guardar captura"}</button>
    {!pos && photo && <p className="small muted">Para guardar hace falta la posición GPS.</p>}

    <div className="cap-honest">
      <b>Qué prueba esta captura.</b> El hash demuestra que la foto no cambió desde que este teléfono lo calculó. La hora y la ubicación las informa el teléfono: quedan registradas, pero no quedan demostradas. La hora de captura es el momento en que la foto entra a esta aplicación.
    </div>

    <div className="row between">
      <h2>En este teléfono ({items.length}) · pendientes {pending}</h2>
      <button className="btn sm" disabled={!online || !pending} onClick={sync}>Enviar ahora</button>
    </div>
    <ul className="cap-list">
      {items.map((c) => <li key={c.client_uuid} className={c.status}>
        <div><b>{new Date(c.captured_at).toLocaleString("es-CO")}</b> · {c.area_name}</div>
        <div className="small mono">{c.photo_sha256.slice(0, 16)}… · {c.lat}, {c.lon} ±{Math.round(+c.accuracy)} m</div>
        {c.note && <div className="small">{c.note}</div>}
        <div className="small">
          {c.status === "pendiente" && "⏳ Pendiente de envío"}
          {c.status === "error" && <span className="danger-text">✘ Error: {c.error}</span>}
          {c.status === "enviada" && <>✔ Recibida por el servidor {c.server?.received_at ? new Date(c.server.received_at + (c.server.received_at.endsWith("Z") ? "" : "Z")).toLocaleString("es-CO") : ""}
            {c.server?.hash_coincide === false ? <b className="danger-text"> · el hash NO coincide</b> : " · hash verificado por el servidor"}
            {c.server?.marcas?.length ? <span className="danger-text"> · {c.server.marcas.map((m) => MARCA[m] ?? m).join("; ")}</span> : null}</>}
        </div>
        {c.status === "enviada" && <button className="btn xs" onClick={async () => { await queue.remove(c.client_uuid); reload(); }}>Quitar del teléfono</button>}
      </li>)}
    </ul>
    <p className="small muted">Sesión: {user.name}. <button className="link" onClick={logout}>Salir</button> · Las capturas pendientes se conservan aunque cierre la aplicación.</p>
  </div>;
}
