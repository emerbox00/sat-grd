import { unzipSync } from "fflate";
import { Expediente, Report, SealCheck, checkOts, checkSeals, checkTimelapse, presentation, verifyExpediente } from "../src/verify/core";
import "../src/styles.css";
import "./style.css";
import { mountVista, unmountVista } from "./Vista";
import { L, LOC, lang, setLang } from "../src/i18n";

const $ = <T extends HTMLElement>(s: string) => document.querySelector(s) as T;
const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const ORIGEN: Record<string, string> = lang === "en"
  ? { web: "web app", csv: "CSV import", captura_campo: "field capture with a phone", demo: "example (simulated)", sentinel2: "Sentinel-2 (satellite)" }
  : { web: "aplicación web", csv: "importación CSV", captura_campo: "captura en campo con teléfono", demo: "ejemplo (simulado)", sentinel2: "Sentinel-2 (satélite)" };
const MARCA: Record<string, string> = {
  hash_archivo_no_coincide: L("el archivo que llegó al servidor no es el que el teléfono resumió al capturarlo", "the file that reached the server is not the one the phone hashed at capture"),
  hash_registro_no_coincide: L("los datos de la captura (hora, ubicación o nota) cambiaron entre el teléfono y el servidor", "the capture data (time, location or note) changed between the phone and the server"),
  hora_dispositivo_en_el_futuro: L("la hora del teléfono estaba adelantada respecto del servidor", "the phone clock was ahead of the server"),
  sin_precision_gps: L("el teléfono no informó la precisión del GPS", "the phone did not report GPS accuracy"),
};
const fecha = (s?: string | null) => (s ? new Date(s).toLocaleString(LOC, { timeZone: "UTC", dateStyle: "medium", timeStyle: "short" }) + " UTC" : "—");

const LIMITS = lang === "en" ? [
  "That the GPS location is true. The phone declares it and it may be wrong or faked.",
  "That the capture time is true. It is the phone's clock. The reception time is set by the server.",
  "That the photo shows what the note says, or who took it.",
  "That the file was not changed on the phone before its hash was computed.",
  "That the server administrator did not rebuild the records added after the last confirmed chain seal. The seals prove that records 1 to n already existed on the date of the Bitcoin block; later records are only protected by the signature and the case file timestamp.",
  "That the server did not drop the chain seals from a new case file. Earlier copies of the case file (downloaded or published) keep them.",
] : [
  "Que la ubicación GPS sea verdadera. La declara el teléfono y puede estar equivocada o falseada.",
  "Que la hora de captura sea verdadera. Es la hora del reloj del teléfono. La hora de recepción sí la fija el servidor.",
  "Que la foto muestre lo que dice la nota, ni quién la tomó.",
  "Que el archivo no se haya cambiado en el teléfono antes de calcular su hash.",
  "Que el administrador del servidor no haya rehecho los registros añadidos después del último sello de la cadena confirmado. Los sellos prueban que los registros 1 a n ya existían en la fecha del bloque de Bitcoin; los posteriores solo los protegen la firma y el sello del expediente.",
  "Que el servidor no haya quitado los sellos de la cadena de un expediente nuevo. Las copias anteriores del expediente (descargadas o publicadas) los conservan.",
];

// Textos fijos de la página: cada elemento con data-en trae su versión en inglés.
if (lang === "en") {
  document.title = "VERIFY · SAT-GRD";
  document.querySelectorAll<HTMLElement>("[data-en]").forEach((el) => { el.innerHTML = el.dataset.en!; });
  document.querySelectorAll<HTMLInputElement>("[data-en-ph]").forEach((el) => { el.placeholder = el.dataset.enPh!; });
  document.querySelectorAll<HTMLElement>("[data-en-label]").forEach((el) => { el.setAttribute("aria-label", el.dataset.enLabel!); });
}
document.querySelectorAll<HTMLButtonElement>(".lang-switch button").forEach((b) => {
  b.setAttribute("aria-pressed", String(b.lang === lang));
  b.addEventListener("click", () => { if (b.lang !== lang) setLang(b.lang as "es" | "en"); });
});

let pending: { doc: Expediente | null; files: { name: string; data: Uint8Array }[]; json?: Uint8Array; ots?: Uint8Array; timelapse?: { name: string; data: Uint8Array } } = { doc: null, files: [] };

