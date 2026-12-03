import { useState } from "react";
import { api } from "../api";
import { Badge, Loading } from "../components/ui";
import { useAsync } from "../hooks";
import { CATEGORY } from "../labels";
import type { Indicator } from "../types";

export default function Catalog() {
  const { data } = useAsync(() => api.get<{ version: string; notes: string; indicators: Indicator[] }>("/catalog/indicators"), []);
  const [only, setOnly] = useState(false);
  if (!data) return <Loading />;
  const list = data.indicators.filter((i) => !only || i.implemented);
  return <div className="page">
    <div className="page-h row between"><div><h1>Catálogo de indicadores</h1><p className="muted">Versión {data.version}. {data.notes} Para añadir un indicador basado en un algoritmo existente basta editar <code>backend/app/catalog/indicators.json</code>.</p></div>
      <label className="chk"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Solo implementados</label></div>
    <div className="catalog">{list.map((i) => <details key={i.code} className="card">
      <summary><b>{i.name}</b> <code>{i.code}</code> <Badge kind="cat">{i.category} · {CATEGORY[i.category]}</Badge> <span className="muted small">{i.domain} · {i.unit}</span>
        {i.implemented ? <Badge kind="ok">implementado</Badge> : <Badge kind="pending">fase posterior</Badge>}</summary>
      <dl className="dl small">
        <dt>Descripción</dt><dd>{i.description}</dd><dt>Variable</dt><dd>{i.variable ?? "—"}</dd><dt>Fórmula</dt><dd>{i.formula}</dd>
        <dt>Método</dt><dd>{i.method} (<code>{i.algorithm}</code>)</dd><dt>Fuente</dt><dd>{i.source}</dd><dt>Resolución</dt><dd>{i.spatial_resolution}</dd>
        <dt>Frecuencia</dt><dd>{i.frequency}</dd><dt>Interpretación</dt><dd>{i.interpretation.replaceAll("_", " ")}</dd>
        <dt>Incertidumbre</dt><dd>{i.uncertainty}</dd><dt>Validación</dt><dd>{i.validation_status}</dd><dt>Limitaciones</dt><dd>{i.limitations}</dd>
        <dt>Requisitos mínimos</dt><dd>{i.requirements}</dd><dt>Visualización</dt><dd>{i.visualization}</dd>
        {i.suggested_rule && <><dt>Regla sugerida</dt><dd>{i.suggested_rule.operator} {i.suggested_rule.threshold} → {i.suggested_rule.level} (orientativa)</dd></>}
      </dl>
    </details>)}</div>
  </div>;
}
