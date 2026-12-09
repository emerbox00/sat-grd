import { LangSwitch, MODULES, type ModuleId } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
import { ABOUT, HOW, LIMITS, SUMMARY } from "../about";
import { L } from "../i18n";
import { PICK } from "./Home";

/** Qué es SAT-GRD, en detalle. Pública: se llega desde la página principal y desde cada módulo. */
export default function About() {
  const ids = Object.keys(MODULES) as ModuleId[];
  return <div className="home about-page">
    <header className="home-top">
      <a href="/" className="me-brand" aria-label={L("SAT-GRD, página principal", "SAT-GRD, home page")}><LogoMark size={48} /><span>SAT<i>·</i>GRD</span></a>
      <LangSwitch />
    </header>
    <section className="home-hero">
      <h1>{L("Qué es SAT-GRD", "What SAT-GRD is")}</h1>
      <p className="home-open"><span className="home-badge">{L("Acceso público y gratuito", "Public and free access")}</span></p>
      <p className="home-lead">{SUMMARY}</p>
    </section>
    <nav className="about-toc" aria-label={L("En esta página", "On this page")}>
      {ABOUT.map((a, i) => <a key={a.h} href={`#s${i}`}>{a.h}</a>)}
      <a href="#como">{L("¿Cómo funciona SAT-GRD?", "How does SAT-GRD work?")}</a>
      <a href="#limites">{L("Lo que no puede demostrar", "What it cannot prove")}</a>
    </nav>
    {ABOUT.map((a, i) => <section key={a.h} id={`s${i}`} className="about-sec"><h2>{a.h}</h2>{a.p.map((t) => <p key={t}>{t}</p>)}</section>)}
    <section id="como" className="about-sec">
      <h2>{L("¿Cómo funciona SAT-GRD?", "How does SAT-GRD work?")}</h2>
      <ol className="about-how">{HOW.map((h, i) => <li key={h.h} data-module={h.mod}>
        <span className="about-n">{i + 1}</span>
        <div><h3>{h.h} <small>{MODULES[h.mod].verb}</small></h3><p>{h.p}</p></div>
      </li>)}</ol>
    </section>
    <section id="limites" className="about-sec">
      <h2>{L("Lo que SAT-GRD no puede demostrar", "What SAT-GRD cannot prove")}</h2>
      <ul className="about-limits">{LIMITS.map((t) => <li key={t}>{t}</li>)}</ul>
    </section>
    <section className="about-mods">
      <h2>{L("Los tres módulos", "The three modules")}</h2>
      {ids.map((id) => <a key={id} className="about-mod" data-module={id} href={MODULES[id].href}>
        <b>{MODULES[id].verb}</b><span className="home-who">{PICK[id].who}</span><p>{MODULES[id].what}</p>
      </a>)}
    </section>
    <footer className="home-foot">
      <a href="/">{L("Página principal", "Home page")}</a>
      <a href="/guia">{L("Guía de uso", "User guide")}</a>
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
      <a href="https://github.com/emerbox00/sat-grd" rel="noopener">{L("Código abierto (AGPL 3.0)", "Open source (AGPL 3.0)")}</a>
    </footer>
  </div>;
}