async function readFiles(list: FileList | File[]) {
  for (const f of Array.from(list)) {
    const data = new Uint8Array(await f.arrayBuffer());
    if (f.name.toLowerCase().endsWith(".zip")) {
      const z = unzipSync(data);
      for (const [name, bytes] of Object.entries(z)) {
        if (name.endsWith("/")) continue;
        if (name.endsWith("expediente.json")) { pending.doc = JSON.parse(new TextDecoder().decode(bytes)); pending.json = bytes; }
        else if (name.endsWith("expediente.json.ots")) pending.ots = bytes;
        else if (name.startsWith("evidencias/")) pending.files.push({ name: name.slice(11), data: bytes });
        else if (name.startsWith("timelapse/")) pending.timelapse = { name: name.slice(10), data: bytes };
      }
    } else if (f.name.toLowerCase().endsWith(".json")) {
      try {
        const j = JSON.parse(new TextDecoder().decode(data));
        if (j?.formato === "satgrd-expediente") { pending.doc = j; pending.json = data; continue; }
      } catch { /* no es JSON: se trata como evidencia */ }
      pending.files.push({ name: f.name, data });
    } else if (f.name.toLowerCase().endsWith(".ots")) {
      if (!/^cadena-\d+\.txt\.ots$/i.test(f.name)) pending.ots = data;  // los sellos de la cadena ya van dentro del JSON
    } else if (/^timelapse_.*\.(gif|mp4)$/i.test(f.name)) {
      pending.timelapse = { name: f.name, data };
    } else {
      pending.files.push({ name: f.name, data });
    }
  }
  renderPending();

}

function renderPending() {
  // En la pestaña de publicados no se muestra el aviso de «falta el expediente» mientras no se haya elegido uno.
  if (!pending.doc && !pending.files.length && !$("#panel-pub").hidden) { $("#pending").innerHTML = ""; ($("#run") as HTMLButtonElement).disabled = true; return; }
  $("#pending").innerHTML = `
    <p>${pending.doc ? `✔ ${L("Expediente cargado", "Case file loaded")}: <b>${esc(pending.doc.area?.nombre)}</b> (${esc(pending.doc.area?.codigo)})` : L("○ Falta el expediente (archivo <code>expediente.json</code> o el ZIP completo).", "○ The case file is missing (<code>expediente.json</code> or the full ZIP).")}</p>
    <p>${pending.files.length ? `✔ ${pending.files.length} ${L("archivo(s) de evidencia", "evidence file(s)")}: ${pending.files.map((f) => esc(f.name)).join(", ")}` : L("○ Sin archivos de evidencia (opcional, pero sin ellos no se comprueban las fotos).", "○ No evidence files (optional, but without them the photos are not checked).")}</p>
    ${pending.timelapse ? `<p>✔ ${L("Timelapse", "Timelapse")}: ${esc(pending.timelapse.name)}</p>` : ""}`;
  ($("#run") as HTMLButtonElement).disabled = !pending.doc;
}

function item(state: "ok" | "bad" | "na", title: string, body = "") {
  const icon = state === "ok" ? "✔" : state === "bad" ? "✘" : "○";
  const label = state === "ok" ? L("Verificado", "Verified") : state === "bad" ? L("Falla", "Failed") : L("No verificado", "Not verified");
  return `<li class="it ${state}"><span class="ic" aria-hidden="true">${icon}</span><div><b>${label}:</b> ${title}${body ? `<div class="sub">${body}</div>` : ""}</div></li>`;
}

const bytesUrl = (d: Uint8Array, type = "application/octet-stream") => URL.createObjectURL(new Blob([d as BlobPart], { type }));

