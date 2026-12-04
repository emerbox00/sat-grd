import { L } from "../i18n";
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
    <div className="page-h"><h1>{L("Fuentes de datos", "Data sources")}</h1><p className="muted">{L("El estado solo pasa a «Conectada» tras una comprobación real. Sin credenciales o sin red se muestra el motivo.", "The status only becomes “Connected” after a real check. Without credentials or network, the reason is shown.")}</p></div>
    {notice.node}
    <div className="grid-2">{data!.map((s) => <Card key={s.code} title={<>{s.name} <SourceBadge s={s.last_status} /></>}
      actions={canWrite && <button className="btn sm" disabled={busy === s.code} onClick={() => check(s.code)}>{busy === s.code ? L("Verificando…", "Checking…") : L("Verificar conexión", "Check connection")}</button>}>
      <dl className="dl small">
        <dt>{L("Tipo de dato", "Data type")}</dt><dd>{s.data_type}</dd><dt>{L("Cobertura", "Coverage")}</dt><dd>{s.coverage}</dd><dt>{L("Periodo histórico", "Historical period")}</dt><dd>{s.period}</dd>
        <dt>{L("Resolución", "Resolution")}</dt><dd>{s.spatial_resolution}</dd><dt>{L("Actualización", "Update frequency")}</dt><dd>{s.update_frequency}</dd>
        <dt>{L("Última adquisición registrada", "Last recorded acquisition")}</dt><dd>{fmtDate(s.last_acquisition_date)}</dd>
        <dt>{L("Autenticación", "Authentication")}</dt><dd>{s.auth_required}</dd><dt>{L("Licencia", "License")}</dt><dd>{s.license}</dd><dt>{L("Limitaciones", "Limitations")}</dt><dd>{s.limitations}</dd>
        <dt>{L("Última verificación", "Last check")}</dt><dd>{s.last_check_at ? `${fmtDate(s.last_check_at, true)} — ${s.last_status_detail}` : L("nunca", "never")}</dd>
      </dl>
    </Card>)}</div>
  </div>;
}
