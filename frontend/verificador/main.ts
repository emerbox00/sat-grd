import { unzipSync } from "fflate";
import { Expediente, Report, verifyExpediente } from "../src/verify/core";
import "./style.css";

const $ = <T extends HTMLElement>(s: string) => document.querySelector(s) as T;
const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const ORIGEN: Record<string, string> = { web: "aplicación web", csv: "importación CSV", captura_campo: "captura en campo con teléfono", demo: "demostración (simulado)" };
const MARCA: Record<string, string> = {
  hash_archivo_no_coincide: "el archivo que llegó al servidor no es el que el teléfono resumió al capturarlo",
  hash_registro_no_coincide: "los datos de la captura (hora, ubicación o nota) cambiaron entre el teléfono y el servidor",
  hora_dispositivo_en_el_futuro: "la hora del teléfono estaba adelantada respecto del servidor",
  sin_precision_gps: "el teléfono no informó la precisión del GPS",
};
const fecha = (s?: string | null) => (s ? new Date(s).toLocaleString("es-CO", { timeZone: "UTC", dateStyle: "medium", timeStyle: "short" }) + " UTC" : "—");

let pending: { doc: Expediente | null; files: { name: string; data: Uint8Array }[] } = { doc: null, files: [] };

async function readFiles(list: FileList | File[]) {
  for (const f of Array.from(list)) {
    const data = new Uint8Array(await f.arrayBuffer());
    if (f.name.toLowerCase().endsWith(".zip")) {
      const z = unzipSync(data);
      for (const [name, bytes] of Object.entries(z)) {
        if (name.endsWith("/")) continue;
        if (name.endsWith("expediente.json")) pending.doc = JSON.parse(new TextDecoder().decode(bytes));
        else if (name.startsWith("evidencias/")) pending.files.push({ name: name.slice(11), data: bytes });
      }
    } else if (f.name.toLowerCase().endsWith(".json")) {
      try {
        const j = JSON.parse(new TextDecoder().decode(data));
        if (j?.formato === "terrascope-expediente") { pending.doc = j; continue; }
      } catch { /* no es JSON: se trata como evidencia */ }
      pending.files.push({ name: f.name, data });
    } else {
      pending.files.push({ name: f.name, data });
    }
  }
  renderPending();
}

function renderPending() {
  $("#pending").innerHTML = `
    <p>${pending.doc ? `✔ Expediente cargado: <b>${esc(pending.doc.area?.nombre)}</b> (${esc(pending.doc.area?.codigo)})` : "○ Falta el expediente (archivo <code>expediente.json</code> o el ZIP completo)."}</p>
    <p>${pending.files.length ? `✔ ${pending.files.length} archivo(s) de evidencia: ${pending.files.map((f) => esc(f.name)).join(", ")}` : "○ Sin archivos de evidencia (opcional, pero sin ellos no se comprueban las fotos)."}</p>`;
  ($("#run") as HTMLButtonElement).disabled = !pending.doc;
}

function item(state: "ok" | "bad" | "na", title: string, body = "") {
  const icon = state === "ok" ? "✔" : state === "bad" ? "✘" : "○";
  const label = state === "ok" ? "Verificado" : state === "bad" ? "Falla" : "No verificado";
  return `<li class="it ${state}"><span class="ic" aria-hidden="true">${icon}</span><div><b>${label}:</b> ${title}${body ? `<div class="sub">${body}</div>` : ""}</div></li>`;
}