function sealItems(doc: Expediente, seals: SealCheck[]): { html: string[]; bad: boolean } {
  const n = doc.cadena.entradas.length;
  const link = `<a href="https://opentimestamps.org" target="_blank" rel="noopener">opentimestamps.org</a>`;
  if (!seals.length) return { html: doc.version_formato >= "1.3" ? [item("na", L("La cadena de esta área todavía no tiene sellos propios en Bitcoin.", "This area's chain has no Bitcoin seals of its own yet."), L("Solo la protegen la firma y el sello del expediente. Los sellos de la cadena se piden solos una vez al día cuando hay registros nuevos.", "Only the signature and the case file timestamp protect it. Chain seals are requested automatically once a day when there are new records."))] : [], bad: false };
  const bad = seals.filter((s) => !s.ok);
  const out: string[] = bad.map((s) => item("bad", L(`El sello de la cadena hasta el registro ${s.secuencia} no coincide.`, `The chain seal up to record ${s.secuencia} does not match.`), esc(s.motivo ?? "")));
  const conf = seals.filter((s) => s.ok && s.confirmado);
  const dl = (s: SealCheck) => `<a href="${bytesUrl(new TextEncoder().encode(s.texto), "text/plain")}" download="cadena-${String(s.secuencia).padStart(6, "0")}.txt">${L("texto", "text")}</a> · <a href="${bytesUrl(s.ots)}" download="cadena-${String(s.secuencia).padStart(6, "0")}.txt.ots">${L("sello", "seal")}</a>`;
  if (conf.length) {
    const last = conf[conf.length - 1];
    const when = last.bloque ? L(` (bloque ${last.bloque}${last.fecha_bloque ? `, ${fecha(last.fecha_bloque)} según el servidor` : ""})`, ` (block ${last.bloque}${last.fecha_bloque ? `, ${fecha(last.fecha_bloque)} according to the server` : ""})`) : "";
    out.push(item("ok", L(`Los registros 1 a ${last.secuencia} de ${n} están sellados en Bitcoin${when} y la cadena de hoy coincide con lo sellado.`, `Records 1 to ${last.secuencia} of ${n} are sealed on Bitcoin${when} and today's chain matches what was sealed.`),
      L(`Nadie, tampoco quien administra el servidor, pudo rehacerlos después de esa fecha sin que se note aquí. Para comprobar la fecha sin depender de SAT-GRD, cargue el texto y el sello en ${link} (${dl(last)}).`, `Nobody, including whoever runs the server, could rebuild them after that date without it showing here. To check the date without relying on SAT-GRD, load the text and the seal at ${link} (${dl(last)}).`)));
  }
  const pend = seals.filter((s) => s.ok && !s.confirmado);
  if (pend.length) {
    const last = pend[pend.length - 1];
    out.push(item("na", L(`El sello de la cadena hasta el registro ${last.secuencia} corresponde a esta cadena; su confirmación en Bitcoin estaba pendiente al emitir el expediente.`, `The chain seal up to record ${last.secuencia} matches this chain; its Bitcoin confirmation was pending when the case file was issued.`), L(`Pedido el ${fecha(last.solicitado_en)}. ${dl(last)}`, `Requested on ${fecha(last.solicitado_en)}. ${dl(last)}`)));
  }
  const top = Math.max(0, ...seals.filter((s) => s.ok).map((s) => s.secuencia));
  if (top && top < n) out.push(item("na", L(`Los registros ${top + 1} a ${n} son posteriores al último sello de la cadena.`, `Records ${top + 1} to ${n} come after the last chain seal.`), L("Los protegen la firma y el sello del expediente.", "The signature and the case file timestamp protect them.")));
  return { html: out, bad: bad.length > 0 };
}

