/** Vista del expediente en VERIFICAR: la misma línea de tiempo de OBSERVAR (satélite, fotos de campo, vista
 *  gráfica, cifras), construida solo con lo que este navegador comprobó: registros de la cadena firmada,
 *  presentación firmada y archivos cuyo SHA-256 coincide con el registrado. */
import { useMemo } from "react";
import { createRoot, Root } from "react-dom/client";
import HelpButton from "../src/components/HelpPanel";
import ReportView from "../src/components/ReportView";
import { TimelineEnvCtx, TimelineView, type Coast } from "../src/components/Timeline";
import { L } from "../src/i18n";
import type { Alert, Area, Observation } from "../src/types";
import { presentation, type Expediente, type Report } from "../src/verify/core";
import type { Presentation } from "../src/verify/core";

type Payload = Record<string, unknown>;

function bboxOf(g: { type: string; coordinates: unknown } | null | undefined): number[] {
  const nums = JSON.stringify(g?.coordinates ?? []).match(/-?\d+\.?\d*(e-?\d+)?/g)?.map(Number) ?? [];
  const xs = nums.filter((_, i) => i % 2 === 0), ys = nums.filter((_, i) => i % 2 === 1);
  return xs.length ? [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] : [0, 0, 0, 0];
}

function build(doc: Expediente, r: Report, urls: Map<string, string>) {
  const pres = presentation(doc);
  // Contenido completo de cada observación y evidencia, tal como quedó en la cadena.
  const obsRaw = new Map<string, Payload>();
  const evRaw: Payload[] = [];
  for (const e of doc.cadena.entradas) {
    let c: Payload;
    try { c = JSON.parse(e.contenido); } catch { continue; }
    if (c.tipo === "observacion") { const o = c.observacion as Payload; obsRaw.set(String(o.observacion_id), o); }
    if (c.tipo === "evidencia") evRaw.push(c.evidencia as Payload);
  }
  const verifiedSha = new Set(r.files.filter((f) => f.matches.length).map((f) => f.sha256));
  const evByObs = new Map<string, Payload[]>();
  for (const ev of evRaw) evByObs.set(String(ev.observacion_id), [...(evByObs.get(String(ev.observacion_id)) ?? []), ev]);
  const superseded = r.parsed.superseded;
  const obs: Observation[] = [...obsRaw.values()].filter((o) => !superseded.has(String(o.observacion_id))).map((o) => {
    const id = String(o.observacion_id);
    return {
      id, area_id: doc.area.id, kind: o.tipo_observacion, variable: o.variable, value: o.valor, unit: o.unidad ?? "",
      uncertainty: o.incertidumbre ?? null, geometry: o.geometria ?? null, acquisition_date: o.fecha_captura,
      received_at: o.fecha_recepcion, origin: o.origen, quality: o.calidad, nature: o.naturaleza, method: o.metodo ?? "",
      notes: o.notas ?? "", gps_accuracy_m: o.gps_precision_m ?? null, author_relation: o.relacion_autor ?? "", integrity_flags: o.marcas_integridad ?? [],
      is_simulated: !!o.simulada, version: o.version, superseded: false,
      valid: pres?.validas?.[id] ?? o.calidad !== "no_valida",
      image_bounds: pres?.imagenes?.[id] ?? null, cloud_cover_pct: pres?.nubosidad_pct?.[id] ?? null,
      evidence: (evByObs.get(id) ?? []).map((ev) => ({
        id: String(ev.evidencia_id), filename: ev.archivo, content_type: ev.tipo_mime ?? "image/jpeg", sha256: ev.sha256,
        hash_match: ev.hash_coincide, size_bytes: ev.bytes, verified: verifiedSha.has(String(ev.sha256)),
      })),
    } as unknown as Observation;
  }).sort((x, y) => x.acquisition_date.localeCompare(y.acquisition_date));
  const ga = (doc.area as unknown as Payload).geometria as { type: string; coordinates: unknown } | undefined;
  const area = {
    id: doc.area.id, code: doc.area.codigo, name: doc.area.nombre, domain: (doc.area as unknown as Payload).dominio ?? "otro",
    geometry: ga ?? null, bbox: bboxOf(ga), is_simulated: doc.area.simulada,
  } as unknown as Area;
  const alerts = (pres?.alertas ?? []).map((a) => ({ id: a.id, code: a.codigo, title: a.titulo, level: a.nivel, status: a.estado, created_at: a.creada })) as unknown as Alert[];
  const coast = (pres?.linea_costa ?? null) as Coast | null;
  // Imagen disponible solo si el archivo se cargó y su huella coincide con la registrada.
  const shaById = new Map(evRaw.map((ev) => [String(ev.evidencia_id), String(ev.sha256)]));
  const image = async (evId: string) => { const sha = shaById.get(evId); return sha && verifiedSha.has(sha) ? urls.get(sha) ?? null : null; };
  const photos = (lane: (o: Observation) => boolean) => {
    const evs = obs.filter(lane).flatMap((o) => o.evidence.filter((e) => e.content_type.startsWith("image/")));
    return { total: evs.length, ok: evs.filter((e) => verifiedSha.has(e.sha256)).length };
  };
  return {
    obs, area, alerts, coast, image, pres,
    sat: photos((o) => o.origin === "sentinel2" || (!!o.image_bounds && o.origin !== "captura_campo")),
    field: photos((o) => o.origin === "captura_campo" || o.kind === "captura_campo"),
  };
}

