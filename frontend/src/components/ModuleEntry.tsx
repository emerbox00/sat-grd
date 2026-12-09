import type { ReactNode } from "react";
import { L, lang, setLang } from "../i18n";
import { LogoMark } from "./Logo";

export type ModuleId = "observar" | "capturar" | "verificar";

export const MODULES: Record<ModuleId, { verb: string; href: string; what: string; color: string }> = {
  observar: { verb: L("OBSERVAR", "OBSERVE"), href: "/observar", color: "#22d3ee",
    what: L("Mapa de las áreas, línea de tiempo con imágenes de satélite y fotos de campo, análisis del pasado y alertas.", "Map of the areas, a timeline with satellite images and field photos, analysis of the past and alerts.") },
  capturar: { verb: L("CAPTURAR", "CAPTURE"), href: "/captura", color: "#fbbf24",
    what: L("Fotos con ubicación y hora desde el celular. Funciona sin señal y envía todo cuando vuelve la conexión.", "Photos with location and time from a phone. It works without signal and sends everything once the connection is back.") },
  verificar: { verb: L("VERIFICAR", "VERIFY"), href: "/verificador.html", color: "#34d399",
    what: L("Compruebe que un expediente y sus fotos son los mismos que se registraron. No necesita cuenta.", "Check that a case file and its photos are the same ones that were recorded. No account needed.") },
};
export const TAGLINE = L("Sistema de monitoreo del territorio con datos verificables", "Territory monitoring system with verifiable data");

/** Ilustración propia de cada módulo. Usa el color del módulo (currentColor). */
export function ModuleArt({ id }: { id: ModuleId }) {
  if (id === "capturar") return <svg className="me-art" viewBox="0 0 440 250" aria-hidden>
    <rect x="150" y="10" width="140" height="232" rx="20" fill="none" className="ln" strokeWidth="2" />
    <rect x="162" y="34" width="116" height="150" rx="6" className="soft" />
    {[[172, 44, 1, 1], [268, 44, -1, 1], [172, 174, 1, -1], [268, 174, -1, -1]].map(([x, y, sx, sy], i) =>
      <path key={i} d={`M${x} ${y + 18 * sy} V${y} H${x + 18 * sx}`} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />)}
    <circle cx="220" cy="104" r="34" fill="none" stroke="currentColor" strokeOpacity=".35" strokeWidth="1.5" strokeDasharray="4 4" />
    <circle cx="220" cy="104" r="18" fill="none" stroke="currentColor" strokeOpacity=".6" strokeWidth="1.5" />
    <path d="M220 82 c-9 0 -15 7 -15 15 c0 11 15 24 15 24 s15 -13 15 -24 c0 -8 -6 -15 -15 -15 z" fill="currentColor" />
    <circle cx="220" cy="97" r="5" fill="var(--bg2)" />
    <circle cx="220" cy="212" r="15" fill="none" stroke="currentColor" strokeWidth="3" />
    <text x="20" y="70" className="ink" fontSize="12" fontFamily="var(--mono)">10.9874, −74.9612</text>
    <text x="20" y="88" className="ink" fontSize="12" fontFamily="var(--mono)" opacity=".7">{L("precisión", "accuracy")} ±4 m</text>
    <text x="306" y="140" className="ink" fontSize="12" fontFamily="var(--mono)">SHA-256</text>
    <text x="306" y="158" className="ink" fontSize="12" fontFamily="var(--mono)" opacity=".7">9f2c 41a0 …</text>
    <path d="M128 80 H148 M292 150 H304" className="ln" strokeWidth="1.5" />
  </svg>;
  if (id === "verificar") return <svg className="me-art" viewBox="0 0 440 250" aria-hidden>
    {[0, 1, 2].map((k) => {
      const x = 14 + k * 140;
      return <g key={k}>
        <rect x={x} y="70" width="112" height="86" rx="10" className="soft" stroke="currentColor" strokeOpacity={k === 2 ? 1 : .5} strokeWidth="2" />
        <text x={x + 12} y="96" className="ink" fontSize="11" fontFamily="var(--mono)">{L("registro", "record")} {k + 1}</text>
        <text x={x + 12} y="118" className="ink" fontSize="11" fontFamily="var(--mono)" opacity=".7">{["a41f 07…", "c9e2 5b…", "13d8 fa…"][k]}</text>
        <rect x={x + 12} y="132" width={[60, 76, 48][k]} height="6" rx="3" fill="currentColor" opacity=".45" />
        {k < 2 && <path d={`M${x + 112} 113 H${x + 140}`} stroke="currentColor" strokeWidth="3" strokeLinecap="round" />}
      </g>;
    })}
    <circle cx="384" cy="196" r="26" fill="currentColor" />
    <path d="M372 196 l8 8 l16 -17" fill="none" stroke="var(--bg2)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
    <text x="14" y="206" className="ink" fontSize="12" fontFamily="var(--mono)" opacity=".8">{L("firma Ed25519 · cadena íntegra", "Ed25519 signature · chain intact")}</text>
    <path d="M14 40 H426" className="ln" strokeDasharray="3 5" />
  </svg>;
  // OBSERVAR: capas del territorio con una serie en el tiempo encima.
  const layer = (y: number, o: number) => <path d={`M220 ${y} L350 ${y + 46} L220 ${y + 92} L90 ${y + 46} Z`} fill="currentColor" fillOpacity={o} stroke="var(--bg2)" strokeWidth="2" />;
  return <svg className="me-art" viewBox="0 0 440 250" aria-hidden>
    {layer(120, .18)}{layer(88, .32)}{layer(56, .55)}
    <path d="M220 20 V210" stroke="var(--ink)" strokeOpacity=".8" strokeWidth="2.5" strokeLinecap="round" />
    <circle cx="220" cy="102" r="6" fill="var(--bg2)" stroke="var(--ink)" strokeWidth="2.5" />
    <path d="M14 236 H426" className="ln" strokeWidth="1.5" />
    {[30, 92, 154, 216, 278, 340, 402].map((x, i) => <circle key={x} cx={x} cy="236" r={i === 4 ? 6 : 3.5} fill={i === 4 ? "currentColor" : "var(--line2)"} />)}
    <polyline points="30,40 92,52 154,46 216,70 278,62 340,84 402,78" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" />
    {[[30, 40], [92, 52], [154, 46], [216, 70], [278, 62], [340, 84], [402, 78]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="3.5" fill="currentColor" />)}
  </svg>;
}

