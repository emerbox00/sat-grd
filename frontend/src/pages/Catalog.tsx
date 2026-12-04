import { L } from "../i18n";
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
    <div className="page-h row between"><div><h1>{L("Catálogo de indicadores", "Indicator catalog")}</h1><p className="muted">{L("Versión", "Version")} {data.version}. {data.notes} {L("Para añadir un indicador basado en un algoritmo existente basta editar", "To add an indicator based on an existing algorithm, edit")} <code>backend/app/catalog/indicators.json</code>.</p></div>
      <label className="chk"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> {L("Solo implementados", "Implemented only")}</label></div>
    <div className="catalog">{list.map((i) => <details key={i.code} className="card">
      <summary><b>{i.name}</b> <code>{i.code}</code> <Badge kind="cat">{i.category} · {CATEGORY[i.category]}</Badge> <span className="muted small">{i.domain} · {i.unit}</span>
        {i.implemented ? <Badge kind="ok">{L("implementado", "implemented")}</Badge> : <Badge kind="pending">{L("fase posterior", "later phase")}</Badge>}</summary>
      <dl className="dl small">
        <dt>{L("Descripción", "Description")}</dt><dd>{i.description}</dd><dt>{L("Variable", "Variable")}</dt><dd>{i.variable ?? "—"}</dd><dt>{L("Fórmula", "Formula")}</dt><dd>{i.formula}</dd>
        <dt>{L("Método", "Method")}</dt><dd>{i.method} (<code>{i.algorithm}</code>)</dd><dt>{L("Fuente", "Source")}</dt><dd>{i.source}</dd><dt>{L("Resolución", "Resolution")}</dt><dd>{i.spatial_resolution}</dd>
        <dt>{L("Frecuencia", "Frequency")}</dt><dd>{i.frequency}</dd><dt>{L("Interpretación", "Interpretation")}</dt><dd>{i.interpretation.replaceAll("_", " ")}</dd>
        <dt>{L("Incertidumbre", "Uncertainty")}</dt><dd>{i.uncertainty}</dd><dt>{L("Validación", "Validation")}</dt><dd>{i.validation_status}</dd><dt>{L("Limitaciones", "Limitations")}</dt><dd>{i.limitations}</dd>
        <dt>{L("Requisitos mínimos", "Minimum requirements")}</dt><dd>{i.requirements}</dd><dt>{L("Visualización", "Visualization")}</dt><dd>{i.visualization}</dd>
        {i.suggested_rule && <><dt>{L("Regla sugerida", "Suggested rule")}</dt><dd>{i.suggested_rule.operator} {i.suggested_rule.threshold} → {i.suggested_rule.level} {L("(orientativa)", "(indicative)")}</dd></>}
      </dl>
    </details>)}</div>
  </div>;
}