function Certainty({ ok, label, detail }: { ok: boolean | null; label: string; detail: string }) {
  return <li className={`vc ${ok === true ? "ok" : ok === false ? "bad" : "na"}`}>
    <span className="ic" aria-hidden>{ok === true ? "✔" : ok === false ? "✘" : "○"}</span>
    <div><b>{label}</b><span>{detail}</span></div>
  </li>;
}

/** Resumen, lo que se solicita, lo que hay en riesgo y quién aportó las fotos: viene en la parte firmada (1.2). */
function Summary({ p }: { p: Presentation }) {
  const e = p.exposicion, part = p.participacion;
  const services = e?.servicios ? Object.values(e.servicios).reduce((n, v) => n + v.dentro.length + v.a_200_m.length, 0) : 0;
  return <div className="vista-sum">
    <div className="vs-main">
      <h3>{L("Resumen para quien decide", "Summary for decision-makers")}</h3>
      {p.identificacion?.lugar && <p className="vs-place">{p.identificacion.lugar}{p.identificacion.superficie_ha ? ` · ${String(p.identificacion.superficie_ha).replace(".", L(",", "."))} ha` : ""}</p>}
      <p>{p.resumen!.texto}</p>
    </div>
    <div className="vs-grid">
      {e?.estado === "ok" && e.edificaciones && <div><b>{e.edificaciones.dentro + e.edificaciones.a_200_m}</b><span>{L(`edificaciones dentro del área o a menos de ${e.radio_m} m (OpenStreetMap)`, `buildings inside the area or within ${e.radio_m} m (OpenStreetMap)`)}</span></div>}
      {e?.estado === "ok" && services > 0 && <div><b>{services}</b><span>{L("escuelas, centros de salud u otros servicios cerca", "schools, health centres or other services nearby")}</span></div>}
      {part && <div><b>{part.fotos}</b><span>{L(`fotos de campo: ${part.por_relacion.habitante} de habitantes, ${part.por_relacion.visitante} de visitantes`, `field photos: ${part.por_relacion.habitante} by residents, ${part.por_relacion.visitante} by visitors`)}</span></div>}
      <div><b>{p.resumen!.alertas_abiertas}</b><span>{L("alertas sin cerrar", "open alerts")}</span></div>
    </div>
    {p.solicitud && <div className="vs-req"><h4>{L("Lo que se solicita", "What is being requested")}</h4><p>{p.solicitud}</p></div>}
  </div>;
}

