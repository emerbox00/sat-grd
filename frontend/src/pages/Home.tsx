import { LangSwitch, MODULES, ModuleArt, TAGLINE, type ModuleId } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
import { SUMMARY } from "../about";
import { L } from "../i18n";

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
      <p className="home-lead">{SUMMARY} <a href="/acerca">{L("Conozca SAT-GRD en detalle", "Learn about SAT-GRD in detail")} →</a></p>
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
    <footer className="home-foot">
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
      <a href="https://github.com/emerbox00/sat-grd" rel="noopener">{L("Código abierto (AGPL 3.0)", "Open source (AGPL 3.0)")}</a>
    </footer>
  </div>;
}