function render(doc: Expediente, r: Report, seals: SealCheck[], tlc: Awaited<ReturnType<typeof checkTimelapse>>) {
  const published = ($("#huella") as HTMLInputElement).value.replace(/\s+/g, "").toUpperCase();
  const fp = r.fingerprint.replace(/\s+/g, "");
  const chainOk = r.chainProblems.length === 0;
  const filesBad = r.files.filter((f) => !f.matches.length);
  const sealsR = sealItems(doc, seals);
  const tlBad = !!tlc && tlc.cargado && (!tlc.ok || !tlc.framesOk);
  const allOk = chainOk && r.signature.ok && filesBad.length === 0 && (!published || published === fp) && !sealsR.bad && !tlBad;
  const n = doc.cadena.entradas.length;
  const obs = [...r.parsed.observations.values()];
  const items: string[] = [];
  items.push(chainOk
    ? item("ok", L(`La cadena de ${n} registros está completa y ningún registro fue cambiado, borrado ni reordenado después de entrar al sistema.`, `The chain of ${n} records is complete and no record was changed, deleted or reordered after entering the system.`))
    : item("bad", L("La cadena de registros está alterada.", "The chain of records has been altered."), r.chainProblems.map(esc).join("<br>")));
  items.push(r.signature.ok
    ? item("ok", L(`La firma digital es válida. El expediente lo emitió la instancia «${esc(doc.instancia?.nombre ?? "sin nombre")}» y nadie lo editó después de firmarlo.`, `The digital signature is valid. The case file was issued by the instance “${esc(doc.instancia?.nombre ?? "unnamed")}” and nobody edited it after signing.`),
      `${L("Huella de la clave", "Key fingerprint")}: <code>${esc(r.fingerprint)}</code>. ${published ? (published === fp ? L("Coincide con la huella publicada que usted escribió.", "It matches the published fingerprint you entered.") : L("<b class='bad-t'>NO coincide con la huella publicada que usted escribió: el expediente pudo emitirlo otra instancia.</b>", "<b class='bad-t'>It does NOT match the published fingerprint you entered: another instance may have issued this case file.</b>")) : L("Compárela con la huella que la organización publica por otro medio (su sitio web, el repositorio o un documento impreso).", "Compare it with the fingerprint the organization publishes elsewhere (its website, the repository or a printed document).")}`)
    : item("bad", L("La firma digital no es válida.", "The digital signature is not valid."), esc(r.signature.motivo)));
  for (const f of r.files) {
    if (!f.matches.length) { items.push(item("bad", L(`El archivo «${esc(f.name)}» no corresponde a ninguna evidencia del expediente.`, `The file “${esc(f.name)}” does not match any evidence in the case file.`), L("Fue modificado después de registrarse o pertenece a otro expediente.", "It was modified after being recorded or belongs to another case file."))); continue; }
    const ev = f.matches[0];
    const o = r.parsed.observations.get(ev.observacion_id);
    const dev = ev.sha256_dispositivo == null ? L("La evidencia no se capturó con la aplicación de campo; no hay hash calculado en el teléfono.", "This evidence was not captured with the field app; there is no hash computed on a phone.")
      : ev.hash_coincide ? L("El hash coincide también con el que calculó el teléfono al capturar.", "The hash also matches the one the phone computed at capture.") : L("<b class='bad-t'>Atención: el teléfono había calculado otro hash; el archivo cambió entre la captura y el envío.</b>", "<b class='bad-t'>Warning: the phone had computed a different hash; the file changed between capture and upload.</b>");
    items.push(item("ok", L(`El archivo «${esc(f.name)}» es idéntico al registrado.`, `The file “${esc(f.name)}” is identical to the recorded one.`),
      `${L("Recibido por el servidor", "Received by the server")}: ${fecha(ev.fecha_recepcion)}. ${o ? `${L("Captura declarada", "Declared capture")}: ${fecha(o.fecha_captura)} · ${L("origen", "origin")}: ${esc(ORIGEN[o.origen] ?? o.origen)}.` : ""} ${dev}`));
  }
  if (r.missing.length) items.push(item("na", L(`${r.missing.length} evidencia(s) registradas no se cargaron, así que no se comprobaron.`, `${r.missing.length} recorded evidence file(s) were not loaded, so they were not checked.`), r.missing.map((m) => esc(m.archivo)).join(", ")));
  if (r.parsed.retro) items.push(item("na", L(`${r.parsed.retro} registro(s) se incorporaron a la cadena después de creados (registro retroactivo).`, `${r.parsed.retro} record(s) joined the chain after they were created (retroactive entry).`), L("Para esos registros la cadena solo protege desde el momento en que se incorporaron.", "For those records the chain only protects from the moment they joined.")));
  if (pending.ots && pending.json) {
    const t = checkOts(pending.ots, pending.json);
    const link = `<a href="https://opentimestamps.org" target="_blank" rel="noopener">opentimestamps.org</a>`;
    const dlink = `<a href="${URL.createObjectURL(new Blob([pending.ots as BlobPart]))}" download="expediente.json.ots">${L("descargar el sello", "download the proof")}</a>`;
    items.push(t.ok
      ? item(t.estado === "confirmado" ? "ok" : "na", t.estado === "confirmado"
          ? L("El sello de tiempo corresponde a este expediente y ya está confirmado en Bitcoin.", "The timestamp belongs to this case file and is already confirmed on Bitcoin.")
          : L("El sello de tiempo corresponde a este expediente; la confirmación en Bitcoin está pendiente.", "The timestamp belongs to this case file; confirmation on Bitcoin is pending."),
        L(`Prueba que expediente.json existía tal como está en la fecha del bloque que lo confirma. Para comprobar esa fecha sin depender de SAT-GRD, cargue expediente.json y el sello en ${link} (${dlink}).`, `It proves that expediente.json existed as it is at the date of the confirming block. To check that date without relying on SAT-GRD, load expediente.json and the proof at ${link} (${dlink}).`))
      : item("bad", L("El sello de tiempo no corresponde a este expediente.", "The timestamp does not belong to this case file."), esc(t.motivo ?? "")));
  } else if (doc.version_formato >= "1.2") {
    items.push(item("na", L("Este expediente no trae sello de tiempo, o no se cargó el archivo expediente.json.ots.", "This case file has no timestamp, or expediente.json.ots was not loaded.")));
  }
  items.push(...sealsR.html);
  if (tlc && r.signature.ok) {
    const n = tlc.tl.cuadros.length;
    const range = n ? `${fecha(tlc.tl.cuadros[0].fecha).split(",")[0]} – ${fecha(tlc.tl.cuadros[n - 1].fecha).split(",")[0]}` : "";
    if (!tlc.cargado) items.push(item("na", L(`El expediente incluye un timelapse de ${n} imágenes (${range}), pero no se cargó.`, `The case file includes a timelapse of ${n} images (${range}), but it was not loaded.`), L("Cargue el ZIP completo para comprobarlo.", "Load the full ZIP to check it.")));
    else if (tlc.ok && tlc.framesOk) {
      const mime = tlc.tl.formato === "mp4" ? "video/mp4" : "image/gif";
      const media = tlc.tl.formato === "mp4" ? `<video controls loop muted playsinline src="${bytesUrl(pending.timelapse!.data, mime)}" style="max-width:100%"></video>` : `<img src="${bytesUrl(pending.timelapse!.data, mime)}" alt="${L("Timelapse del área", "Area timelapse")}" style="max-width:100%;border-radius:6px">`;
      items.push(item("ok", L(`El timelapse (${n} imágenes, ${range}) es idéntico al firmado y cada cuadro es una imagen registrada en la cadena.`, `The timelapse (${n} images, ${range}) is identical to the signed one and every frame is an image recorded in the chain.`), media));
    } else items.push(item("bad", L("El timelapse no corresponde al firmado.", "The timelapse does not match the signed one."), !tlc.ok ? L("El archivo cambió después de emitirse el expediente.", "The file changed after the case file was issued.") : L("Algún cuadro no es una imagen registrada en la cadena.", "Some frame is not an image recorded in the chain.")));
  }
  const insp = r.signature.ok ? presentation(doc)?.inspecciones ?? [] : [];
  if (insp.length) {
    const RES: Record<string, string> = { confirma: L("confirmó la alerta", "confirmed the alert"), descarta: L("descartó la alerta", "dismissed the alert"), no_concluyente: L("no fue concluyente", "was inconclusive") };
    items.push(item("ok", L(`${insp.length} inspección(es) de campo pedidas desde alertas, registradas en la cadena firmada.`, `${insp.length} field inspection(s) requested from alerts, recorded in the signed chain.`),
      insp.map((i) => `${esc(i.codigo)}${i.alerta ? ` (${esc(i.alerta)})` : ""}: ${i.resultado ? esc(RES[i.resultado] ?? i.resultado) : esc(i.estado)} · ${i.fotos.length} ${L("foto(s)", "photo(s)")}${i.comentario ? ` · ${esc(i.comentario)}` : ""}`).join("<br>")));
  }
  const flagged = obs.filter((o) => o.marcas_integridad?.length);
  for (const o of flagged) items.push(item("bad", L(`La observación del ${fecha(o.fecha_captura)} tiene marcas de integridad.`, `The observation from ${fecha(o.fecha_captura)} has integrity flags.`), o.marcas_integridad.map((m) => esc(MARCA[m] ?? m)).join("; ")));

  $("#result").innerHTML = `
    <section class="verdict ${allOk ? "ok" : "bad"}" role="status">
      <h2>${allOk ? L("✔ El expediente pasó todas las comprobaciones posibles", "✔ The case file passed every possible check") : L("✘ El expediente tiene problemas o no pudo comprobarse por completo", "✘ The case file has problems or could not be fully checked")}</h2>
      <p>${esc(doc.area.nombre)} · ${esc(doc.area.codigo)} · ${L("generado", "generated")} ${fecha(doc.generado_en)}${doc.area.simulada ? L(" · <b>DATOS SIMULADOS</b>", " · <b>SIMULATED data</b>") : ""}</p>
    </section>
    <h3>${L("Qué se comprobó", "What was checked")}</h3><ul class="items">${items.join("")}</ul>
    <h3>${L("Lo que esta verificación no demuestra", "What this check does not prove")}</h3>
    <ul class="limits">
      ${LIMITS.map((x) => `<li>${x}</li>`).join("")}
    </ul>
    <h3>${L("Observaciones en la cadena", "Observations in the chain")} (${obs.length})</h3>
    <table><thead><tr><th>${L("Captura declarada", "Declared capture")}</th><th>${L("Recepción", "Received")}</th><th>${L("Qué", "What")}</th><th>${L("Ubicación declarada", "Declared location")}</th><th>${L("Versión", "Version")}</th></tr></thead><tbody>
    ${obs.map((o) => `<tr class="${r.parsed.superseded.has(o.observacion_id) ? "old" : ""}"><td>${fecha(o.fecha_captura)}</td><td>${fecha(o.fecha_recepcion)}</td>
      <td>${esc(ORIGEN[o.origen] ?? o.origen)} · ${esc(o.variable)}${o.valor != null ? ` = ${esc(o.valor)} ${esc(o.unidad)}` : ""}${o.notas ? `<div class="sub">${esc(o.notas)}</div>` : ""}${o.simulada ? ` <span class='sim'>${L("SIMULADO", "SIMULATED")}</span>` : ""}</td>
      <td>${o.geometria?.type === "Point" ? `${o.geometria.coordinates[1].toFixed(6)}, ${o.geometria.coordinates[0].toFixed(6)}${o.gps_precision_m ? ` (±${Math.round(o.gps_precision_m)} m)` : ""}` : esc(o.geometria?.type ?? "—")}</td>
      <td>v${o.version}${r.parsed.superseded.has(o.observacion_id) ? L(" (corregida después)", " (corrected later)") : ""}</td></tr>`).join("") || `<tr><td colspan=5>${L("Sin observaciones.", "No observations.")}</td></tr>`}
    </tbody></table>`;
  // El veredicto va primero, luego las cinco vistas y al final el detalle técnico.
  const html = $("#result").innerHTML, cut = html.indexOf("</section>") + "</section>".length;
  $("#veredicto").innerHTML = html.slice(0, cut);
  $("#result").innerHTML = html.slice(cut);
  // Las cinco vistas solo se muestran si la cadena está íntegra y la firma es válida.
  const vista = $("#vista");
  if (chainOk && r.signature.ok) mountVista(vista, doc, r, pending.files);
  else { unmountVista(); vista.innerHTML = ""; }
  $("#veredicto").scrollIntoView({ behavior: "smooth" });
}

