import { LangSwitch, MODULES, type ModuleId } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
import { ABOUT, SUMMARY } from "../about";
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
    <section className="home-about">
      {ABOUT.map((a) => <div key={a.h}><h3>{a.h}</h3><p>{a.p}</p></div>)}
    </section>
    <section className="about-mods">
      <h2>{L("Los tres módulos", "The three modules")}</h2>
      {ids.map((id) => <a key={id} className="about-mod" data-module={id} href={MODULES[id].href}>
        <b>{MODULES[id].verb}</b><span className="home-who">{PICK[id].who}</span><p>{MODULES[id].what}</p>
      </a>)}
    </section>
    <footer className="home-foot">
      <a href="/">{L("Página principal", "Home page")}</a>
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
      <a href="https://github.com/emerbox00/sat-grd" rel="noopener">{L("Código abierto (AGPL 3.0)", "Open source (AGPL 3.0)")}</a>
    </footer>
  </div>;
}
