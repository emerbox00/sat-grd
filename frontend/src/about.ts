import { L } from "./i18n";

/** Párrafo de la página principal (texto aprobado por Emerson Martínez Palacios, 6 dic 2026). */
export const SUMMARY = L(
  "SAT-GRD es un sistema que demuestra los cambios del territorio: convierte lo que la gente ve en pruebas que cualquiera puede comprobar. Quien habita o visita un lugar toma fotos con el celular, y cada foto queda protegida contra alteraciones. El sistema las relaciona con imágenes de satélite en una línea de tiempo que muestra qué cambió y desde cuándo, y genera alertas e indicadores que ayudan a anticipar un riesgo antes de que se convierta en desastre. Todo queda en un expediente firmado que se puede presentar ante una autoridad pública o una organización privada para sustentar técnicamente ese riesgo. El acceso es público y gratuito, en cualquier lugar del mundo.",
  "SAT-GRD is a system that demonstrates changes in a territory: it turns what people see into evidence anyone can check. People who live in or visit a place take photos with their phone, and each photo is protected against tampering. The system relates them to satellite images on a timeline that shows what changed and since when, and it produces alerts and indicators that help anticipate a risk before it becomes a disaster. Everything goes into a signed case file that can be presented to a public authority or a private organisation to support that risk technically. Access is public and free, anywhere in the world.",
);

/** Definición detallada, en /acerca. Cada apartado tiene varios párrafos. */
export const ABOUT: { h: string; p: string[] }[] = [
  {
    h: L("Qué es", "What it is"),
    p: [
      L("SAT-GRD es un sistema para seguir los cambios de un lugar a lo largo del tiempo y dejarlos documentados de forma que otros puedan revisarlos. Cada lugar que se sigue se llama área: puede ser un tramo de costa, una ciénaga, un barrio junto a un arroyo, un cultivo o un terraplén.",
        "SAT-GRD is a system to follow how a place changes over time and to document those changes so others can review them. Each place being followed is called an area: a stretch of coast, a wetland, a neighbourhood next to a stream, a crop field or an embankment."),
      L("Para cada área el sistema reúne imágenes de satélite, fotos tomadas en el sitio por quienes lo habitan o lo visitan, y datos de clima y relieve. Con todo eso arma una línea de tiempo en la que se ve, fecha por fecha, cómo estaba el lugar y cómo está ahora.",
        "For each area the system gathers satellite images, photos taken on site by people who live there or visit, and climate and terrain data. With all of that it builds a timeline that shows, date by date, how the place was and how it is now."),
      L("Tiene tres módulos que trabajan juntos. OBSERVAR es donde se crean las áreas y se analiza lo que pasa en ellas. CAPTURAR es la aplicación del celular para tomar fotos en el terreno. VERIFICAR permite a cualquier persona comprobar que un expediente no fue alterado.",
        "It has three modules that work together. OBSERVE is where areas are created and what happens in them is analysed. CAPTURE is the phone app for taking photos in the field. VERIFY lets anyone check that a case file was not altered."),
    ],
  },
  {
    h: L("Para qué sirve", "What it is for"),
    p: [
      L("Sirve para que lo que una comunidad ve en su territorio quede como evidencia. Una foto suelta en un grupo de mensajes se pierde o se discute; una foto con su ubicación, su hora y su huella digital, puesta junto a diez años de imágenes de satélite, es mucho más difícil de ignorar.",
        "It turns what a community sees in its territory into evidence. A loose photo in a chat group gets lost or disputed; a photo with its location, time and digital fingerprint, placed next to years of satellite images, is much harder to ignore."),
      L("El sistema calcula cuánto ha cambiado el lugar frente a sus primeros años con datos: cuántos metros retrocedió una orilla, cuántas hectáreas perdió una ciénaga, cuánto creció lo construido. Cuando un cambio supera el umbral que se definió para esa área, aparece una alerta.",
        "The system measures how much the place has changed against its first years with data: how many metres a shoreline retreated, how many hectares a wetland lost, how much the built-up area grew. When a change goes beyond the threshold set for that area, an alert appears."),
      L("Todo eso se puede exportar o publicar como un expediente firmado, que se presenta ante una autoridad pública, una empresa, una aseguradora o un juzgado para sustentar técnicamente que existe un riesgo y desde cuándo.",
        "All of this can be exported or published as a signed case file, to be presented to a public authority, a company, an insurer or a court to support technically that a risk exists and since when."),
    ],
  },
  {
    h: L("Por qué existe", "Why it exists"),
    p: [
      L("Quien vive un problema, como una costa que avanza sobre las casas o un río que se desborda cada invierno, muchas veces no tiene cómo demostrarlo. Sabe que el cambio es real porque lo ve todos los días, pero cuando lo cuenta le piden estudios, cifras o fechas que no tiene.",
        "People living through a problem, such as a coast advancing on their homes or a river that floods every winter, often have no way to prove it. They know the change is real because they see it every day, but when they report it they are asked for studies, figures or dates they do not have."),
      L("Al mismo tiempo, los datos que podrían respaldarlos existen: hay satélites que fotografían cada lugar del planeta cada pocos días desde hace años. Pero esos datos están dispersos, en formatos técnicos y al alcance de pocos.",
        "At the same time, the data that could back them up exist: satellites have photographed every place on the planet every few days for years. But those data are scattered, in technical formats and within reach of few."),
      L("SAT-GRD junta las dos cosas: lo que la gente ve y lo que el satélite registró. Y lo hace de manera que el resultado se pueda verificar sin tener que confiar en quien lo produjo, porque una prueba que cualquiera puede comprobar cambia la conversación con quien tiene que tomar una decisión.",
        "SAT-GRD brings the two together: what people see and what the satellite recorded. It does so in a way that the result can be verified without having to trust whoever produced it, because evidence anyone can check changes the conversation with whoever has to make a decision."),
    ],
  },
  {
    h: L("Para quién es", "Who it is for"),
    p: [
      L("Para las comunidades que viven el problema: juntas de acción comunal, pescadores, campesinos, consejos comunitarios, asociaciones de vecinos. Ellas son las que mejor conocen el lugar y las que toman las fotos.",
        "For the communities living the problem: neighbourhood boards, fishers, farmers, community councils, residents' associations. They know the place best and they take the photos."),
      L("Para quienes acompañan y analizan: organizaciones sociales, universidades, investigadores y periodistas que necesitan datos ordenados y con fuente para sostener lo que dicen.",
        "For those who accompany and analyse: social organisations, universities, researchers and journalists who need ordered, sourced data to back up what they say."),
      L("Y para quienes deciden: alcaldías, entidades de gestión del riesgo, autoridades ambientales, empresas y aseguradoras, que reciben el expediente y pueden comprobarlo por su cuenta. El sistema funciona en cualquier lugar del mundo y no depende de un país ni de una institución.",
        "And for those who decide: municipalities, disaster-risk agencies, environmental authorities, companies and insurers, who receive the case file and can check it themselves. The system works anywhere in the world and does not depend on a country or an institution."),
    ],
  },
];