/** Selector de módulos: enlaces reales a cada uno, con el actual marcado. */
export function ModuleSwitch({ current, compact = false }: { current: ModuleId; compact?: boolean }) {
  return <nav className={`me-mods${compact ? " compact" : ""}`} aria-label={L("Módulos de SAT-GRD", "SAT-GRD modules")}>
    {(Object.keys(MODULES) as ModuleId[]).map((id) => <a key={id} href={MODULES[id].href} style={{ ["--c" as string]: MODULES[id].color }}
      aria-current={id === current ? "page" : undefined}>{MODULES[id].verb}</a>)}
  </nav>;
}

/** Cambio de idioma: español / English. */
export function LangSwitch() {
  return <div className="lang-switch" role="group" aria-label={L("Idioma", "Language")}>
    <button type="button" aria-pressed={lang === "es"} onClick={() => lang !== "es" && setLang("es")} lang="es">ES</button>
    <button type="button" aria-pressed={lang === "en"} onClick={() => lang !== "en" && setLang("en")} lang="en">EN</button>
  </div>;
}

/** Pantalla inicial común: a la izquierda la identidad del módulo, a la derecha la acción. */
export default function ModuleEntry({ id, children }: { id: ModuleId; children: ReactNode }) {
  const m = MODULES[id];
  return <div className="me" data-module={id}>
    <section className="me-hero">
      <div className="me-top">
        <p className="me-brand"><LogoMark size={56} /><span>SAT<i>·</i>GRD</span></p>
        <LangSwitch />
      </div>
      <div>
        <h1 className="me-verb">{m.verb}</h1>
        <p className="me-tag">{TAGLINE}</p>
      </div>
      <p className="me-what">{m.what} <a className="me-more" href="/acerca">{L("¿Qué es SAT-GRD?", "What is SAT-GRD?")}</a> · <a className="me-more" href={`/guia#${id}`}>{L("Cómo se usa", "How to use it")}</a></p>
      <ModuleArt id={id} />
      <ModuleSwitch current={id} />
    </section>
    <main className="me-side">{children}</main>
  </div>;
}
