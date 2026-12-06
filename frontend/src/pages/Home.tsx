import { LangSwitch, MODULES, ModuleArt, TAGLINE, type ModuleId } from "../components/ModuleEntry";
import { LogoMark } from "../components/Logo";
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

const ABOUT: { h: string; p: string }[] = [
  {
    h: L("Qué es", "What it is"),
    p: L("SAT-GRD es un sistema para seguir los cambios de un lugar a lo largo del tiempo. Reúne imágenes de satélite, fotos tomadas en el sitio por quienes lo habitan o lo visitan, y datos de clima y relieve, y los ordena en una línea de tiempo por área.",
      "SAT-GRD is a system to follow how a place changes over time. It brings together satellite images, photos taken on site by people who live there or visit, and climate and terrain data, and arranges them on a timeline for each area."),
  },
  {
    h: L("Para qué sirve", "What it is for"),
    p: L("Para que lo que la gente ve en su territorio quede como evidencia que otros puedan comprobar. Cada foto y cada cifra queda con su huella digital y su fecha en un expediente firmado, que se puede presentar ante una autoridad o un juzgado.",
      "So that what people see in their territory becomes evidence others can check. Each photo and each figure is kept with its digital fingerprint and date in a signed case file that can be presented to an authority or a court."),
  },
  {
    h: L("Por qué existe", "Why it exists"),
    p: L("Quien vive un problema, como una costa que avanza sobre las casas o un río que se desborda cada invierno, muchas veces no tiene cómo demostrarlo, y los datos que existen están dispersos o en manos de pocos. Una prueba que cualquiera puede verificar cambia esa conversación.",
      "People living through a problem, such as a coast advancing on their homes or a river that floods every winter, often have no way to prove it, and the data that exist are scattered or held by a few. Evidence that anyone can verify changes that conversation."),
  },
  {
    h: L("Para quién es", "Who it is for"),
    p: L("Para comunidades, juntas de acción comunal, pescadores, campesinos, organizaciones sociales, investigadores, periodistas y entidades públicas o privadas que necesiten seguir un territorio, en cualquier lugar del mundo.",
      "For communities, neighbourhood boards, fishers, farmers, social organisations, researchers, journalists and public or private bodies that need to follow a territory, anywhere in the world."),
  },
];

export default function Home() {
  const ids = Object.keys(MODULES) as ModuleId[];
  return <div className="home">
    <header className="home-top">
      <p className="me-brand"><LogoMark size={48} /><span>SAT<i>·</i>GRD</span></p>
      <LangSwitch />
    </header>
    <section className="home-hero">
      <h1>{TAGLINE}</h1>
      <p className="home-open"><span className="home-badge">{L("Acceso público y gratuito", "Public and free access")}</span>
        {L("Cualquier persona puede crear una cuenta para tomar fotos o para observar un área, y cualquier persona puede verificar un expediente sin registrarse.", "Anyone can create an account to take photos or to observe an area, and anyone can verify a case file without signing up.")}</p>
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
    <section className="home-about">
      {ABOUT.map((a) => <div key={a.h}><h3>{a.h}</h3><p>{a.p}</p></div>)}
    </section>
    <footer className="home-foot">
      <a href="/registro">{L("Crear una cuenta", "Create an account")}</a>
      <a href="/privacidad">{L("Tratamiento de datos", "Data notice")}</a>
      <a href="https://github.com/emerbox00/sat-grd" rel="noopener">{L("Código abierto (AGPL 3.0)", "Open source (AGPL 3.0)")}</a>
    </footer>
  </div>;
}