function render(doc: Expediente, r: Report) {
  const published = ($("#huella") as HTMLInputElement).value.replace(/\s+/g, "").toUpperCase();
  const fp = r.fingerprint.replace(/\s+/g, "");
  const chainOk = r.chainProblems.length === 0;
  const filesBad = r.files.filter((f) => !f.matches.length);
  const allOk = chainOk && r.signature.ok && filesBad.length === 0 && (!published || published === fp);
  const n = doc.cadena.entradas.length;
  const obs = [...r.parsed.observations.values()];
  const items: string[] = [];
  items.push(chainOk
    ? item("ok", `La cadena de ${n} registros está completa y ningún registro fue cambiado, borrado ni reordenado después de entrar al sistema.`)
    : item("bad", "La cadena de registros está alterada.", r.chainProblems.map(esc).join("<br>")));
  items.push(r.signature.ok
    ? item("ok", `La firma digital es válida. El expediente lo emitió la instancia «${esc(doc.instancia?.nombre ?? "sin nombre")}» y nadie lo editó después de firmarlo.`,
      `Huella de la clave: <code>${esc(r.fingerprint)}</code>. ${published ? (published === fp ? "Coincide con la huella publicada que usted escribió." : "<b class='bad-t'>NO coincide con la huella publicada que usted escribió: el expediente pudo emitirlo otra instancia.</b>") : "Compárela con la huella que la organización publica por otro medio (su sitio web, el repositorio o un documento impreso)."}`)
    : item("bad", "La firma digital no es válida.", esc(r.signature.motivo)));
  for (const f of r.files) {
    if (!f.matches.length) { items.push(item("bad", `El archivo «${esc(f.name)}» no corresponde a ninguna evidencia del expediente.`, "Fue modificado después de registrarse o pertenece a otro expediente.")); continue; }
    const ev = f.matches[0];
    const o = r.parsed.observations.get(ev.observacion_id);
    const dev = ev.sha256_dispositivo == null ? "La evidencia no se capturó con la aplicación de campo; no hay hash calculado en el teléfono."
      : ev.hash_coincide ? "El hash coincide también con el que calculó el teléfono al capturar." : "<b class='bad-t'>Atención: el teléfono había calculado otro hash; el archivo cambió entre la captura y el envío.</b>";
    items.push(item("ok", `El archivo «${esc(f.name)}» es idéntico al registrado.`,
      `Recibido por el servidor: ${fecha(ev.fecha_recepcion)}. ${o ? `Captura declarada: ${fecha(o.fecha_captura)} · origen: ${esc(ORIGEN[o.origen] ?? o.origen)}.` : ""} ${dev}`));
  }
  if (r.missing.length) items.push(item("na", `${r.missing.length} evidencia(s) registradas no se cargaron, así que no se comprobaron.`, r.missing.map((m) => esc(m.archivo)).join(", ")));
  if (r.parsed.retro) items.push(item("na", `${r.parsed.retro} registro(s) se incorporaron a la cadena después de creados (registro retroactivo).`, "Para esos registros la cadena solo protege desde el momento en que se incorporaron."));
  const flagged = obs.filter((o) => o.marcas_integridad?.length);
  for (const o of flagged) items.push(item("bad", `La observación del ${fecha(o.fecha_captura)} tiene marcas de integridad.`, o.marcas_integridad.map((m) => esc(MARCA[m] ?? m)).join("; ")));

  $("#result").innerHTML = `
    <section class="verdict ${allOk ? "ok" : "bad"}" role="status">
      <h2>${allOk ? "✔ El expediente pasó todas las comprobaciones posibles" : "✘ El expediente tiene problemas o no pudo comprobarse por completo"}</h2>
      <p>${esc(doc.area.nombre)} · ${esc(doc.area.codigo)} · generado ${fecha(doc.generado_en)}${doc.area.simulada ? " · <b>DATOS SIMULADOS de demostración</b>" : ""}</p>
    </section>
    <h3>Qué se comprobó</h3><ul class="items">${items.join("")}</ul>
    <h3>Lo que esta verificación no demuestra</h3>
    <ul class="limits">
      <li>Que la ubicación GPS sea verdadera. La declara el teléfono y puede estar equivocada o falseada.</li>
      <li>Que la hora de captura sea verdadera. Es la hora del reloj del teléfono. La hora de recepción sí la fija el servidor.</li>
      <li>Que la foto muestre lo que dice la nota, ni quién la tomó.</li>
      <li>Que el archivo no se haya cambiado en el teléfono antes de calcular su hash.</li>
      <li>Que el administrador del servidor no haya rehecho toda la cadena antes de firmarla. Para cubrir eso hace falta un sellado de tiempo de un tercero independiente, que esta versión todavía no tiene.</li>
    </ul>
    <h3>Observaciones en la cadena (${obs.length})</h3>
    <table><thead><tr><th>Captura declarada</th><th>Recepción</th><th>Qué</th><th>Ubicación declarada</th><th>Versión</th></tr></thead><tbody>
    ${obs.map((o) => `<tr class="${r.parsed.superseded.has(o.observacion_id) ? "old" : ""}"><td>${fecha(o.fecha_captura)}</td><td>${fecha(o.fecha_recepcion)}</td>
      <td>${esc(ORIGEN[o.origen] ?? o.origen)} · ${esc(o.variable)}${o.valor != null ? ` = ${esc(o.valor)} ${esc(o.unidad)}` : ""}${o.notas ? `<div class="sub">${esc(o.notas)}</div>` : ""}${o.simulada ? " <span class='sim'>SIMULADO</span>" : ""}</td>
      <td>${o.geometria?.type === "Point" ? `${o.geometria.coordinates[1].toFixed(6)}, ${o.geometria.coordinates[0].toFixed(6)}${o.gps_precision_m ? ` (±${Math.round(o.gps_precision_m)} m)` : ""}` : esc(o.geometria?.type ?? "—")}</td>
      <td>v${o.version}${r.parsed.superseded.has(o.observacion_id) ? " (corregida después)" : ""}</td></tr>`).join("") || "<tr><td colspan=5>Sin observaciones.</td></tr>"}
    </tbody></table>`;
  $("#result").scrollIntoView({ behavior: "smooth" });
}

async function run() {
  if (!pending.doc) return;
  $("#result").innerHTML = "<p>Calculando hashes…</p>";
  try { render(pending.doc, await verifyExpediente(pending.doc, pending.files)); }
  catch (e) { $("#result").innerHTML = `<section class="verdict bad"><h2>✘ No se pudo verificar</h2><p>${esc((e as Error).message)}</p></section>`; }
}

$("#file").addEventListener("change", (e) => { const t = e.target as HTMLInputElement; if (t.files) readFiles(t.files); t.value = ""; });
$("#run").addEventListener("click", run);
$("#reset").addEventListener("click", () => { pending = { doc: null, files: [] }; renderPending(); $("#result").innerHTML = ""; });
const drop = $("#drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); if (e.dataTransfer?.files) readFiles(e.dataTransfer.files); });
$("#example").addEventListener("click", async () => {
  // Ejemplo con datos SIMULADOS: expediente.json y sus evidencias, publicados junto a esta página.
  try {
    const r = await fetch("./ejemplo/expediente.json");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const doc = (await r.json()) as Expediente;
    const files: { name: string; data: Uint8Array }[] = [];
    for (const e of doc.cadena.entradas) {
      const c = JSON.parse(e.contenido);
      if (c.tipo !== "evidencia") continue;
      const name = `${c.evidencia.sha256.slice(0, 12)}_${c.evidencia.archivo}`;
      const f = await fetch(`./ejemplo/evidencias/${encodeURIComponent(name)}`);
      if (f.ok) files.push({ name, data: new Uint8Array(await f.arrayBuffer()) });
    }
    pending = { doc, files };
    renderPending();
    await run();
  } catch (e) { $("#result").innerHTML = `<p>No hay un expediente de ejemplo en este sitio (${esc((e as Error).message)}).</p>`; }
});
renderPending();
