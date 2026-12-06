import { api } from "../api";
import { useAsync } from "../hooks";
import { L } from "../i18n";
import type { Area } from "../types";
import { relationLabel, type Participants as P } from "./Timeline";
import { Card, Empty, ErrorBox, Loading } from "./ui";

/** Quién aportó fotos de campo al área. Muestra que la evidencia viene de la gente del lugar y deja un
 *  contacto para entidades públicas o privadas, solo para quien tiene permiso de verlo. */
export default function Participants({ a }: { a: Area }) {
  const q = useAsync(() => api.get<P>(`/areas/${a.id}/participantes`), [a.id]);
  if (q.error) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  const c = !!q.data.ve_contacto;
  const r = q.data.fotos_por_relacion, total = r.habitante + r.visitante + r.no_declarada;
  return <div className="stack">
    <Card title={L("Quién aporta las fotos de campo", "Who contributes the field photos")}>
      {total === 0 ? <Empty>{L("Todavía nadie ha tomado fotos en esta área.", "Nobody has taken photos in this area yet.")}</Empty> : <div className="part-sum">
        <div><b>{r.habitante}</b><span>{L("fotos de habitantes del lugar", "photos by people who live there")}</span></div>
        <div><b>{r.visitante}</b><span>{L("fotos de visitantes", "photos by visitors")}</span></div>
        {r.no_declarada > 0 && <div><b>{r.no_declarada}</b><span>{L("sin declarar", "not declared")}</span></div>}
      </div>}
      <p className="muted small">{L("En el expediente y en VERIFICAR solo aparece si cada foto la tomó un habitante o un visitante, nunca el nombre.", "In the case file and in VERIFY only whether each photo was taken by a resident or a visitor appears, never the name.")}</p>
    </Card>
    {q.data.ve_personas && (q.data.personas ?? []).length > 0 && <Card title={L("Personas que tomaron fotos", "People who took photos")}>
      <div className="table-wrap"><table className="tbl compact">
        <thead><tr><th>{L("Nombre", "Name")}</th><th>{L("En este lugar", "In this place")}</th><th>{L("Fotos", "Photos")}</th>{c && <><th>{L("Teléfono", "Phone")}</th><th>{L("Correo", "Email")}</th><th>{L("Contacto de entidades", "Contact by organisations")}</th></>}</tr></thead>
        <tbody>{q.data.personas!.map((p) => <tr key={p.id}>
          <td><b>{p.nombre}</b></td><td>{p.relaciones.length ? p.relaciones.map(relationLabel).join(", ") : relationLabel("")}</td><td className="num">{p.fotos}</td>
          {c && <><td>{p.telefono ? <a href={`tel:${p.telefono}`}>{p.telefono}</a> : "—"}</td><td>{p.correo && <a href={`mailto:${p.correo}`}>{p.correo}</a>}</td>
          <td>{p.acepta_contacto ? L("autorizado", "allowed") : L("no autorizado", "not allowed")}</td></>}
        </tr>)}</tbody>
      </table></div>
      <p className="muted small">{c ? L("Comparta el contacto con una entidad solo si la persona lo autorizó.", "Share a contact with an organisation only if the person allowed it.") : L("El teléfono y el correo de cada persona solo los ve el administrador.", "Each person's phone and email are only seen by the administrator.")}</p>
    </Card>}
  </div>;
}