function Vista({ doc, r, urls }: { doc: Expediente; r: Report; urls: Map<string, string> }) {
  const d = useMemo(() => build(doc, r, urls), [doc, r, urls]);
  const n = doc.cadena.entradas.length;
  const env = useMemo(() => ({ image: d.image, standalone: true }), [d]);
  return <section className="vista">
    <header className="vista-h">
      <h2>{L("Lo que muestra el expediente", "What the case file shows")}</h2>
      <p>{d.area.name} · {d.area.code}{doc.area.simulada && <span className="sim"> {L("EJEMPLO / SIMULADO", "EXAMPLE / SIMULATED")}</span>}</p>
    </header>
    <ul className="vista-cert">
      <Certainty ok={true} label={L("Línea de tiempo", "Timeline")} detail={L(`${d.obs.length} registros vigentes, tomados de una cadena de ${n} registros íntegra y firmada.`, `${d.obs.length} current records, taken from an intact, signed chain of ${n} records.`)} />
      <Certainty ok={d.sat.total ? d.sat.ok === d.sat.total : null} label={L("Vista satelital", "Satellite view")} detail={d.sat.total ? L(`${d.sat.ok} de ${d.sat.total} imágenes comprobadas archivo por archivo.`, `${d.sat.ok} of ${d.sat.total} images checked file by file.`) : L("El expediente no trae imágenes de satélite.", "The case file has no satellite images.")} />
      <Certainty ok={d.field.total ? d.field.ok === d.field.total : null} label={L("Fotos de campo", "Field photos")} detail={d.field.total ? L(`${d.field.ok} de ${d.field.total} fotos comprobadas archivo por archivo.`, `${d.field.ok} of ${d.field.total} photos checked file by file.`) : L("El expediente no trae fotos de campo.", "The case file has no field photos.")} />
      <Certainty ok={true} label={L("Vista gráfica y cifras", "Graphic view and figures")} detail={L("Dibujadas y calculadas en este navegador con los registros firmados; el análisis de la orilla y la ubicación de las imágenes vienen en la parte firmada del expediente.", "Drawn and computed in this browser from the signed records; the shoreline analysis and image placement come in the signed part of the case file.")} />
    </ul>
    {d.pres?.resumen && <Summary p={d.pres} />}
    {d.pres?.informe && <div className="vista-report">
      <h3>{L("Informe del área", "Area report")}</h3>
      <p className="small">{L("Viene dentro de la parte firmada del expediente: si alguien cambiara una palabra, la firma dejaría de ser válida. Cada párrafo muestra los códigos de los indicadores de los que sale.", "It comes inside the signed part of the case file: if anyone changed a word, the signature would no longer be valid. Each paragraph shows the codes of the indicators it comes from.")}</p>
      <ReportView r={{ ...d.pres.informe, redaccion_humana: d.pres.redaccion_humana ?? null }} />
    </div>}
    {!d.pres && <p className="vista-warn">{L("Este expediente es de formato 1.0: no trae la parte firmada de presentación, así que la vista gráfica de la orilla y la ubicación de las imágenes pueden faltar.", "This case file uses format 1.0: it lacks the signed presentation part, so the shoreline graphic and image placement may be missing.")}</p>}
    <TimelineEnvCtx.Provider value={env}>
      <TimelineView a={d.area} all={d.obs} alerts={d.alerts} coast={d.coast} />
    </TimelineEnvCtx.Provider>
  </section>;
}

let root: Root | null = null;
/** Monta la vista en `el`. Solo se llama con cadena íntegra y firma válida. */
export function mountVista(el: HTMLElement, doc: Expediente, r: Report, files: { name: string; data: Uint8Array }[]) {
  const urls = new Map<string, string>();
  for (const f of r.files) {
    if (!f.matches.length) continue;
    const src = files.find((x) => x.name === f.name);
    const type = String(f.matches[0].archivo ?? "").toLowerCase().endsWith(".png") ? "image/png" : "image/jpeg";
    if (src) urls.set(f.sha256, URL.createObjectURL(new Blob([src.data as BlobPart], { type })));
  }
  root?.unmount();
  root = createRoot(el);
  root.render(<Vista doc={doc} r={r} urls={urls} />);
}

export function unmountVista() { root?.unmount(); root = null; }

/** Botón «Ayuda» del verificador, el mismo de OBSERVAR y CAPTURAR. */
const ayuda = document.getElementById("ayuda");
if (ayuda) createRoot(ayuda).render(<HelpButton path="/verificador" tips={false} />);
