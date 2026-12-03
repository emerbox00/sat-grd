import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox, Loading, SourceBadge, useNotice } from "../components/ui";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { fmtDate } from "../labels";
import type { Source } from "../types";

export default function Sources() {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const { data, error, loading, reload } = useAsync(() => api.get<Source[]>("/sources"), []);
  const [busy, setBusy] = useState<string | null>(null);
  const check = async (code: string) => {
    setBusy(code);
    try { const s = await api.post<Source>(`/sources/${code}/check`); notice[s.last_status === "conectada" ? "ok" : "err"](`${s.name}: ${s.last_status_detail}`); reload(); }
    catch (e) { notice.err((e as Error).message); } finally { setBusy(null); }
  };
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading) return <Loading />;
  return <div className="page">
    <div className="page-h"><h1>Fuentes de datos</h1><p className="muted">El estado solo pasa a «Conectada» tras una comprobación real. Sin credenciales o sin red se muestra el motivo.</p></div>
    {notice.node}
    <div className="grid-2">{data!.map((s) => <Card key={s.code} title={<>{s.name} <SourceBadge s={s.last_status} /></>}
      actions={canWrite && <button className="btn sm" disabled={busy === s.code} onClick={() => check(s.code)}>{busy === s.code ? "Verificando…" : "Verificar conexión"}</button>}>
      <dl className="dl small">
        <dt>Tipo de dato</dt><dd>{s.data_type}</dd><dt>Cobertura</dt><dd>{s.coverage}</dd><dt>Periodo histórico</dt><dd>{s.period}</dd>
        <dt>Resolución</dt><dd>{s.spatial_resolution}</dd><dt>Actualización</dt><dd>{s.update_frequency}</dd>
        <dt>Última adquisición registrada</dt><dd>{fmtDate(s.last_acquisition_date)}</dd>
        <dt>Autenticación</dt><dd>{s.auth_required}</dd><dt>Licencia</dt><dd>{s.license}</dd><dt>Limitaciones</dt><dd>{s.limitations}</dd>
        <dt>Última verificación</dt><dd>{s.last_check_at ? `${fmtDate(s.last_check_at, true)} — ${s.last_status_detail}` : "nunca"}</dd>
      </dl>
    </Card>)}</div>
  </div>;
}
