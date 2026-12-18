import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { InfoTip } from "../components/ui";
import { Link } from "react-router-dom";
import HelpButton from "../components/HelpPanel";
import { api } from "../api";
import Logo from "../components/Logo";
import Login from "./Login";
import InstallButton from "../components/InstallButton";
import { LangSwitch, ModuleSwitch } from "../components/ModuleEntry";
import { L, LOC } from "../i18n";
import { Capture as Cap, queue, syncPending } from "../capture/queue";
import { SIGNAL_GROUPS } from "../domains";
import { HAZARD } from "../hazards";
import { newUuid, recordHash } from "../capture/record";
import { useAuth } from "../context";
import { sha256Hex } from "../verify/core";
import type { Area, Geometry, Inspection } from "../types";
import { detectArea } from "../capture/geo";

type AreaLite = { id: string; code: string; name: string; is_simulated: boolean; signals?: boolean | string[]; geometry?: Geometry | null; hazards?: string[] };
type InspLite = Pick<Inspection, "id" | "code" | "area_id" | "area_name" | "area_code" | "alert_title" | "instructions" | "lat" | "lon" | "radius_m" | "due_date" | "status" | "assignee_name">;
const meters = (a: { lat: number; lon: number }, b: { lat: number; lon: number }) => {
  const r = 6371008.8, p1 = (a.lat * Math.PI) / 180, p2 = (b.lat * Math.PI) / 180, dp = p2 - p1, dl = ((b.lon - a.lon) * Math.PI) / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
};
const far = (m: number) => (m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`);
type Pos = { lat: number; lon: number; acc: number; at: number; example?: boolean };
/** Punto de ejemplo para probar sin GPS en modo revisión: playa de Puerto Colombia. */
const EXAMPLE_POS = { lat: 10.9936, lon: -74.9605, acc: 8 };
const MARCA: Record<string, string> = {
  hash_archivo_no_coincide: L("la foto que llegó no es la que se resumió en el teléfono", "the photo received is not the one hashed on the phone"),
  hash_registro_no_coincide: L("los datos cambiaron entre el teléfono y el servidor", "the data changed between the phone and the server"),
  hora_dispositivo_en_el_futuro: L("la hora del teléfono estaba adelantada", "the phone clock was ahead"),
  sin_precision_gps: L("sin precisión de GPS", "no GPS accuracy"),
};

const NEW_SITE = "__sitio_nuevo__";
const DIST: [string, string, string][] = [["cerca", "Menos de 10 m", "Under 10 m"], ["media", "Entre 10 y 30 m", "10 to 30 m"], ["lejos", "Más de 30 m", "Over 30 m"]];

export default function CapturePage() {
  const { user, canCapture, isGuest, logout } = useAuth();
  const guestRef = useRef(isGuest);
  guestRef.current = isGuest;
  const [rechecked, setRechecked] = useState<Record<string, boolean>>({});
  const [online, setOnline] = useState(navigator.onLine);
  const [areas, setAreas] = useState<AreaLite[]>([]);
  const [areaId, setAreaId] = useState("");
  const [insps, setInsps] = useState<InspLite[]>([]);
  const [inspId, setInspId] = useState("");
  const [photo, setPhoto] = useState<{ file: File; sha: string; at: string; url: string } | null>(null);
  const [pos, setPos] = useState<Pos | null>(null);
  const [gpsErr, setGpsErr] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [distance, setDistance] = useState("");
  const [sigs, setSigs] = useState<string[]>([]);
  const [relation, setRelation] = useState<string>(user?.default_relation ?? "");
  useEffect(() => { if (user?.default_relation && !relation) setRelation(user.default_relation); }, [user?.default_relation]);
  const [items, setItems] = useState<Cap[]>([]);
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const watch = useRef<number | null>(null);
  // El área se elige sola con el GPS hasta que la persona la cambie a mano.
  const [auto, setAuto] = useState(true);
  const [place, setPlace] = useState<string | null>(null);
  const placeAt = useRef<{ lat: number; lon: number } | null>(null);
  const det = useMemo(() => (pos ? detectArea(areas, pos.lat, pos.lon) : null), [areas, pos?.lat, pos?.lon]);
  useEffect(() => {
    if (!auto || !pos || !areas.length) return;
    const id = det ? det.area.id : NEW_SITE;
    setAreaId((cur) => (cur === id ? cur : id));
  }, [auto, det?.area.id, !!pos, areas.length]);
  // Nombre del lugar (barrio, municipio): se pide con conexión y de nuevo solo si se mueve más de 100 m.
  useEffect(() => {
    if (!pos || !online || !user || isGuest) return;
    const last = placeAt.current;
    if (last && meters(last, pos) < 100) return;
    placeAt.current = { lat: pos.lat, lon: pos.lon };
    api.get<{ lugar: string | null }>(`/geo/lugar?lat=${pos.lat.toFixed(5)}&lon=${pos.lon.toFixed(5)}`).then((r) => setPlace(r.lugar)).catch(() => {});
  }, [pos?.lat, pos?.lon, online, user?.id]);

  const reload = useCallback(async () => setItems((await queue.all()).sort((a, b) => b.captured_at.localeCompare(a.captured_at))), []);

  const sync = useCallback(async () => {
    if (guestRef.current) return;  // en modo revisión nada sale de este dispositivo
    const r = await syncPending(reload);
    await reload();
    if (r.sent || r.failed) setMsg({ t: r.failed ? "err" : "ok", m: L(`${r.sent} captura(s) enviada(s)${r.failed ? `, ${r.failed} con error` : ""}.`, `${r.sent} capture(s) sent${r.failed ? `, ${r.failed} with errors` : ""}.`) });
    else if (r.stopped && navigator.onLine) setMsg({ t: "err", m: r.stopped });
  }, [reload]);

  useEffect(() => {
    const on = () => { setOnline(true); sync(); };
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    reload();  // el envío lo hace la carga de abajo, cuando ya hay sesión
    if ("geolocation" in navigator) {
      watch.current = navigator.geolocation.watchPosition(
        (p) => { setPos({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, at: p.timestamp }); setGpsErr(null); },
        (e) => setGpsErr(e.code === 1 ? L("Permiso de ubicación denegado. Actívelo en el navegador para registrar la posición.", "Location permission denied. Turn it on in the browser to record the position.") : L("Buscando señal GPS…", "Looking for GPS signal…")),
        { enableHighAccuracy: true, maximumAge: 10000, timeout: 30000 });
    } else setGpsErr(L("Este navegador no ofrece GPS.", "This browser does not provide GPS."));
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); if (watch.current != null) navigator.geolocation.clearWatch(watch.current); };
  }, []);

  // Áreas e inspecciones: se cargan al entrar y otra vez cuando alguien inicia sesión en esta misma pantalla.
  useEffect(() => {
    if (!user) return;
    (async () => {
      const cached = (await queue.getKV<AreaLite[]>("areas")) ?? [];
      setAreas(cached);
      setAreaId((await queue.getKV<string>("lastArea")) ?? cached[0]?.id ?? NEW_SITE);
      if (navigator.onLine) {
        try {
          const fresh = (await api.get<Area[]>("/areas")).map((a) => ({ id: a.id, code: a.code, name: a.name, is_simulated: a.is_simulated, signals: (a.indicators ?? []).filter((c) => c.endsWith("-SENALES-CAMPO")), geometry: a.geometry, hazards: a.hazards ?? [] }));
          setAreas(fresh); await queue.setKV("areas", fresh);
          setAreaId((cur) => (cur === NEW_SITE || fresh.some((a) => a.id === cur) ? cur : fresh[0]?.id ?? NEW_SITE));
        } catch { /* se usan las áreas guardadas */ }
      }
      if (isGuest) { await reload(); return; }
      // Inspecciones pedidas a esta persona (o sin asignar): se guardan para verlas sin señal.
      setInsps((await queue.getKV<InspLite[]>("inspections")) ?? []);
      if (navigator.onLine) {
        try {
          const fresh = (await api.get<Inspection[]>("/inspections?mine=true&open_only=true")).map(({ id, code, area_id, area_name, area_code, alert_title, instructions, lat, lon, radius_m, due_date, status, assignee_name }) => ({ id, code, area_id, area_name, area_code, alert_title, instructions, lat, lon, radius_m, due_date, status, assignee_name }));
          setInsps(fresh); await queue.setKV("inspections", fresh);
        } catch { /* se usan las guardadas */ }
      }
      await reload();
      sync();
    })();
  }, [user?.id]);

  const onPhoto = async (f: File | undefined) => {
    if (!f) return;
    const at = new Date().toISOString();  // momento en que la foto entra a la app
    setBusy(true);
    try {
      const sha = await sha256Hex(new Uint8Array(await f.arrayBuffer()));
      setPhoto({ file: f, sha, at, url: URL.createObjectURL(f) });
    } finally { setBusy(false); }
  };

  // En las áreas que siguen deslizamientos se pregunta por señales. Lo marcado también va en la nota,
  // que el teléfono firma, para que la declaración quede dentro del registro verificable.
  const sel = areaId !== NEW_SITE ? areas.find((a) => a.id === areaId)?.signals : undefined;
  // Las áreas guardadas antes en el teléfono traían «true» para deslizamiento.
  // Si el área tiene amenazas elegidas, se pregunta solo por las señales de esas amenazas.
  const hz = areaId !== NEW_SITE ? areas.find((a) => a.id === areaId)?.hazards ?? [] : [];
  const asked = new Set(hz.flatMap((c) => HAZARD[c]?.signals ?? []));
  const groups = SIGNAL_GROUPS.filter((g) => (Array.isArray(sel) ? sel.includes(g.ind) : sel === true && g.ind === "GEO-SENALES-CAMPO"))
    .map((g) => (asked.size ? { ...g, items: g.items.filter(([c]) => asked.has(c)) } : g)).filter((g) => g.items.length > 0);
  const askSigs = groups.length > 0;
  const fullNote = () => {
    const all = groups.flatMap((g) => g.items);
    const line = askSigs && sigs.length ? L("Señales: ", "Signs: ") + all.filter(([c]) => sigs.includes(c)).map(([, t]) => t).join("; ") + "." : "";
    return [note.trim(), line].filter(Boolean).join(" · ").slice(0, 500);
  };
  const save = async () => {
    if (!photo || !pos || !areaId) return;
    setBusy(true);
    try {
      const isNew = areaId === NEW_SITE;
      const area = isNew ? { name: L("Sitio nuevo", "New site") } : areas.find((a) => a.id === areaId)!;
      const insp = !isNew ? insps.find((i) => i.id === inspId && i.area_id === areaId) : undefined;
      const base = { client_uuid: newUuid(), area_id: isNew ? "" : areaId, captured_at: photo.at, lat: pos.lat.toFixed(7), lon: pos.lon.toFixed(7),
        accuracy: pos.acc.toFixed(1), photo_sha256: photo.sha, note: fullNote(), relation };
      const c: Cap = { ...base, distance, signals: groups.flatMap((g) => g.items.map(([c]) => c)).filter((c) => sigs.includes(c)).join(","), area_name: area.name, inspection_id: insp?.id, inspection_code: insp?.code, record_hash: await recordHash(base), photo: photo.file,
        photo_name: photo.file.name || "captura.jpg", photo_type: photo.file.type || "image/jpeg",
        device_info: `${navigator.userAgent.slice(0, 200)} · ${L("foto modificada", "photo modified")} ${new Date(photo.file.lastModified).toISOString()} · gps ${new Date(pos.at).toISOString()}`,
        status: isGuest ? "prueba" : "pendiente" };
      await queue.put(c);
      await queue.setKV("lastArea", areaId);
      setPhoto(null); setNote(""); setDistance(""); setSigs([]);
      if (isGuest) {
        setMsg({ t: "ok", m: L("Captura de prueba guardada en este dispositivo. No se envió a ningún servidor.", "Trial capture saved on this device. It was not sent to any server.") });
        await reload();
        return;
      }
      setMsg({ t: "ok", m: L(`Guardada en el teléfono. Hash ${c.photo_sha256.slice(0, 12)}…${navigator.onLine ? " Enviando…" : " Se enviará cuando haya señal."}`, `Saved on the phone. Hash ${c.photo_sha256.slice(0, 12)}…${navigator.onLine ? " Sending…" : " It will be sent when there is signal."}`) });
      await reload();
      if (navigator.onLine) sync();
    } catch (e) { setMsg({ t: "err", m: `${L("No se pudo guardar", "Could not save")}: ${(e as Error).message}` }); }
    finally { setBusy(false); }
  };

  if (!user) return <Login module="capturar" />;
  if (!canCapture && !isGuest) return <div className="cap" data-module="capturar"><h1>{L("Captura en campo", "Field capture")}</h1>
    <p>{(user.pending_roles ?? []).length || !(user.roles ?? []).length ? L("Su cuenta todavía no tiene el rol de capturador. Pídale a un administrador que lo active.", "Your account does not have the capturer role yet. Ask an administrator to enable it.") : L("Su rol no incluye tomar fotos. Pídale a un administrador el rol de capturador.", "Your role does not include taking photos. Ask an administrator for the capturer role.")}</p>
    <button className="btn" onClick={logout}>{L("Salir", "Sign out")}</button></div>;
  const shown = isGuest ? items.filter((i) => i.status === "prueba") : items;
  const pending = items.filter((i) => i.status === "pendiente" || i.status === "error").length;
  const recheck = async (c: Cap) => {
    const sha = await sha256Hex(new Uint8Array(await c.photo.arrayBuffer()));
    setRechecked((r) => ({ ...r, [c.client_uuid]: sha === c.photo_sha256 }));
  };

  return <div className="cap" data-module="capturar">
    <header className="cap-h">
      <Link to="/" className="cap-brand" aria-label={L("SAT-GRD, inicio", "SAT-GRD, home")}><Logo size={30} /></Link>
      <div className="row gap"><HelpButton path="/captura" /><InstallButton /><LangSwitch /></div>
    </header>
    <ModuleSwitch current="capturar" compact />
    <div className="row between cap-title">
      <h1>{L("Captura en campo", "Field capture")}</h1>
      <span className={`net ${online ? "on" : "off"}`} role="status">{online ? L("● Con conexión", "● Online") : L("○ Sin conexión: se guarda en el teléfono", "○ Offline: saved on the phone")}</span>
    </div>
    {isGuest && <p className="guest-bar" role="note">{L("Modo de prueba: tome una foto o elija una imagen y vea cómo queda registrada. Todo se queda en este dispositivo; nada se envía ni se publica.", "Trial mode: take a photo or choose an image and see how it is recorded. Everything stays on this device; nothing is sent or published.")}</p>}
    {msg && <div className={`notice ${msg.t}`} role="status">{msg.m}<button onClick={() => setMsg(null)} aria-label={L("Cerrar", "Close")}>×</button></div>}

    {insps.length > 0 && <section className="cap-insp" aria-label={L("Inspecciones pedidas", "Requested inspections")}>
      <b>{L(`Inspecciones pedidas (${insps.length})`, `Requested inspections (${insps.length})`)}</b>
      <ul>{insps.map((i) => {
        const d = pos ? meters(pos, i) : null;
        return <li key={i.id}>
          <button className={`btn sm ${inspId === i.id ? "on primary" : ""}`} aria-pressed={inspId === i.id}
            onClick={() => { if (inspId === i.id) { setInspId(""); return; } setInspId(i.id); setAuto(false); setAreaId(i.area_id); queue.setKV("lastArea", i.area_id); }}>
            {inspId === i.id ? L("✔ Atendiendo", "✔ Handling") : L("Atender", "Handle")}</button>{" "}
          <b>{i.code}</b> · {i.area_name}{i.alert_title ? ` · ${i.alert_title}` : ""}
          <div className="small">{i.instructions || L("Fotografiar lo que muestra la alerta.", "Photograph what the alert shows.")}
            {" "}· {L("radio", "radius")} {i.radius_m} m{i.due_date ? ` · ${L("hasta el", "by")} ${new Date(i.due_date).toLocaleDateString(LOC)}` : ""}
            {d != null && <> · <span className={d > i.radius_m ? "danger-text" : ""}>{d > i.radius_m ? L(`está a ${far(d)} del punto`, `you are ${far(d)} from the point`) : L("está dentro del radio", "you are inside the radius")}</span></>}
            {" "}· <a href={`https://www.openstreetmap.org/?mlat=${i.lat}&mlon=${i.lon}#map=17/${i.lat}/${i.lon}`} target="_blank" rel="noopener">{L("ver el punto", "see the point")}</a></div>
        </li>;
      })}</ul>
    </section>}

    <label className="field"><span>{L("Área", "Area")}</span>
      <select value={areaId} onChange={(e) => { setAuto(false); setAreaId(e.target.value); setInspId(""); setSigs([]); queue.setKV("lastArea", e.target.value); }} aria-label={L("Área", "Area")}>
        <option value={NEW_SITE}>{L("＋ Sitio nuevo (todavía sin área)", "＋ New site (no area yet)")}</option>
        {areas.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}
      </select>
    </label>
    <div className="cap-where" role="status">
      {!pos ? <span className="muted">{L("Cuando el GPS dé la posición, el área se elige sola.", "Once the GPS gives the position, the area is chosen automatically.")}</span>
        : det ? <span>📍 {det.m === 0 ? L(`Está dentro de «${det.area.name}».`, `You are inside “${det.area.name}”.`) : L(`Está a ${Math.round(det.m)} m de «${det.area.name}».`, `You are ${Math.round(det.m)} m from “${det.area.name}”.`)}
            {auto ? <> {L("Se eligió por el GPS.", "Chosen by GPS.")}</> : areaId !== det.area.id && <> <button className="link" onClick={() => setAuto(true)}>{L("Usar esta área", "Use this area")}</button></>}</span>
          : <span>📍 {L("No está en ninguna de las áreas observadas: se guardará como sitio nuevo.", "You are not in any observed area: it will be saved as a new site.")}
            {!auto && <> <button className="link" onClick={() => setAuto(true)}>{L("Volver a elegir por GPS", "Choose by GPS again")}</button></>}</span>}
      {place && <span className="small muted">{L("Lugar", "Place")}: {place}</span>}
    </div>

    <label className="cap-photo">
      <input type="file" accept="image/*" capture="environment" onChange={(e) => onPhoto(e.target.files?.[0])} aria-label={L("Tomar foto", "Take photo")} />
      {photo ? <img src={photo.url} alt={L("Foto capturada", "Captured photo")} /> : <span>📷 {L("Tomar foto", "Take photo")}</span>}
    </label>
    <p className="cap-tip">{L("Para que la ubicación represente el sitio, tome la foto a menos de 20 m de lo que observa, si es seguro acercarse.", "So the location represents the site, take the photo less than 20 m from what you are observing, if it is safe to get close.")}</p>
    {photo && <p className="small mono">{L("SHA-256 calculado en este teléfono", "SHA-256 computed on this phone")}<InfoTip term="hash" />: {photo.sha}</p>}

    <div className={`gps ${pos ? "ok" : ""}`}>
      {pos ? <>📍 {pos.lat.toFixed(6)}, {pos.lon.toFixed(6)} · {L("precisión", "accuracy")} ±{Math.round(pos.acc)} m<InfoTip term="gps" /></> : <>📍 {gpsErr ?? L("Buscando señal GPS…", "Looking for GPS signal…")}</>}
      {isGuest && !pos && <> <button type="button" className="btn sm" onClick={() => setPos((p) => p ?? { ...EXAMPLE_POS, at: Date.now(), example: true })}>{L("Usar una ubicación de ejemplo", "Use an example location")}</button></>}
      {pos?.example && <> · <b>{L("ubicación de ejemplo", "example location")}</b></>}
    </div>

    <fieldset className="cap-dist cap-rel"><legend>{L("Usted es:", "You are:")}</legend>
      {([["habitante", "Habitante", "Resident"], ["visitante", "Visitante", "Visitor"]] as const).map(([v, es, en]) => <label key={v} className={relation === v ? "on" : ""}><input type="radio" name="rel" value={v} checked={relation === v} onChange={() => setRelation(v)} />{L(es, en)}</label>)}
    </fieldset>
    <fieldset className="cap-dist"><legend>{L("¿A qué distancia está de lo que fotografía?", "How far are you from what you are photographing?")}</legend>
      {DIST.map(([v, es, en]) => <label key={v} className={distance === v ? "on" : ""}><input type="radio" name="dist" value={v} checked={distance === v} onChange={() => setDistance(v)} />{L(es, en)}</label>)}
    </fieldset>
    {askSigs && <p className="small muted">{L("¿Ve alguna de estas señales? Marque solo lo que ve ahora; si no ve nada, no marque nada. Ayudan a avisar a tiempo.", "Do you see any of these signs? Tick only what you see now; if you see nothing, leave them blank. They help warn in time.")}</p>}
    {groups.map((g) => <fieldset key={g.ind} className="cap-dist cap-sig"><legend>{g.title}</legend>
      {g.items.map(([v, t]) => <label key={v} className={sigs.includes(v) ? "on" : ""}><input type="checkbox" checked={sigs.includes(v)} onChange={(e) => setSigs(e.target.checked ? [...sigs, v] : sigs.filter((x) => x !== v))} />{t}</label>)}
    </fieldset>)}
    {areaId === NEW_SITE && !isGuest && <p className="small muted">{L("La foto llegará a OBSERVAR como sitio nuevo. Allí se crea el área a partir de su ubicación, o se agrega a un área cercana.", "The photo will reach OBSERVE as a new site. There the area is created from its location, or it is added to a nearby area.")}</p>}
    <label className="field"><span>{L("Nota corta", "Short note")} ({note.length}/500)</span>
      <textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder={L("Qué se ve, dónde exactamente, desde cuándo", "What you see, where exactly, since when")} />
    </label>

    <button className="btn primary big" disabled={!photo || !pos || !areaId || !relation || busy} onClick={save}>{busy ? L("Procesando…", "Processing…") : L("Guardar captura", "Save capture")}</button>
    {photo && pos && !relation && <p className="small muted">{L("Indique si es habitante o visitante del lugar para poder guardar.", "Say whether you live in the place or are visiting to be able to save.")}</p>}
    {!pos && photo && <p className="small muted">{L("Para guardar hace falta la posición GPS.", "A GPS position is needed to save.")}</p>}

    <div className="cap-honest">
      <b>{L("Qué prueba esta captura.", "What this capture proves.")}</b> {L("El hash demuestra que la foto no cambió desde que este teléfono lo calculó. La hora y la ubicación las informa el teléfono: quedan registradas, pero no quedan demostradas. La hora de captura es el momento en que la foto entra a esta aplicación.", "The hash shows the photo has not changed since this phone computed it. Time and location are reported by the phone: they are recorded but not proven. The capture time is the moment the photo enters this app.")}
    </div>

    <div className="row between">
      <h2>{L("En este teléfono", "On this phone")} ({shown.length}){!isGuest && <> · {L("pendientes", "pending")} {pending}</>}</h2>
      {!isGuest && <button className="btn sm" disabled={!online || !pending} onClick={sync}>{L("Enviar ahora", "Send now")}</button>}
    </div>
    <ul className="cap-list">
      {shown.map((c) => <li key={c.client_uuid} className={c.status}>
        <div><b>{new Date(c.captured_at).toLocaleString(LOC)}</b> · {c.area_name}{c.inspection_code && <> · {L("inspección", "inspection")} {c.inspection_code}</>}</div>
        <div className="small mono">{c.photo_sha256.slice(0, 16)}… · {c.lat}, {c.lon} ±{Math.round(+c.accuracy)} m</div>
        {c.note && <div className="small">{c.note}</div>}
        <div className="small">
          {c.status === "prueba" && <>{L("Captura de prueba, solo en este dispositivo.", "Trial capture, on this device only.")}{c.client_uuid in rechecked && <b>{" "}{rechecked[c.client_uuid] ? L("✔ La foto no ha cambiado: su huella es la misma.", "✔ The photo has not changed: its fingerprint is the same.") : L("✘ La huella no coincide.", "✘ The fingerprint does not match.")}</b>}</>}
          {c.status === "pendiente" && L("⏳ Pendiente de envío", "⏳ Waiting to be sent")}
          {c.status === "error" && <span className="danger-text">✘ {L("Error", "Error")}: {c.error}</span>}
          {c.status === "enviada" && <>✔ {L("Recibida por el servidor", "Received by the server")} {c.server?.received_at ? new Date(c.server.received_at + (c.server.received_at.endsWith("Z") ? "" : "Z")).toLocaleString(LOC) : ""}
            {c.server?.hash_coincide === false ? <b className="danger-text"> · {L("el hash NO coincide", "the hash does NOT match")}</b> : L(" · hash verificado por el servidor", " · hash verified by the server")}
            {c.server?.marcas?.length ? <span className="danger-text"> · {c.server.marcas.map((m) => MARCA[m] ?? m).join("; ")}</span> : null}
            {c.server?.inspeccion && (c.server.inspeccion.error ? <span className="danger-text"> · {c.server.inspeccion.error}</span>
              : <> · {L(`asociada a ${c.server.inspeccion.codigo}`, `linked to ${c.server.inspeccion.codigo}`)}{c.server.inspeccion.dentro === false && <span className="danger-text"> {L("(fuera del radio pedido)", "(outside the requested radius)")}</span>}</>)}</>}
        </div>
        {c.status === "prueba" && <button className="btn xs" onClick={() => recheck(c)}>{L("Comprobar la huella", "Check the fingerprint")}</button>}{" "}
        {(c.status === "enviada" || c.status === "prueba") && <button className="btn xs" onClick={async () => { await queue.remove(c.client_uuid); reload(); }}>{L("Quitar del teléfono", "Remove from phone")}</button>}
      </li>)}
    </ul>
    <p className="small muted">{isGuest ? L("Modo revisión, sin cuenta.", "Reviewer mode, no account.") : <>{L("Sesión", "Session")}: {user.name}.</>} <button className="link" onClick={logout}>{L("Salir", "Sign out")}</button>{!isGuest && <> · {L("Las capturas pendientes se conservan aunque cierre la aplicación.", "Pending captures are kept even if you close the app.")}</>} · <a href="/guia#capturar">{L("Cómo se usa", "How to use it")}</a> · <a href="/acerca">{L("¿Qué es SAT-GRD?", "What is SAT-GRD?")}</a></p>
  </div>;
}