/** Cómo funciona, paso a paso. */
export const HOW: { mod: "observar" | "capturar" | "verificar"; h: string; p: string }[] = [
  { mod: "observar", h: L("Delimitar el área", "Define the area"),
    p: L("En OBSERVAR se busca el lugar en el mapa, por nombre o por coordenadas, y se dibuja su contorno. También se puede crear a partir de las fotos de un sitio nuevo: el sistema agrupa las que están cerca y propone el polígono.",
      "In OBSERVE the place is found on the map, by name or coordinates, and its outline is drawn. It can also be created from photos of a new site: the system groups nearby photos and proposes the polygon.") },
  { mod: "capturar", h: L("Tomar fotos en el sitio", "Take photos on site"),
    p: L("Con CAPTURAR, quien está en el lugar toma la foto. El teléfono registra la ubicación, la hora, la distancia a lo que se fotografía y si la persona es habitante o visitante, y calcula la huella digital de la foto antes de enviarla. Si no hay señal, guarda todo y lo envía cuando vuelve la conexión.",
      "With CAPTURE, whoever is on site takes the photo. The phone records the location, time, distance to the subject and whether the person lives there or is visiting, and computes the photo's digital fingerprint before sending it. Without signal, it stores everything and sends it when the connection returns.") },
  { mod: "observar", h: L("Mirar el pasado", "Look at the past"),
    p: L("El sistema revisa las imágenes de satélite Sentinel-2 desde 2018, una por mes, y las de radar Sentinel-1, que ven a través de las nubes. Con ellas mide la orilla, el verdor, el agua, el suelo desnudo, las áreas quemadas y lo construido, y suma datos de lluvia, temperatura y relieve.",
      "The system reviews Sentinel-2 satellite images since 2018, one per month, and Sentinel-1 radar images, which see through clouds. With them it measures the shoreline, greenness, water, bare soil, burned areas and built-up surface, and adds rainfall, temperature and terrain data.") },
  { mod: "observar", h: L("Comparar y alertar", "Compare and alert"),
    p: L("La línea de tiempo pone lado a lado la vista satelital, una vista gráfica a escala, las fotos de campo y los datos del área. Cada cifra se compara con lo que se midió antes en el mismo sitio, y cuando un cambio supera el umbral definido, el sistema genera una alerta.",
      "The timeline places side by side the satellite view, a to-scale graphic view, the field photos and the area data. Each figure is compared with what was measured earlier at the same site, and when a change goes beyond the set threshold, the system raises an alert.") },
  { mod: "verificar", h: L("Firmar y verificar", "Sign and verify"),
    p: L("Cada registro se encadena con el anterior, de modo que cambiar uno rompe la cadena. El expediente se firma digitalmente y se puede publicar. En VERIFICAR, cualquier persona, sin cuenta, comprueba en su propio navegador que las fotos, las cifras y la firma son las originales.",
      "Each record is chained to the previous one, so changing one breaks the chain. The case file is digitally signed and can be published. In VERIFY, anyone, without an account, checks in their own browser that the photos, figures and signature are the originals.") },
];

/** Lo que el sistema no puede demostrar: dicho de frente para que nadie lo descubra después. */
export const LIMITS: string[] = [
  L("La hora y la ubicación de una foto las declara el teléfono. El sistema las registra y detecta incoherencias, pero no puede probar que sean exactas.",
    "A photo's time and location are declared by the phone. The system records them and detects inconsistencies, but cannot prove they are exact."),
  L("Las imágenes de satélite tienen píxeles de 10 m. Sirven para cambios de cierto tamaño; una grieta en una pared o un poste caído no se ven desde el espacio.",
    "Satellite images have 10 m pixels. They work for changes of some size; a crack in a wall or a fallen pole cannot be seen from space."),
  L("«Antes» es lo que se midió en los primeros años con datos, desde 2018. No quiere decir que entonces el lugar estuviera bien: el problema puede venir de más atrás.",
    "“Before” is what was measured in the first years with data, since 2018. It does not mean the place was fine then: the problem may go further back."),
  L("Las alertas y los indicadores ayudan a ver un riesgo a tiempo, pero no reemplazan el estudio de un especialista ni una inspección en el terreno.",
    "Alerts and indicators help spot a risk in time, but they do not replace a specialist's study or an on-site inspection."),
];
