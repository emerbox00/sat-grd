import { DOMAIN } from "../labels";
import { L } from "../i18n";
import { IND_SOURCES, SIGNAL_GROUPS, SRC_PLAIN } from "../domains";
import { HAZARD, HazardIcon, SAT_NAME, hazardsOf } from "../hazards";
import IconSelect from "./IconSelect";

const SIGNAL_NAME = Object.fromEntries(SIGNAL_GROUPS.flatMap((g) => g.items)) as Record<string, string>;
// Fuentes que no son imágenes de satélite y llegan solas cada día o cada mes.
const DAILY = ["meteo", "glofas", "oleaje", "firms", "ideam_alertas", "ideam_niveles", "osm", "worldpop", "dem"];

/** Qué se pone en marcha con las amenazas elegidas: imágenes de satélite, datos diarios y señales de campo. */
export function HazardActivation({ codes }: { codes: string[] }) {
  const hz = codes.map((c) => HAZARD[c]).filter(Boolean);
  if (!hz.length) return null;
  const sat = [...new Set(hz.flatMap((h) => h.sat))];
  const srcs = [...new Set(hz.flatMap((h) => h.ind.flatMap((i) => IND_SOURCES[i] ?? [])))].filter((s) => DAILY.includes(s));
  const sig = [...new Set(hz.flatMap((h) => h.signals))];
  return <div className="hz-activa" role="note">
    <b>{L("Al guardar se activa:", "Saving turns on:")}</b>
    <ul>
      {sat.length > 0 && <li>{L("Imágenes de satélite: ", "Satellite imagery: ")}{sat.map((s) => SAT_NAME[s] ?? s).join("; ")}. {L("Se analizan los últimos 5 años y luego cada mes.", "The last 5 years are analysed, then every month.")}</li>}
      {srcs.length > 0 && <li>{L("Datos que llegan solos: ", "Data that arrives on its own: ")}{srcs.map((s) => SRC_PLAIN[s]?.short ?? s).join("; ")}.</li>}
      {sig.length > 0 && <li>{L("En CAPTURAR se preguntará: ", "CAPTURE will ask: ")}{sig.map((s) => SIGNAL_NAME[s] ?? s).join("; ")}.</li>}
      {hz.filter((h) => h.pending).map((h) => <li key={h.code} className="hz-pend">{h.name}: {h.pending}</li>)}
    </ul>
  </div>;
}

/** Amenazas propias del lugar dentro del dominio elegido: menú desplegable de opción múltiple con íconos. */
export default function HazardPicker({ domain, value, onChange, showActivation = true }: { domain: string; value: string[]; onChange: (v: string[]) => void; showActivation?: boolean }) {
  const list = hazardsOf(domain);
  if (!list.length) return <p className="small muted">{L(`El dominio «${DOMAIN[domain]}» no tiene amenazas definidas. Se miden el tamaño del área y la regularidad de las observaciones.`, `The “${DOMAIN[domain]}” domain has no defined hazards. Area size and how regularly it is observed are measured.`)}</p>;
  const options = list.map((h) => ({ value: h.code, label: h.name, hint: h.def, icon: <HazardIcon code={h.code} size={18} /> }));
  return <div>
    <IconSelect multiple label={L("Amenazas que se vigilan en este lugar", "Hazards watched at this place")} options={options}
      value={value.filter((c) => HAZARD[c]?.domain === domain)} onChange={onChange}
      placeholder={L("Elija una o varias amenazas", "Choose one or more hazards")} />
    {showActivation && <HazardActivation codes={value} />}
  </div>;
}

/** Las amenazas de un área como etiquetas con ícono (listas y fichas). */
export function HazardTags({ codes }: { codes?: string[] | null }) {
  const hz = (codes ?? []).map((c) => HAZARD[c]).filter(Boolean);
  if (!hz.length) return null;
  return <span className="hz-list">{hz.map((h) => <span key={h.code} className="hz-tag"><HazardIcon code={h.code} size={13} />{h.name}</span>)}</span>;
}