async function run() {
  if (!pending.doc) return;
  $("#veredicto").innerHTML = ""; unmountVista(); $("#vista").innerHTML = "";
  $("#result").innerHTML = `<p>${L("Calculando hashes…", "Computing hashes…")}</p>`;
  try {
    const r = await verifyExpediente(pending.doc, pending.files);
    const tlc = await checkTimelapse(r.signature.ok ? presentation(pending.doc) : null, pending.timelapse?.data, r.parsed);
    render(pending.doc, r, checkSeals(pending.doc), tlc);
  }
  catch (e) { $("#result").innerHTML = `<section class="verdict bad"><h2>✘ ${L("No se pudo verificar", "Could not verify")}</h2><p>${esc((e as Error).message)}</p></section>`; }
}

$("#file").addEventListener("change", (e) => { const t = e.target as HTMLInputElement; if (t.files) readFiles(t.files); t.value = ""; });
$("#run").addEventListener("click", run);
$("#reset").addEventListener("click", () => { pending = { doc: null, files: [], timelapse: undefined }; renderPending(); $("#result").innerHTML = ""; $("#veredicto").innerHTML = ""; unmountVista(); $("#vista").innerHTML = ""; });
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
  } catch (e) { $("#result").innerHTML = `<p>${L("No hay un expediente de ejemplo en este sitio", "There is no example case file on this site")} (${esc((e as Error).message)}).</p>`; }
});
renderPending();

