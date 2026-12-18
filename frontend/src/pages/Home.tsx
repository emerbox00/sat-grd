import { LangSwitch, MODULES, ModuleArt, TAGLINE, type ModuleId } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
import { HOW, SUMMARY } from "../about";
import { L, lang } from "../i18n";

/** Captura de la guía que ilustra cada paso de «Cómo funciona». */
const HOW_IMG = ["area-nueva", "captura", "linea-tiempo", "alerta", "verificar"];
const HOW_SHORT = [
  L("Busque el lugar en el mapa y dibuje su contorno.", "Find the place on the map and draw its outline."),
  L("Quien está en el sitio toma fotos con el celular, aunque no haya señal. Cada una queda con su ubicación, su hora y su huella digital.", "Whoever is on site takes photos with the phone, even without signal. Each one keeps its location, time and digital fingerprint."),
  L("El sistema revisa las imágenes de satélite desde 2018 y mide cómo cambió el lugar mes a mes.", "The system reviews satellite images since 2018 and measures how the place changed month by month."),
  L("Cuando un cambio pasa el umbral aparece una alerta. Se puede pedir una foto de campo antes de decidir.", "When a change crosses the threshold an alert appears. A field photo can be requested before deciding."),
  L("Todo queda en un expediente firmado. Quien lo reciba lo comprueba en VERIFICAR, sin cuenta.", "Everything goes into a signed case file. Whoever receives it checks it in VERIFY, with no account."),
];

const PICK: Record<ModuleId, { line: string; who: string; cta: string }> = {
  observar: {
    line: L("Siga un área en el tiempo: imágenes de satélite desde 2018, fotos de campo, alertas y expedientes.", "Follow an area over time: satellite images since 2018, field photos, alerts and case files."),
    who: L("Para quien documenta y analiza", "For those who document and analyse"),
    cta: L("Entrar a OBSERVAR", "Enter OBSERVE"),
  },
  capturar: {
    line: L("Tome fotos con ubicación y hora desde el celular, aunque no haya señal.", "Take photos with location and time from your phone, even without signal."),
    who: L("Para habitantes y visitantes del lugar", "For residents and visitors of the place"),
    cta: L("Entrar a CAPTURAR", "Enter CAPTURE"),
  },
  verificar: {
    line: L("Compruebe que un expediente publicado no fue alterado. No necesita cuenta.", "Check that a published case file was not altered. No account needed."),
    who: L("Para cualquier persona o entidad", "For any person or organisation"),
    cta: L("Entrar a VERIFICAR", "Enter VERIFY"),
  },
};

export { PICK };
export default function Home() {
  const ids = Object.keys(MODULES) as ModuleId[];
  return <div className="home">
    <header className="home-top">
      <p className="me-brand"><LogoMark size={48} /><span>SAT<i>·</i>GRD</span></p>
      <LangSwitch />
    </header>
    <section className="home-hero">
      <h1>{TAGLINE}</h1>
      <p className="home-open"><span className="home-badge">{L("Acceso público y gratuito", "Public and free access")}</span></p>
      <p className="home-lead">{SUMMARY}</p>
      <p><a className="btn primary" href="/revisar">{L("Ver el sistema sin crear cuenta", "Explore the system without an account")} →</a></p>
      <p className="home-links">
        <a href="#como-funciona">{L("Cómo funciona", "How it works")} ↓</a>
        <a href="/guia">{L("Guía de uso", "User guide")} →</a>
        <a href="/acerca">{L("Qué es SAT-GRD", "What is SAT-GRD")} →</a>
      </p>
    </section>
    <h2 className="home-pick-h">{L("Elija por dónde empezar", "Choose where to start")}</h2>
    <div className="home-mods">
      {ids.map((id) => <a key={id} className="home-mod" data-module={id} href={MODULES[id].href}>
        <ModuleArt id={id} />
        <b>{MODULES[id].verb}</b>
        <span className="home-who">{PICK[id].who}</span>
        <p>{PICK[id].line}</p>
        <span className="home-cta">{PICK[id].cta} →</span>
      </a>)}
    </div>
    <section id="como-funciona" className="home-how">
      <h2>{L("Cómo funciona", "How it works")}</h2>
      <p>{L("De lo que alguien ve en su territorio a un expediente que cualquiera puede comprobar, en cinco pasos.", "From what someone sees in their territory to a case file anyone can check, in five steps.")}</p>
      <ol>{HOW.map((h, i) => <li key={h.h} data-module={h.mod}>
        <img src={`/guia/${lang}/${HOW_IMG[i]}.webp`} alt="" loading="lazy"
          onError={(e) => { const im = e.currentTarget; if (!im.src.includes("/guia/es/")) im.src = `/guia/es/${HOW_IMG[i]}.webp`; }} />
        <h3>{h.h}</h3>
        <small>{MODULES[h.mod].verb}</small>
        <p>{HOW_SHORT[i]}</p>
      </li>)}</ol>
      <p className="home-how-more">
        <a className="btn primary" href="/guia">{L("Ver la guía paso a paso", "See the step-by-step guide")} →</a>
        <a className="btn" href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      </p>
    </section>
    <footer className="home-foot">
      <a href="/guia">{L("Guía de uso", "User guide")}</a>
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
      <a href="https://github.com/emerbox00/sat-grd" rel="noopener">{L("Código abierto (AGPL 3.0)", "Open source (AGPL 3.0)")}</a>
    </footer>
  </div>;
}
