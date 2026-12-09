import { useEffect, useState } from "react";
import { LangSwitch, MODULES } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
import { FAQ, GLOSSARY, GUIDE, type GuideStep } from "../guide";
import { L, lang } from "../i18n";

/** Capturas de pantalla de la guía. Si falta la versión en inglés se usa la española. */
function Shot({ s }: { s: GuideStep }) {
  if (!s.img) return null;
  const src = `/guia/${lang}/${s.img}.webp`;
  return <figure className={`guide-shot${s.mobile ? " phone" : ""}`}>
    <a href={src} target="_blank" rel="noopener" title={L("Ver la imagen completa", "See the full image")}>
      <img src={src} loading="lazy" alt={s.alt ?? ""}
        onError={(e) => { const i = e.currentTarget; if (!i.src.includes("/guia/es/")) { i.src = `/guia/es/${s.img}.webp`; (i.parentElement as HTMLAnchorElement).href = i.src; } }} />
    </a>
    {s.alt && <figcaption>{s.alt}</figcaption>}
  </figure>;
}

const EXTRA = [
  { id: "glosario", h: L("Glosario", "Glossary") },
  { id: "preguntas", h: L("Preguntas frecuentes", "Frequent questions") },
];

/** Guía de uso navegable. Pública: se llega desde la página principal, desde cada módulo y desde los «?» de las pantallas. */
export default function Guide() {
  const [active, setActive] = useState(GUIDE[0].id);
  const [tocOpen, setTocOpen] = useState(false);

  useEffect(() => {
    // Al llegar con un ancla (#comparar), el contenido ya está montado: llevar la vista allí.
    const id = decodeURIComponent(location.hash.slice(1));
    if (id) requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView());
    // Marca en el índice la sección que se está leyendo.
    const io = new IntersectionObserver((es) => {
      const vis = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (vis[0]) setActive(vis[0].target.id);
    }, { rootMargin: "-10% 0px -75% 0px" });
    document.querySelectorAll(".guide-sec").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  const toc = <ol className="guide-toc-list">
    {GUIDE.map((s) => <li key={s.id} className={active === s.id ? "on" : ""} data-module={s.mod}>
      <a href={`#${s.id}`} onClick={() => setTocOpen(false)} aria-current={active === s.id ? "location" : undefined}>{s.h}</a>
      {active === s.id && <ol>{s.steps.map((p) => <li key={p.id}><a href={`#${p.id}`} onClick={() => setTocOpen(false)}>{p.h}</a></li>)}</ol>}
    </li>)}
    {EXTRA.map((x) => <li key={x.id} className={active === x.id ? "on" : ""}>
      <a href={`#${x.id}`} onClick={() => setTocOpen(false)} aria-current={active === x.id ? "location" : undefined}>{x.h}</a></li>)}
  </ol>;

  return <div className="home guide-page">
    <header className="home-top">
      <a href="/" className="me-brand" aria-label={L("SAT-GRD, página principal", "SAT-GRD, home page")}><LogoMark size={48} /><span>SAT<i>·</i>GRD</span></a>
      <LangSwitch />
    </header>
    <section className="home-hero guide-hero">
      <h1>{L("Guía de uso", "User guide")}</h1>
      <p className="home-lead">{L("Cómo se usa SAT-GRD, paso a paso: desde dibujar un área hasta entregar un expediente que cualquiera puede comprobar. Puede leerla de corrido o ir directo al módulo que necesita.",
        "How to use SAT-GRD, step by step: from drawing an area to handing over a case file anyone can check. Read it from start to finish or go straight to the module you need.")}</p>
      <nav className="guide-jump" aria-label={L("Ir a un módulo", "Go to a module")}>
        {(["observar", "capturar", "verificar"] as const).map((m) => <a key={m} href={`#${m}`} data-module={m}>{MODULES[m].verb}</a>)}
        <a href="#recorrido">{L("Recorrido completo", "Whole journey")}</a>
      </nav>
    </section>

    <div className="guide-body">
      <aside className="guide-toc">
        <button type="button" className="guide-toc-btn" aria-expanded={tocOpen} onClick={() => setTocOpen(!tocOpen)}>
          {L("Contenido", "Contents")} <span aria-hidden>{tocOpen ? "▴" : "▾"}</span>
        </button>
        <nav className={tocOpen ? "open" : ""} aria-label={L("Contenido de la guía", "Guide contents")}>{toc}</nav>
      </aside>

      <main className="guide-main">
        {GUIDE.map((s, i) => <section key={s.id} id={s.id} className="guide-sec" data-module={s.mod}>
          <h2>{s.mod && <span className="guide-mod">{MODULES[s.mod].verb}</span>}{s.h}</h2>
          <p className="guide-intro">{s.intro}</p>
          {s.id === "recorrido"
            ? <ol className="guide-journey">{s.steps.map((p) => <li key={p.id} id={p.id}>
                <Shot s={p} />
                <div><h3>{p.h}</h3>{p.p.map((t) => <p key={t}>{t}</p>)}</div>
              </li>)}</ol>
            : s.steps.map((p) => <article key={p.id} id={p.id} className="guide-step">
                <h3><a href={`#${p.id}`} className="guide-anchor" aria-label={L("Enlace a este paso", "Link to this step")}>#</a>{p.h}</h3>
                <div className={p.img ? "guide-step-b" : ""}>
                  <div>{p.p.map((t) => <p key={t}>{t}</p>)}
                    {p.tip && <p className="guide-tip"><b>{L("Consejo", "Tip")}</b> {p.tip}</p>}</div>
                  <Shot s={p} />
                </div>
              </article>)}
          {s.mod && <p className="guide-go"><a className="btn" href={MODULES[s.mod].href}>{L(`Abrir ${MODULES[s.mod].verb}`, `Open ${MODULES[s.mod].verb}`)} →</a></p>}
          {i < GUIDE.length - 1 && <p className="guide-next"><a href={`#${GUIDE[i + 1].id}`}>{L("Siguiente", "Next")}: {GUIDE[i + 1].h} ↓</a></p>}
        </section>)}

        <section id="glosario" className="guide-sec">
          <h2>{L("Glosario", "Glossary")}</h2>
          <p className="guide-intro">{L("Los términos técnicos que aparecen en las pantallas, dichos en palabras sencillas.", "The technical terms that appear on screen, in plain words.")}</p>
          <dl className="guide-gloss">{GLOSSARY.map((g) => <div key={g.id} id={g.id}><dt>{g.t}</dt><dd>{g.d}</dd></div>)}</dl>
        </section>

        <section id="preguntas" className="guide-sec">
          <h2>{L("Preguntas frecuentes", "Frequent questions")}</h2>
          {FAQ.map((f) => <details key={f.q} className="guide-faq"><summary>{f.q}</summary><p>{f.a}</p></details>)}
          <p className="guide-intro">{L("¿Algo no quedó claro o encontró un error? ", "Something unclear, or found a mistake? ")}
            <a href="https://github.com/emerbox00/sat-grd/issues" rel="noopener">{L("Escríbanos en GitHub", "Tell us on GitHub")}</a>.</p>
        </section>
      </main>
    </div>

    <footer className="home-foot">
      <a href="/">{L("Página principal", "Home page")}</a>
      <a href="/acerca">{L("Qué es SAT-GRD", "What is SAT-GRD")}</a>
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
    </footer>
  </div>;
}