// ---------------------------------------------------------------- expedientes publicados
type Pub = { slug: string; area_codigo: string; area_nombre: string; simulado: boolean; generado_en: string; registros: number; evidencias: number; publicado_en: string; publicado_por: string; nota: string };
const showTab = (pub: boolean) => {
  $("#tab-pub").setAttribute("aria-selected", String(pub)); $("#tab-file").setAttribute("aria-selected", String(!pub));
  $("#panel-pub").hidden = !pub; $("#panel-file").hidden = pub;
  renderPending();
};
$("#tab-pub").addEventListener("click", () => showTab(true));
$("#tab-file").addEventListener("click", () => showTab(false));

let listTimer = 0;
async function loadList(q = "") {
  const ul = $("#publist");
  try {
    const r = await fetch(`/api/public/expedientes?q=${encodeURIComponent(q)}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const items = (await r.json()) as Pub[];
    ul.innerHTML = items.length ? items.map((p) => `<li><button type="button" data-slug="${esc(p.slug)}">
      <b>${esc(p.area_nombre)}</b>${p.simulado ? ` <span class="sim">${L("EJEMPLO", "EXAMPLE")}</span>` : ""}
      <span>${esc(p.slug)} · ${fecha(p.publicado_en)}</span>
      <span>${p.registros} ${L("registros", "records")} · ${p.evidencias} ${L("archivos", "files")}${p.nota ? ` · ${esc(p.nota)}` : ""}</span></button></li>`).join("")
      : `<li class="empty">${q ? L("Ningún expediente publicado coincide.", "No published case file matches.") : L("Todavía no hay expedientes publicados.", "There are no published case files yet.")}</li>`;
  } catch {
    // Fuera del servidor de SAT-GRD (por ejemplo, abierta desde el disco) no hay listado: queda la carga de archivos.
    ul.innerHTML = `<li class="empty">${L("El listado solo está disponible en el servidor de SAT-GRD. Puede cargar un archivo.", "The list is only available on the SAT-GRD server. You can load a file.")}</li>`;
  }
}
$("#q").addEventListener("input", (e) => { clearTimeout(listTimer); listTimer = window.setTimeout(() => loadList((e.target as HTMLInputElement).value), 250); });
$("#publist").addEventListener("click", (e) => {
  const b = (e.target as HTMLElement).closest("button[data-slug]") as HTMLButtonElement | null;
  if (b) openPublished(b.dataset.slug!);
});

async function openPublished(slug: string) {
  pending = { doc: null, files: [] };
  renderPending();
  $("#result").innerHTML = `<p>${L("Descargando el expediente publicado…", "Downloading the published case file…")}</p>`;
  try {
    const r = await fetch(`/api/public/expedientes/${encodeURIComponent(slug)}/expediente.zip`);
    if (!r.ok) {
      const d = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }));
      throw new Error(d.detail ?? `HTTP ${r.status}`);
    }
    await readFiles([new File([await r.blob()], `${slug}_expediente.zip`, { type: "application/zip" })]);
    // El sello publicado se actualiza en el servidor cuando Bitcoin lo confirma; se usa ese en lugar del del ZIP.
    const o = await fetch(`/api/public/expedientes/${encodeURIComponent(slug)}/expediente.json.ots`).catch(() => null);
    if (o?.ok) pending.ots = new Uint8Array(await o.arrayBuffer());
    history.replaceState(null, "", `?expediente=${encodeURIComponent(slug)}`);
    await run();
  } catch (e) {
    $("#result").innerHTML = `<section class="verdict bad"><h2>✘ ${L("No se pudo abrir el expediente publicado", "Could not open the published case file")}</h2><p>${esc((e as Error).message)}</p></section>`;
  }
}

loadList();
const fromLink = new URLSearchParams(location.search).get("expediente");
if (fromLink) openPublished(fromLink);
