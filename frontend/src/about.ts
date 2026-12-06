import { L } from "./i18n";

/** Párrafo de la página principal: qué hace SAT-GRD en pocas líneas. */
export const SUMMARY = L(
  "SAT-GRD convierte lo que la gente ve en su territorio en pruebas que cualquiera puede comprobar. Quien vive o visita un lugar toma fotos con el celular, y el sistema las une con imágenes de satélite desde 2018 en una línea de tiempo que muestra qué cambió y desde cuándo. Todo queda en un expediente firmado: si alguien altera una foto o una cifra, se nota. Ese expediente se puede presentar ante una autoridad o un juzgado. El acceso es público y gratuito, y sirve para cualquier lugar del mundo.",
  "SAT-GRD turns what people see in their territory into evidence anyone can check. People who live in or visit a place take photos with their phone, and the system joins them with satellite images since 2018 on a timeline that shows what changed and since when. Everything goes into a signed case file: if someone alters a photo or a figure, it shows. That case file can be presented to an authority or a court. Access is public and free, and it works for any place in the world.",
);

/** Definición detallada: se muestra en /acerca, enlazada desde la página principal y desde cada módulo. */
export const ABOUT: { h: string; p: string }[] = [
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

