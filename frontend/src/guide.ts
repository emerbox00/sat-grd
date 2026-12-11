import { L } from "./i18n";

/** Guía de uso de SAT-GRD, en español e inglés. Se muestra en /guia.
 *  Cada sección es un módulo o un tema; cada paso tiene su propio ancla (#id) para enlazarlo desde la pantalla
 *  donde se usa. Las capturas están en public/guia/<idioma>/<img>.webp y se regeneran con
 *  e2e/capturas_guia.py cuando cambia la interfaz. */

export type GuideStep = { id: string; h: string; p: string[]; img?: string; alt?: string; tip?: string; mobile?: boolean };
export type GuideSection = { id: string; mod?: "observar" | "capturar" | "verificar"; h: string; intro: string; steps: GuideStep[] };

export const GUIDE: GuideSection[] = [
  {
    id: "empezar",
    h: L("Antes de empezar", "Before you start"),
    intro: L("SAT-GRD funciona en el navegador, en computador o en celular, y no hay que instalar nada para usarlo. Esto es lo que conviene saber antes del primer paso.",
      "SAT-GRD runs in the browser, on a computer or a phone, and there is nothing to install to use it. This is what is worth knowing before the first step."),
    steps: [
      {
        id: "modulos", h: L("Tres módulos para tres tareas", "Three modules for three tasks"),
        p: [
          L("OBSERVAR es la mesa de trabajo: allí se crean las áreas, se revisa la línea de tiempo y se atienden las alertas. Se usa mejor en un computador.",
            "OBSERVE is the workbench: areas are created there, the timeline is reviewed and alerts are handled. It works best on a computer."),
          L("CAPTURAR es para el terreno. Desde el celular se toman fotos que quedan con su ubicación, su hora y una huella digital que permite saber si alguien las cambió después.",
            "CAPTURE is for the field. Photos are taken from the phone and keep their location, their time and a digital fingerprint that shows whether anyone changed them later."),
          L("VERIFICAR lo puede usar cualquiera, sin cuenta. Sirve para comprobar que un expediente que alguien le entregó es el mismo que registró el sistema.",
            "VERIFY can be used by anyone, without an account. It checks that a case file someone handed you is the same one the system recorded."),
        ],
      },
      {
        id: "cuenta", h: L("Crear una cuenta y elegir un rol", "Create an account and choose a role"),
        p: [
          L("Para OBSERVAR y CAPTURAR hace falta una cuenta. Al registrarse se indica qué quiere hacer: el rol de capturador permite tomar fotos y el de observador permite crear áreas y analizarlas. Una misma persona puede tener los dos.",
            "OBSERVE and CAPTURE need an account. When you sign up you say what you want to do: the capturer role lets you take photos and the observer role lets you create and analyse areas. One person can have both."),
          L("Algunos roles los aprueba la administración. Mientras tanto la cuenta queda en espera, y en Mi cuenta se ve qué está pendiente.",
            "Some roles are approved by the administration. Until then the account waits, and My account shows what is pending."),
        ],
        tip: L("El idioma se cambia con los botones ES y EN, arriba a la derecha. Se guarda en el navegador para los tres módulos.",
          "Change the language with the ES and EN buttons at the top right. It is saved in the browser for all three modules."),
      },
      {
        id: "ayuda", h: L("La ayuda dentro de las pantallas", "Help inside the screens"),
        p: [
          L("Arriba, en todas las pantallas de OBSERVAR y en CAPTURAR, está el botón «Ayuda». Abre un panel que explica para qué sirve la pantalla en la que está, qué hacer allí y qué significan las palabras técnicas que aparecen. Desde ese panel se llega a la parte de esta guía que la explica paso a paso.",
            "At the top of every OBSERVE screen and in CAPTURE there is a “Help” button. It opens a panel that explains what the current screen is for, what to do there and what the technical words on it mean. From that panel you can jump to the part of this guide that explains it step by step."),
          L("Junto a las palabras técnicas hay una «i» azul. Al pasar el cursor por encima aparece la definición; en el celular, se toca. Se cierra al retirar el cursor, tocando fuera o con la tecla Esc.",
            "Next to technical words there is a blue “i”. Hovering over it shows the definition; on a phone, tap it. It closes when the pointer moves away, when you tap outside or press Esc."),
        ],
      },
    ],
  },
  {
    id: "recorrido",
    h: L("El recorrido completo", "The whole journey"),
    intro: L("Así se conecta todo, desde que alguien nota un cambio en su territorio hasta que una autoridad recibe un expediente que puede comprobar por su cuenta. Cada paso tiene su explicación detallada más abajo.",
      "This is how it all connects, from the moment someone notices a change in their territory until an authority receives a case file it can check for itself. Each step is explained in detail further down."),
    steps: [
      { id: "r1", h: L("1. Se delimita el lugar", "1. The place is outlined"), img: "area-nueva",
        alt: L("Mapa con el contorno de un área dibujado", "Map with the outline of an area drawn on it"),
        p: [L("En OBSERVAR se busca el sitio en el mapa y se dibuja su contorno. Ese contorno es el área: todo lo que el sistema mida o reciba se refiere a ella.",
          "In OBSERVE you find the site on the map and draw its outline. That outline is the area: everything the system measures or receives refers to it.")] },
      { id: "r2", h: L("2. El satélite cuenta el pasado", "2. The satellite tells the past"), img: "linea-tiempo",
        alt: L("Línea de tiempo con imagen de satélite y vista gráfica", "Timeline with a satellite image and a graphic view"),
        p: [L("El sistema busca las imágenes de satélite del área desde 2018 y mide en cada una la orilla, el verdor, el agua o el suelo desnudo. Así se ve cómo estaba el lugar antes de que nadie tomara una foto.",
          "The system looks up satellite images of the area since 2018 and measures the shoreline, greenness, water or bare soil in each one. That shows how the place was before anyone took a photo.")] },
      { id: "r3", h: L("3. La gente aporta lo que ve", "3. People add what they see"), img: "captura", mobile: true,
        alt: L("Pantalla de captura en un celular", "Capture screen on a phone"),
        p: [L("Quienes viven o pasan por el lugar toman fotos con CAPTURAR. Cada foto entra a la línea de tiempo junto a la imagen de satélite de esa fecha.",
          "People who live in or pass through the place take photos with CAPTURE. Each photo enters the timeline next to that date's satellite image.")] },
      { id: "r4", h: L("4. Un cambio grande abre una alerta", "4. A large change opens an alert"), img: "alerta",
        alt: L("Detalle de una alerta con la decisión y la inspección", "Alert detail with the decision and the inspection"),
        p: [L("Cuando una cifra se sale de lo esperado, aparece una alerta. Alguien la revisa, puede pedir una foto de campo para confirmarla y deja escrita su decisión.",
          "When a figure goes beyond what is expected, an alert appears. Someone reviews it, can ask for a field photo to confirm it and writes down the decision.")] },
      { id: "r5", h: L("5. Todo queda en un expediente firmado", "5. Everything goes into a signed case file"), img: "herramientas",
        alt: L("Herramientas del área con el expediente firmado", "Area tools with the signed case file"),
        p: [L("Las fotos, las cifras y las decisiones se encadenan una tras otra y se firman. El expediente se descarga como ZIP o se publica con un enlace.",
          "Photos, figures and decisions are chained one after another and signed. The case file is downloaded as a ZIP or published with a link.")] },
      { id: "r6", h: L("6. Cualquiera lo comprueba", "6. Anyone can check it"), img: "verificar",
        alt: L("Resultado de VERIFICAR con todas las comprobaciones en verde", "VERIFY result with every check in green"),
        p: [L("Quien recibe el expediente lo abre en VERIFICAR. Las comprobaciones corren en su propio navegador, así que no necesita confiar en quien se lo entregó.",
          "Whoever receives the case file opens it in VERIFY. The checks run in their own browser, so they do not need to trust whoever handed it over.")] },
    ],
  },
  {
    id: "observar", mod: "observar",
    h: L("OBSERVAR, paso a paso", "OBSERVE, step by step"),
    intro: L("OBSERVAR tiene un menú a la izquierda. En Áreas están los lugares que se siguen, en Alertas lo que necesita revisión y en el Mapa todo junto. Casi todo el trabajo pasa dentro de un área.",
      "OBSERVE has a menu on the left. Areas holds the places being followed, Alerts what needs review and the Map everything together. Most of the work happens inside an area."),
    steps: [
      {
        id: "buscar", h: L("Buscar", "Search"),
        p: [
          L("El buscador de arriba tiene un selector con cinco maneras de buscar, y la caja muestra un ejemplo de cada una. «Áreas» busca por nombre o código (AR-…). «Lugares» busca municipios, playas, ríos o direcciones en el mapa del mundo. «Coordenadas» acepta decimales, como 11.2452, -73.5551, o grados, minutos y segundos, como 11°14'43\" N 73°33'18\" O. «Alertas» busca por código (AL-…), por título o por el nombre del área. «Todo» busca en todo a la vez.",
            "The search box at the top has a selector with five ways to search, and the box shows an example of each. “Areas” searches by name or code (AR-…). “Places” looks up towns, beaches, rivers or addresses on the world map. “Coordinates” accepts decimals, such as 11.2452, -73.5551, or degrees, minutes and seconds, such as 11°14'43\" N 73°33'18\" W. “Alerts” searches by code (AL-…), title or area name. “All” searches everything at once."),
          L("Las áreas y las alertas aparecen mientras escribe. Los lugares del mapa se consultan al pulsar «Buscar» o Enter. Si escribe unas coordenadas, el primer resultado lleva el mapa a ese punto.",
            "Areas and alerts appear as you type. Places on the map are looked up when you press “Search” or Enter. If you type coordinates, the first result takes the map to that point."),
          L("Desde la tercera letra también aparecen sugerencias de lugares, y puede elegir una sin terminar de escribir. Si busca un lugar en el mapa global y luego pulsa «Nueva área», el formulario abre en ese mismo punto y con esa búsqueda escrita.",
            "From the third letter, place suggestions also appear, and you can pick one before you finish typing. If you look up a place on the global map and then press “New area”, the form opens at that same point with that search already typed."),
        ],
      },
      {
        id: "crear-area", h: L("Crear un área", "Create an area"), img: "area-nueva",
        alt: L("Formulario de área nueva con el mapa y el polígono dibujado", "New area form with the map and the drawn polygon"),
        p: [
          L("Entre a Áreas y pulse «+ Nueva área». Busque el lugar por nombre o escriba sus coordenadas, y elija cómo dibujarlo: un polígono para una zona, una línea para un tramo de costa o de río, un punto para una estructura.",
            "Go to Areas and press “+ New area”. Search the place by name or type its coordinates, and choose how to draw it: a polygon for a zone, a line for a stretch of coast or river, a point for a structure."),
          L("Después llene el nombre y elija la categoría tocando su ícono. Debajo aparece en una frase a qué se refiere; la misma explicación sale al pasar el cursor por cada dominio del menú de la izquierda.",
            "Then fill in the name and pick the category by tapping its icon. A sentence below explains what it covers; the same explanation appears when you hover over each domain in the left menu."),
          L("La categoría decide qué se va a medir. Al elegirla, la sección «Indicadores aplicables» marca sola los indicadores de ese tipo de lugar (una costa mide la orilla, un cultivo mide el verdor) y dice por qué. Cada indicador explica en una línea qué mide y lleva etiquetas con las fuentes de las que sale.",
            "The category decides what will be measured. When you pick it, the “Applicable indicators” section ticks the indicators for that kind of place by itself (a coast measures the shoreline, a crop measures greenness) and says why. Each indicator explains in one line what it measures and carries tags with the sources it comes from."),
          L("Las fuentes van después porque dependen de los indicadores: se marcan solas las que hacen falta, cada una dice qué es, qué límite tiene y qué indicador la usa. Si quita una que hace falta, el formulario avisa cuál indicador se quedaría sin datos. Si cambió algo y quiere empezar de nuevo, use «Volver a lo recomendado».",
            "Sources come after because they depend on the indicators: the ones needed are ticked automatically, and each says what it is, its main limit and which indicator uses it. If you remove one that is needed, the form tells you which indicator would be left without data. If you changed something and want to start over, use “Back to the recommendation”."),
        ],
        tip: L("Si alguien ya creó un área en el mismo sitio, el sistema le avisa antes de guardar. Es mejor sumar fotos a esa área que tener dos.",
          "If someone already created an area at the same site, the system warns you before saving. It is better to add photos to that area than to have two."),
      },
      {
        id: "deslizamiento", h: L("Seguir posibles deslizamientos", "Watch for possible landslides"),
        p: [
          L("Las áreas de Geodinámica y terreno siguen tres cosas, además del movimiento medido. Al guardar el área se calcula la pendiente con el modelo de elevación. Cada día se compara la lluvia de los últimos 3, 7 y 30 días con la que solo se supera el 5 % de los días en ese mismo lugar. Y en CAPTURAR, al fotografiar el área, aparece una lista corta de señales: grietas, árboles o postes inclinados, agua que brota, escalones en el terreno o caída de piedras.",
            "Geodynamics and terrain areas follow three things besides measured movement. When the area is saved, its slope is computed from the elevation model. Every day the rain of the last 3, 7 and 30 days is compared with what is exceeded only 5 % of days at that same place. And in CAPTURE, when photographing the area, a short list of signs appears: cracks, leaning trees or poles, seeping water, steps in the ground or falling rocks."),
          L("En la pestaña de indicadores, un recuadro dice en palabras si hay condiciones favorables a deslizamiento y por qué. Si el terreno es casi plano, la lluvia sola no activa avisos; una señal marcada en campo los vuelve a activar, porque el modelo de 90 m no ve los taludes pequeños.",
            "In the indicators tab, a box says in words whether there are conditions favourable to landslides and why. If the ground is almost flat, rain alone does not trigger warnings; a sign marked in the field turns them back on, because the 90 m model cannot see small cuts."),
        ],
        tip: L("No es un pronóstico. Sirve para decidir dónde mirar primero. Las alertas oficiales son del Servicio Geológico Colombiano, el IDEAM y la UNGRD. El umbral de lluvia es provisional hasta calibrarlo con deslizamientos registrados en la zona.",
          "It is not a forecast. It helps decide where to look first. Official warnings come from the Colombian Geological Survey, IDEAM and UNGRD. The rain threshold is provisional until it is calibrated with landslides recorded in the area."),
      },
      {
        id: "dominios-riesgo", h: L("Lo que vigila cada dominio", "What each domain watches"),
        p: [
          L("Cada dominio junta lo que se ve desde el satélite, lo que dicen las fuentes abiertas y lo que reporta la gente, y lo compara con lo habitual en ese mismo lugar.",
            "Each domain brings together what satellites see, what open sources say and what people report, and compares it with what is usual at that same place."),
          L("Hidrología y costas: el caudal pronosticado del río frente a la crecida que tiene cada 2 años (GloFAS), la lluvia de 3, 7 y 30 días, el oleaje de los próximos 7 días y las casas a 30 m o menos de un cauce o del mar. Riesgos naturales: los focos de calor de los satélites VIIRS (NASA FIRMS) a 2 km o menos y la racha sin lluvia. Agricultura: el balance entre lluvia y evaporación de 90 días frente a los mismos meses de otros años. Crecimiento urbano: cuántas casas quedan en ladera empinada o en la ronda de un río. Infraestructura: la lluvia, la creciente y las señales de deterioro que pueden afectar la obra.",
            "Hydrology and coasts: the forecast river flow against its 2-year flood (GloFAS), 3-, 7- and 30-day rain, waves for the next 7 days and houses within 30 m of a channel or the sea. Natural hazards: VIIRS satellite hotspots (NASA FIRMS) within 2 km and the dry spell. Agriculture: the 90-day balance between rain and evaporation against the same months of other years. Urban growth: how many houses sit on steep slopes or in a river's riparian strip. Infrastructure: the rain, floods and signs of deterioration that can affect the structure."),
          L("Todas las áreas cuentan además edificaciones, vías y servicios esenciales cercanos según OpenStreetMap, para saber quiénes y qué están expuestos. Estos datos se consultan solos: los diarios una vez al día y la exposición una vez al mes.",
            "Every area also counts nearby buildings, roads and essential services from OpenStreetMap, to know who and what is exposed. These data are fetched automatically: daily ones once a day and exposure once a month."),
        ],
        tip: L("Los focos de calor necesitan una clave gratuita de NASA FIRMS (FIRMS_MAP_KEY) configurada en el servidor. Sin ella, ese indicador lo indica y los demás siguen funcionando.",
          "Hotspots need a free NASA FIRMS key (FIRMS_MAP_KEY) set on the server. Without it, that indicator says so and the rest keep working."),
      },
      {
        id: "informe", h: L("El informe del área", "The area report"),
        p: [
          L("La pestaña «Informe» de cada área cuenta en cinco partes lo que muestran los datos: qué se observa hoy, cómo ha cambiado, qué puede pasar, quiénes y qué están expuestos, y qué se recomienda, con plazo, nivel de urgencia y responsable.",
            "Each area's “Report” tab tells in five parts what the data show: what is observed today, how it has changed, what could happen, who and what is exposed, and what is recommended, with a deadline, urgency level and who is responsible."),
          L("No lo escribe una inteligencia artificial: lo arman reglas fijas a partir de los indicadores, y cada párrafo muestra los códigos de los indicadores de los que sale. El mismo texto va firmado dentro del expediente y en el PDF, y el verificador lo muestra. Quien administra el área puede agregar una nota propia, que va aparte y con su nombre.",
            "It is not written by artificial intelligence: fixed rules build it from the indicators, and each paragraph shows the codes of the indicators it comes from. The same text goes signed inside the case file and the PDF, and the verifier shows it. Whoever manages the area can add their own note, which goes separately and with their name."),
        ],
        tip: L("Las recomendaciones nombran a quién le toca actuar (por ejemplo el Consejo Municipal de Gestión del Riesgo de Desastres) para que el expediente sirva de base a un plan de acción.",
          "Recommendations name who should act (for example the Municipal Disaster Risk Management Council) so that the case file can ground an action plan."),
      },
      {
        id: "fuentes-oficiales", h: L("Fuentes oficiales y población", "Official sources and population"),
        p: [
          L("En áreas de Colombia, SAT-GRD lee cada día las alertas que publica el IDEAM: por deslizamientos y por incendios de la vegetación para el municipio, y la alerta hidrológica para la subzona hidrográfica donde está el área. También toma el nivel del río en la estación automática del IDEAM más cercana (30 km o menos) y lo compara con lo que esa estación ha marcado en los últimos tres años.",
            "For areas in Colombia, SAT-GRD reads the alerts IDEAM publishes every day: landslide and vegetation fire alerts for the municipality, and the flood alert for the hydrographic subzone the area is in. It also takes the river level at the nearest IDEAM automatic gauge (30 km or less) and compares it with what that gauge has recorded in the last three years."),
          L("El informe pone primero lo que dice el IDEAM y dice si los datos propios de SAT-GRD van en la misma dirección. Si no coinciden, manda la alerta oficial. La población sale del modelo WorldPop: cuántas personas viven en el área y 100 m alrededor, cuántas serían menores de 5 años o mayores de 65, y cuántas viven a 30 m o menos de un cauce.",
            "The report puts IDEAM's word first and says whether SAT-GRD's own data point the same way. If they disagree, the official alert prevails. Population comes from the WorldPop model: how many people live in the area and 100 m around it, how many would be under 5 or over 65, and how many live within 30 m of a stream."),
        ],
        tip: L("El municipio se identifica con el código DIVIPOLA del DANE y la subzona con el mapa de zonificación hidrográfica del IDEAM. Ambos quedan en el detalle de cada dato.",
          "The municipality is identified with DANE's DIVIPOLA code and the subzone with IDEAM's hydrographic zoning map. Both are kept in each data point's details."),
      },
      {
        id: "avisos", h: L("Avisos a la comunidad", "Community notices"),
        p: [
          L("En la pestaña «Avisos» se registran las personas que deben enterarse: el Consejo Municipal de Gestión del Riesgo, la Junta de Acción Comunal, líderes y vecinos. Solo se guardan sus datos si aceptaron recibir avisos, y cada correo trae un enlace para darse de baja.",
            "The “Notices” tab records the people who must be told: the Municipal Risk Council, the Community Action Board, leaders and neighbours. Their details are only kept if they agreed to receive notices, and every email has an unsubscribe link."),
          L("Cuando la urgencia del informe sube a «estar atentos» o «actuar ya», SAT-GRD arma un boletín de una página (qué pasa, quiénes están expuestos, qué hacer y a quién llamar) y lo envía por correo. Si la urgencia sigue alta, lo repite cada 3 días (actuar ya) o cada 14 (estar atentos); cuando vuelve a lo habitual, avisa que pasó. Para WhatsApp deja listo el mensaje con el enlace al boletín, que alguien del equipo envía desde su teléfono.",
            "When the report's urgency rises to “stay alert” or “act now”, SAT-GRD builds a one-page bulletin (what is happening, who is exposed, what to do and whom to call) and emails it. If urgency stays high, it repeats every 3 days (act now) or every 14 (stay alert); when it returns to normal, it says so. For WhatsApp it prepares the message with the bulletin link, which someone on the team sends from their phone."),
        ],
        tip: L("El boletín tiene un enlace público y una versión en PDF para imprimir y pegar en la cartelera del barrio.",
          "The bulletin has a public link and a PDF version to print and post on the neighbourhood board."),
      },
      {
        id: "eventos", h: L("Eventos ocurridos y calibración", "Past events and calibration"),
        p: [
          L("En «Eventos ocurridos» se anota lo que de verdad pasó: un deslizamiento, una creciente, un incendio. También se pueden traer las emergencias que el municipio reportó a la UNGRD desde 2019; como la UNGRD registra por municipio, una persona confirma cuáles ocurrieron en el área.",
            "“Past events” records what actually happened: a landslide, a flash flood, a fire. Emergencies the municipality reported to UNGRD since 2019 can also be imported; since UNGRD records by municipality, a person confirms which ones happened in the area."),
          L("Con los eventos confirmados, SAT-GRD reconstruye día por día el índice de lluvia, el de caudal y el de días secos y mide, para varios umbrales, cuántos eventos se habrían anticipado y cuántos días de alerta al año habría dado. Propone el umbral que acierta casi tanto como el mejor con menos alertas; solo se aplica si una persona lo confirma.",
            "With confirmed events, SAT-GRD rebuilds the rain, flow and dry-day indices day by day and measures, for several thresholds, how many events would have been anticipated and how many alert days per year it would have raised. It proposes the threshold that hits almost as well as the best one with fewer alerts; it is only applied if a person confirms it."),
        ],
      },
      {
        id: "mapa-riesgo", h: L("Mapa de riesgo", "Risk map"),
        p: [
          L("La pestaña «Mapa de riesgo» muestra dónde, dentro del área, está lo que dicen los datos: la mayor extensión de agua registrada y la de la última imagen, el agua vista por radar, las quemas, el suelo desnudo, la franja de ronda hídrica y cada edificación, marcada en rojo si está en la ronda y en naranja si está en ladera.",
            "The “Risk map” tab shows where, inside the area, the data point: the largest water extent recorded and the one in the latest image, water seen by radar, burns, bare soil, the riparian strip and each building, marked red if it is in the strip and orange if it is on a slope."),
        ],
        tip: L("Las manchas salen de los mismos píxeles de 10 m con los que se calculan las hectáreas; se simplifican para que el mapa cargue rápido en el teléfono.",
          "Patches come from the same 10 m pixels used to compute the hectares; they are simplified so the map loads quickly on a phone."),
      },
      {
        id: "editar-area", h: L("Editar, archivar o eliminar un área", "Edit, archive or delete an area"),
        p: [
          L("En la lista de Áreas monitoreadas, el botón «Editar» de cada fila abre la ficha técnica del área lista para editar (también se llega con «Editar metadatos» en la pestaña «Ficha técnica»). Allí se puede cambiar el nombre, el dominio y los demás datos. Si cambia el dominio, el área suma los indicadores del nuevo y conserva los que ya tenía, para no perder lo medido. El cambio queda en el historial con su nombre.",
            "In the Monitored areas list, each row's “Edit” button opens the area's technical sheet ready to edit (you can also get there with “Edit metadata” in the “Technical sheet” tab). There you can change the name, the domain and the other details. If you change the domain, the area adds the new domain's indicators and keeps the ones it had, so nothing already measured is lost. The change stays in the history with your name."),
          L("Quien creó un área ve en su fila, y al final de la ficha, dos botones más. «Archivar» la quita de las listas y del mapa sin borrar nada; queda en «Áreas archivadas», al final de la lista, donde se puede restaurar. «Eliminar» la borra para siempre con sus fotos, análisis, alertas y cadena de registros, y no se puede deshacer. Por eso no se permite eliminar un área que tenga fotos de otras personas o un expediente publicado: esa evidencia no es solo de quien la creó, y en ese caso se puede archivar.",
            "Whoever created an area sees two more buttons in its row and at the end of its sheet. “Archive” removes it from lists and the map without deleting anything; it goes to “Archived areas”, at the end of the list, where it can be restored. “Delete” erases it forever with its photos, analyses, alerts and chain of records, and cannot be undone. That is why an area with photos from other people or a published case file cannot be deleted: that evidence is not only its creator's, and it can be archived instead."),
        ],
      },
      {
        id: "pasado", h: L("Analizar el pasado", "Analyze the past"), img: "analizar-pasado",
        alt: L("Ventana para pedir el análisis del pasado", "Window to request the analysis of the past"),
        p: [
          L("Un área nueva empieza vacía. En la línea de tiempo, dentro del recuadro «Analizar el pasado», pulse «Pedir análisis», elija desde qué año y qué buscar, y pulse «Analizar». El sistema revisa una imagen de satélite por mes. Tarda unos minutos; puede seguir trabajando mientras tanto.",
            "A new area starts empty. On the timeline, inside the “Analyze the past” box, press “Request analysis”, choose from which year and what to look for, and press “Analyze”. The system reviews one satellite image per month. It takes a few minutes; you can keep working meanwhile."),
          L("Las imágenes ópticas no ven a través de las nubes. Para zonas muy nubladas conviene marcar también «Agua con radar», que usa Sentinel-1 y sí atraviesa la nubosidad.",
            "Optical images cannot see through clouds. For very cloudy places it helps to also tick “Water with radar”, which uses Sentinel-1 and does see through cloud cover."),
          L("Además de las imágenes, se pueden pedir registros de las últimas décadas: lluvias extremas, rachas secas, sequías, calor extremo y vientos fuertes desde 1980; crecientes del río desde 1984; oleaje alto; sismos cercanos; fases de El Niño y La Niña; focos de calor del último año, y posibles cicatrices de deslizamiento o quema en la serie de imágenes. Cada opción muestra con íconos de colores a qué dominios sirve, y vienen marcadas las del dominio del área.",
            "Besides images, you can request records from recent decades: extreme rain, dry spells, droughts, extreme heat and strong winds since 1980; river floods since 1984; high waves; nearby earthquakes; El Niño and La Niña phases; hotspots of the last year; and possible landslide or burn scars in the image series. Each option shows with coloured icons which domains it serves, and those of the area's domain come ticked."),
          L("Los episodios aparecen debajo de la línea de tiempo, en «Lo que ha pasado en el lugar», y el informe los usa: cuenta cuántas crecientes o sequías hubo, cruza los cambios de las imágenes con los eventos de esas semanas y dice si en la fase actual de El Niño o La Niña este lugar suele tener más aguaceros.",
            "The episodes appear below the timeline, in “What has happened at the place”, and the report uses them: it counts how many floods or droughts there were, matches image changes with the events of those weeks, and says whether in the current El Niño or La Niña phase this place usually gets more downpours."),
        ],
        tip: L("Los registros del pasado se leen en un punto y no tienen límite de tamaño: sirven aunque el área sea grande para las imágenes.",
          "Past records are read at one point and have no size limit: they work even if the area is too large for images."),
      },
      {
        id: "linea", h: L("Leer la línea de tiempo", "Read the timeline"), img: "linea-tiempo",
        alt: L("Línea de tiempo de un área con la imagen de satélite, la vista gráfica y los datos", "An area's timeline with the satellite image, the graphic view and the data"),
        p: [
          L("Arriba hay una regla con todas las fechas. Al elegir una, se muestran la imagen de satélite de ese día, una vista gráfica a la misma escala que resalta lo medido, y las fotos de campo cercanas a esa fecha.",
            "At the top there is a ruler with every date. Choosing one shows that day's satellite image, a graphic view at the same scale that highlights what was measured, and the field photos close to that date."),
          L("Debajo, el relato explica en palabras qué cambió frente a los primeros años y en cuánto. Las cifras siempre traen su incertidumbre: un retroceso de 12 m ± 10 m no es lo mismo que uno de 12 m ± 2 m.",
            "Below, the story explains in words what changed against the first years and by how much. Figures always carry their uncertainty: a retreat of 12 m ± 10 m is not the same as one of 12 m ± 2 m."),
          L("Debajo de las dos vistas está la evolución año por año. En una costa hay una curva por año a lo largo de la orilla, como en los estudios de erosión: arriba es hacia el mar, así que una curva que queda por debajo de la anterior muestra que la orilla entró en tierra. En los demás indicadores se ve el valor de cada imagen y la mediana de cada año. La misma gráfica va en el expediente, en VERIFICAR y en el PDF.",
            "Below the two views is the evolution year by year. On a coast there is one curve per year along the shoreline, as in erosion studies: up is towards the sea, so a curve below the previous one shows the shoreline moved inland. For other indicators you see each image's value and each year's median. The same chart goes into the case file, VERIFY and the PDF."),
        ],
      },
      {
        id: "comparar", h: L("Comparar dos fechas", "Compare two dates"), img: "comparar",
        alt: L("Deslizador que compara dos imágenes de satélite", "Slider comparing two satellite images"),
        p: [
          L("Debajo de la imagen de satélite está el botón «Comparar dos fechas con deslizador». Elija las dos fechas y arrastre la línea del centro para ver el antes y el después sobre el mismo encuadre.",
            "Below the satellite image there is the “Compare two dates with a slider” button. Pick the two dates and drag the centre line to see before and after on the same frame."),
        ],
        tip: L("Compare fechas de la misma época del año. Una ciénaga en marzo y en octubre puede verse muy distinta sin que nada grave haya pasado.",
          "Compare dates from the same time of year. A wetland in March and in October can look very different without anything serious having happened."),
      },
      {
        id: "estacional", h: L("¿Es normal para esta época del año?", "Is this normal for this time of year?"), img: "estacional",
        alt: L("Panel que compara el mes elegido con los mismos meses de otros años", "Panel comparing the chosen month with the same months of other years"),
        p: [
          L("Este panel compara el mes elegido con lo que se midió en ese mismo mes en los otros años. Así se separa lo que es propio de la temporada, como la sequía de cada verano, de lo que de verdad se sale de la costumbre.",
            "This panel compares the chosen month with what was measured in that same month in the other years. That separates what belongs to the season, such as every summer's drought, from what really breaks the pattern."),
          L("El resultado dice «normal», «inusual» o «muy inusual». Necesita al menos dos años de datos de ese mes; si no los hay, lo dice en lugar de adivinar.",
            "The result says “normal”, “unusual” or “very unusual”. It needs at least two years of data for that month; if there are not enough, it says so instead of guessing."),
        ],
      },
      {
        id: "alertas", h: L("Revisar una alerta y pedir una inspección", "Review an alert and request an inspection"), img: "alerta",
        alt: L("Detalle de una alerta con evidencia, inspección y decisión", "Alert detail with evidence, inspection and decision"),
        p: [
          L("Una alerta muestra qué cifra se salió del umbral, con qué evidencia y qué tan urgente es. Antes de decidir, puede pedir una inspección: elige a una persona con rol de capturador, escribe qué debe fotografiar y le pone una fecha límite. Esa persona la verá en su celular.",
            "An alert shows which figure went beyond the threshold, with what evidence and how urgent it is. Before deciding you can request an inspection: choose a person with the capturer role, write what to photograph and set a deadline. That person will see it on their phone."),
          L("Con la foto de campo en la mano, en «Decidir» se confirma o se descarta la alerta y se escribe por qué. La decisión queda en el historial con el nombre de quien la tomó.",
            "With the field photo in hand, under “Decide” you confirm or dismiss the alert and write why. The decision stays in the history with the name of whoever made it."),
        ],
      },
      {
        id: "herramientas", h: L("Herramientas del área", "Area tools"), img: "herramientas",
        alt: L("Tarjetas de expediente, aviso mensual, timelapse y sellos", "Cards for case file, monthly notice, timelapse and seals"),
        p: [
          L("Al final de la línea de tiempo están las herramientas. El expediente firmado se descarga como ZIP o se publica en VERIFICAR con un enlace que se puede compartir.",
            "At the end of the timeline are the tools. The signed case file is downloaded as a ZIP or published in VERIFY with a link that can be shared."),
          L("El análisis mensual revisa el área una vez al mes sin que nadie lo pida. Si activa «Recibir el aviso en mi correo», le llega un resumen con lo que encontró.",
            "The monthly analysis reviews the area once a month without anyone asking. If you turn on “Get the notice by email”, you receive a summary of what it found."),
          L("El timelapse arma un GIF o un video con las imágenes de satélite en orden, útil para mostrar el cambio en una reunión. Los sellos en Bitcoin dejan constancia pública de la fecha en que existía la cadena de registros.",
            "The timelapse builds a GIF or a video with the satellite images in order, useful to show the change in a meeting. The Bitcoin seals leave public proof of the date on which the chain of records existed."),
        ],
      },
    ],
  },
  {
    id: "capturar", mod: "capturar",
    h: L("CAPTURAR, paso a paso", "CAPTURE, step by step"),
    intro: L("CAPTURAR está hecho para el celular y para lugares con mala señal. Abra sat-grd.onrender.com/captura en el navegador del teléfono.",
      "CAPTURE is made for the phone and for places with poor signal. Open sat-grd.onrender.com/captura in the phone's browser."),
    steps: [
      {
        id: "instalar", h: L("Instalarla en el celular", "Install it on the phone"),
        p: [
          L("Pulse «Instalar» o, en el menú del navegador, «Agregar a la pantalla de inicio». Queda como una aplicación más y abre aunque no haya internet.",
            "Press “Install” or, in the browser menu, “Add to home screen”. It stays like any other app and opens even without internet."),
          L("La primera vez el teléfono pide permiso para usar la cámara y la ubicación. Sin la ubicación no se puede guardar la foto, porque una foto sin lugar no sirve como prueba.",
            "The first time, the phone asks for permission to use the camera and the location. Without the location the photo cannot be saved, because a photo with no place is useless as evidence."),
        ],
      },
      {
        id: "foto", h: L("Tomar una foto", "Take a photo"), img: "captura", mobile: true,
        alt: L("Pantalla de captura con el área, la foto y los datos del GPS", "Capture screen with the area, the photo and the GPS data"),
        p: [
          L("Elija el área, pulse «Tomar foto» y espere a que el GPS marque su posición. Luego responda si es habitante o visitante del lugar, a qué distancia está de lo que fotografía, y escriba una nota corta: qué se ve, dónde exactamente y desde cuándo.",
            "Choose the area, press “Take photo” and wait for the GPS to mark your position. Then answer whether you live there or are visiting, how far you are from what you are photographing, and write a short note: what can be seen, where exactly and since when."),
          L("Al guardar, el teléfono calcula la huella digital (SHA-256) de la foto. El servidor calcula la suya cuando la recibe, y si no coinciden, la foto queda marcada.",
            "When you save, the phone computes the photo's digital fingerprint (SHA-256). The server computes its own when it arrives, and if they do not match, the photo is flagged."),
        ],
        tip: L("Una buena foto de campo tiene algo que dé escala, como una persona, un poste o una casa, y se toma desde un punto al que se pueda volver para repetirla meses después.",
          "A good field photo includes something that gives scale, such as a person, a post or a house, and is taken from a spot you can return to and repeat it months later."),
      },
      {
        id: "sin-senal", h: L("Sin señal", "Without signal"),
        p: [
          L("Si no hay conexión, la captura se guarda en el teléfono y aparece como pendiente. Se envía sola cuando vuelve la señal, o con «Enviar ahora». Las pendientes se conservan aunque cierre la aplicación.",
            "Without a connection, the capture is stored on the phone and shows as pending. It is sent automatically when the signal returns, or with “Send now”. Pending captures are kept even if you close the app."),
        ],
      },
      {
        id: "sitio-nuevo", h: L("Un sitio que todavía no es un área", "A site that is not an area yet"),
        p: [
          L("Si lo que fotografía no está dentro de ningún área, elija «+ Sitio nuevo». La foto queda guardada igual, y en OBSERVAR alguien puede crear el área a partir de las fotos que se juntaron en ese lugar.",
            "If what you are photographing is not inside any area, choose “+ New site”. The photo is stored anyway, and in OBSERVE someone can create the area from the photos gathered at that place."),
        ],
      },
      {
        id: "inspeccion", h: L("Atender una inspección", "Handle an inspection"),
        p: [
          L("Cuando alguien le pide una foto para revisar una alerta, aparece arriba en «Inspecciones pedidas», con lo que hay que fotografiar y hasta cuándo. Pulse «Atender», vaya al punto y tome la foto como cualquier otra: queda unida a esa alerta.",
            "When someone asks you for a photo to review an alert, it appears at the top under “Requested inspections”, with what to photograph and by when. Press “Handle”, go to the spot and take the photo like any other: it is linked to that alert."),
        ],
      },
    ],
  },
  {
    id: "verificar", mod: "verificar",
    h: L("VERIFICAR, paso a paso", "VERIFY, step by step"),
    intro: L("VERIFICAR no necesita cuenta y no envía nada a ningún servidor: todas las comprobaciones se hacen en su navegador.",
      "VERIFY needs no account and sends nothing to any server: every check runs in your browser."),
    steps: [
      {
        id: "abrir", h: L("Abrir un expediente", "Open a case file"),
        p: [
          L("Si le compartieron un enlace, ábralo y el expediente se carga solo. Si busca uno que ya se publicó, en la pestaña «Expedientes publicados» puede encontrarlo por el nombre o el código del área.",
            "If you were sent a link, open it and the case file loads by itself. If you are looking for one that was already published, the “Published case files” tab lets you find it by the area's name or code."),
          L("Si le entregaron un archivo ZIP, elija «Cargar un archivo» y arrastre el ZIP completo, sin descomprimirlo. Luego pulse «Verificar».",
            "If you were given a ZIP file, choose “Load a file” and drop the whole ZIP, without unzipping it. Then press “Verify”."),
        ],
      },
      {
        id: "resultado", h: L("Leer el resultado", "Read the result"), img: "verificar",
        alt: L("Lista de comprobaciones de VERIFICAR", "VERIFY list of checks"),
        p: [
          L("Arriba aparece un resumen: o el expediente pasó todas las comprobaciones posibles, o tiene problemas. Debajo, cada comprobación dice qué se revisó: la firma digital, la cadena de registros, la huella de cada foto, el sello de tiempo y el timelapse.",
            "At the top there is a summary: either the case file passed every possible check, or it has problems. Below, each check says what was reviewed: the digital signature, the chain of records, each photo's fingerprint, the timestamp and the timelapse."),
          L("Si alguien cambió una sola foto o una cifra después de emitido el expediente, la comprobación correspondiente sale en rojo y dice cuál.",
            "If anyone changed a single photo or figure after the case file was issued, the matching check turns red and says which one."),
        ],
        tip: L("Para estar seguro de que el expediente lo firmó SAT-GRD y no otra persona, escriba en «Huella de la clave» la que publicó la organización y VERIFICAR la compara.",
          "To be sure the case file was signed by SAT-GRD and not by someone else, type the one the organisation published under “Key fingerprint” and VERIFY compares it."),
      },
      {
        id: "limites", h: L("Lo que la verificación no demuestra", "What verification does not prove"),
        p: [
          L("VERIFICAR demuestra que nada cambió desde que se registró. No demuestra que la ubicación o la hora que declaró el teléfono sean exactas, ni que la interpretación de una imagen sea la correcta. Esos límites están explicados en «Qué es SAT-GRD».",
            "VERIFY proves that nothing changed since it was recorded. It does not prove that the location or time declared by the phone are exact, nor that the reading of an image is the right one. Those limits are explained in “What is SAT-GRD”."),
        ],
      },
    ],
  },
];

/** Glosario: los términos técnicos que aparecen en la interfaz, en lenguaje llano. */
export const GLOSSARY: { id: string; t: string; d: string }[] = [
  { id: "g-area", t: L("Área", "Area"), d: L("El lugar que se sigue en el tiempo, dibujado como polígono, línea o punto.", "The place followed over time, drawn as a polygon, line or point.") },
  { id: "g-ndvi", t: L("Verdor (NDVI)", "Greenness (NDVI)"), d: L("Un número entre −1 y 1 que dice cuánta vegetación viva hay. Sube cuando el pasto o el cultivo crecen y baja cuando se secan o se cortan.", "A number between −1 and 1 that says how much living vegetation there is. It rises when grass or crops grow and drops when they dry out or are cut.") },
  { id: "g-sentinel", t: "Sentinel-2 / Sentinel-1", d: L("Satélites europeos gratuitos. Sentinel-2 toma fotos en color cada pocos días con píxeles de 10 m; Sentinel-1 es un radar que ve a través de las nubes.", "Free European satellites. Sentinel-2 takes colour images every few days with 10 m pixels; Sentinel-1 is a radar that sees through clouds.") },
  { id: "g-incertidumbre", t: L("Incertidumbre (±)", "Uncertainty (±)"), d: L("Cuánto puede variar una cifra por la resolución de la imagen y la calidad del dato. Un cambio menor que su incertidumbre no se puede afirmar.", "How much a figure may vary because of image resolution and data quality. A change smaller than its uncertainty cannot be claimed.") },
  { id: "g-umbral", t: L("Umbral", "Threshold"), d: L("El límite que se fija para un indicador en un área. Si la cifra lo pasa, se abre una alerta.", "The limit set for an indicator in an area. If the figure crosses it, an alert opens.") },
  { id: "g-inusual", t: L("Inusual / muy inusual", "Unusual / very unusual"), d: L("Comparación con el mismo mes de otros años. «Inusual» se aleja de lo habitual; «muy inusual» se aleja mucho más y merece revisión. El número z dice cuántas veces la variación normal separa el valor de lo habitual: desde 2 es inusual y desde 3,5, muy inusual.", "Comparison with the same month in other years. “Unusual” departs from the usual; “very unusual” departs much more and deserves review. The z number says how many times the normal variation separates the value from the usual: from 2 it is unusual and from 3.5, very unusual.") },
  { id: "g-referencia", t: L("Valor de referencia (línea base)", "Reference value (baseline)"), d: L("Lo que se midió en el mismo sitio al comienzo, por lo general en los primeros años con imágenes. Cada cifra nueva se compara con él.", "What was measured at the same site at the start, usually in the first years with images. Each new figure is compared with it.") },
  { id: "g-confianza", t: L("Confianza", "Confidence"), d: L("Qué tan sólida es la evidencia detrás de una alerta: cuántas imágenes la sostienen, si hay nubes o fechas de distinta temporada. Con confianza baja conviene pedir una foto de campo antes de decidir.", "How solid the evidence behind an alert is: how many images support it, whether there are clouds or dates from a different season. With low confidence it is wise to ask for a field photo before deciding.") },
  { id: "g-gps", t: L("Precisión del GPS (± m)", "GPS accuracy (± m)"), d: L("El margen que el propio teléfono declara para su posición. ±5 m es muy bueno; más de ±30 m suele pasar bajo techo o entre edificios, y conviene esperar unos segundos al aire libre.", "The margin the phone itself declares for its position. ±5 m is very good; more than ±30 m usually happens indoors or between buildings, and it is worth waiting a few seconds outdoors.") },
  { id: "g-hash", t: L("Huella digital (SHA-256)", "Digital fingerprint (SHA-256)"), d: L("Un código calculado a partir de un archivo. Si se cambia un solo píxel de la foto, el código cambia por completo.", "A code computed from a file. If a single pixel of the photo changes, the code changes completely.") },
  { id: "g-cadena", t: L("Cadena de registros", "Chain of records"), d: L("Cada registro del área incluye la huella del anterior. Cambiar o borrar uno rompe todos los que siguen, y VERIFICAR lo detecta.", "Each record of the area includes the previous one's fingerprint. Changing or deleting one breaks all the ones after it, and VERIFY detects it.") },
  { id: "g-firma", t: L("Firma digital", "Digital signature"), d: L("Una marca que solo SAT-GRD puede producir con su clave privada y que cualquiera puede comprobar con la clave pública.", "A mark only SAT-GRD can produce with its private key and anyone can check with the public key.") },
  { id: "g-sello", t: L("Sello de tiempo en Bitcoin", "Bitcoin timestamp"), d: L("Una constancia, registrada en la cadena de Bitcoin mediante OpenTimestamps, de que el expediente ya existía en una fecha. Nadie puede fecharlo hacia atrás.", "A proof, recorded on the Bitcoin chain through OpenTimestamps, that the case file already existed on a date. Nobody can backdate it.") },
  { id: "g-expediente", t: L("Expediente", "Case file"), d: L("El paquete firmado con las fotos, las cifras, las alertas y las decisiones de un área, listo para presentar ante una autoridad.", "The signed package with an area's photos, figures, alerts and decisions, ready to present to an authority.") },
  { id: "g-simulado", t: L("Datos de ejemplo", "Sample data"), d: L("Datos inventados para probar el sistema. Siempre llevan la etiqueta «ejemplo» y nunca se mezclan con datos reales en un expediente.", "Made-up data to try the system. They always carry the “sample” label and never mix with real data in a case file.") },
];

/** Preguntas frecuentes. */
export const FAQ: { q: string; a: string }[] = [
  { q: L("¿Cuánto cuesta?", "How much does it cost?"),
    a: L("Nada. SAT-GRD es de acceso público y gratuito, y su código es abierto con licencia AGPL 3.0.", "Nothing. SAT-GRD is public and free, and its code is open source under the AGPL 3.0 licence.") },
  { q: L("¿Funciona fuera de Colombia?", "Does it work outside Colombia?"),
    a: L("Sí. Las imágenes de satélite cubren todo el planeta, y el sistema funciona en cualquier país.", "Yes. Satellite images cover the whole planet, and the system works in any country.") },
  { q: L("¿Quién ve mis fotos?", "Who sees my photos?"),
    a: L("Las personas con cuenta en la organización, y quien reciba un expediente publicado. El aviso de tratamiento de datos explica qué se guarda y cómo pedir que se borre.", "People with an account in the organisation, and whoever receives a published case file. The data notice explains what is stored and how to ask for it to be deleted.") },
  { q: L("¿Por qué una zona no tiene imágenes en ciertos meses?", "Why does a place have no images in some months?"),
    a: L("Porque estaba nublada. El sistema descarta las imágenes con demasiadas nubes sobre el área. El radar ayuda a llenar esos huecos cuando se mide agua.", "Because it was cloudy. The system discards images with too many clouds over the area. Radar helps fill those gaps when measuring water.") },
];

/** Ayuda de cada pantalla: la abre el botón «Ayuda» que está siempre visible arriba.
 *  `path` se compara con el inicio de la dirección; gana la entrada más específica. */
export type PageHelp = { path: RegExp; title: string; what: string; steps?: string[]; terms: string[]; guide: string };

export const PAGE_HELP: PageHelp[] = [
  { path: /^\/$/, title: L("Resumen general", "Overview"), guide: "observar",
    what: L("Muestra de un vistazo cuántas áreas se siguen, cuántas alertas hay abiertas y de qué nivel, y qué fuentes de datos están conectadas.", "Shows at a glance how many areas are followed, how many alerts are open and at what level, and which data sources are connected."),
    steps: [L("Toque una tarjeta para ver las áreas o las alertas que la forman.", "Tap a card to see the areas or alerts behind it."), L("Las alertas nuevas también aparecen en la campana de arriba.", "New alerts also appear in the bell at the top.")],
    terms: ["area", "umbral"] },
  { path: /^\/mapa/, title: L("Mapa global", "Global map"), guide: "observar",
    what: L("Todas las áreas y alertas sobre un mismo mapa. Sirve para ver qué está pasando cerca de qué.", "All areas and alerts on one map. It shows what is happening near what."),
    steps: [L("Toque un área o una alerta para abrirla.", "Tap an area or an alert to open it."), L("Arriba a la izquierda del mapa elija «Mapa base» (calles y nombres) o «Mapa satélite» (mosaico Sentinel-2 sin nubes); con el satélite puede sumar «Etiquetas».", "At the top left of the map choose “Base map” (streets and names) or “Satellite map” (cloud-free Sentinel-2 mosaic); with the satellite you can add “Labels”."), L("Con el buscador de arriba puede ir a un lugar por su nombre o por coordenadas.", "With the search box at the top you can go to a place by name or coordinates.")],
    terms: ["area"] },
  { path: /^\/areas\/nueva/, title: L("Nueva área", "New area"), guide: "crear-area",
    what: L("Aquí se delimita un lugar nuevo para seguirlo en el tiempo.", "This is where a new place is outlined to follow it over time."),
    steps: [L("Busque el lugar o escriba sus coordenadas.", "Search the place or type its coordinates."), L("Dibuje un polígono, una línea o un punto.", "Draw a polygon, a line or a point."), L("Ponga el nombre y elija la categoría: los indicadores y las fuentes se marcan solos, cada uno con su explicación.", "Add the name and pick the category: indicators and sources are ticked automatically, each with its explanation."), L("Revise lo marcado, guarde y luego pida el análisis del pasado.", "Check what is ticked, save, and then request the analysis of the past.")],
    terms: ["area", "sentinel"] },
  { path: /^\/areas\/[^/]+/, title: L("Un área", "An area"), guide: "linea",
    what: L("Todo lo que se sabe de un lugar. La línea de tiempo pone lado a lado la imagen de satélite, la vista gráfica, las fotos de campo y las cifras de cada fecha.", "Everything known about a place. The timeline puts side by side the satellite image, the graphic view, the field photos and the figures for each date."),
    steps: [L("Mueva el cursor de la línea de tiempo para cambiar de fecha.", "Move the timeline cursor to change the date."), L("Si el área está vacía, pida el análisis del pasado en el recuadro «Analizar el pasado».", "If the area is empty, request the analysis of the past in the “Analyze the past” box."), L("La pestaña «Informe» cuenta en cinco partes qué pasa, qué puede pasar y qué se recomienda.", "The “Report” tab explains in five parts what is happening, what could happen and what is recommended."), L("Abajo están el expediente, el aviso mensual, el timelapse y los sellos.", "Further down are the case file, the monthly notice, the timelapse and the seals.")],
    terms: ["sentinel", "ndvi", "incertidumbre", "referencia", "inusual", "expediente", "firma", "sello"] },
  { path: /^\/areas/, title: L("Áreas monitoreadas", "Monitored areas"), guide: "crear-area",
    what: L("La lista de lugares que se siguen. Cada área tiene su línea de tiempo, sus alertas y su expediente.", "The list of places being followed. Each area has its own timeline, alerts and case file."),
    steps: [L("Abra un área por su nombre o su código.", "Open an area by its name or code."), L("Con «+ Nueva área» se agrega un lugar.", "“+ New area” adds a place.")],
    terms: ["area", "simulado"] },
  { path: /^\/sitios-nuevos/, title: L("Fotos de sitios nuevos", "New-site photos"), guide: "sitio-nuevo",
    what: L("Fotos tomadas con CAPTURAR en lugares que todavía no son un área. El sistema agrupa las que están cerca.", "Photos taken with CAPTURE at places that are not an area yet. The system groups the ones that are close together."),
    steps: [L("Cree un área a partir de un grupo de fotos, o súmelas a un área cercana.", "Create an area from a group of photos, or add them to a nearby area.")],
    terms: ["gps", "hash"] },
  { path: /^\/alertas\/[^/]+/, title: L("Una alerta", "An alert"), guide: "alertas",
    what: L("Una cifra del área pasó el umbral. Aquí se ve con qué evidencia, se puede pedir una foto de campo y se deja la decisión por escrito.", "A figure of the area crossed the threshold. Here you see the evidence, can ask for a field photo and write down the decision."),
    steps: [L("Si la confianza es baja, pida una inspección antes de decidir.", "If confidence is low, request an inspection before deciding."), L("Confirme o descarte con un comentario. Queda en el historial con su nombre.", "Confirm or dismiss with a comment. It stays in the history with your name.")],
    terms: ["umbral", "referencia", "confianza", "incertidumbre"] },
  { path: /^\/alertas/, title: L("Alertas", "Alerts"), guide: "alertas",
    what: L("Las alertas de todas las áreas, de la más urgente a la menos urgente.", "Alerts from every area, from the most to the least urgent."),
    steps: [L("Abra una alerta para revisarla y decidir.", "Open an alert to review it and decide.")],
    terms: ["umbral", "confianza"] },
  { path: /^\/fuentes/, title: L("Fuentes de datos", "Data sources"), guide: "pasado",
    what: L("De dónde salen los datos: satélites, clima, relieve y las fotos de campo. Cada fuente dice si está conectada y si se comprobó.", "Where the data come from: satellites, weather, terrain and field photos. Each source says whether it is connected and whether it was checked."),
    terms: ["sentinel"] },
  { path: /^\/indicadores/, title: L("Indicadores", "Indicators"), guide: "linea",
    what: L("Qué mide el sistema y cómo: cada indicador con su unidad, su método y la incertidumbre que trae.", "What the system measures and how: each indicator with its unit, its method and its uncertainty."),
    terms: ["ndvi", "incertidumbre", "umbral", "referencia"] },
  { path: /^\/personas/, title: L("Personas", "People"), guide: "cuenta",
    what: L("Quién tiene cuenta y con qué rol. La administración aprueba aquí los roles que la gente pidió al registrarse.", "Who has an account and with what role. The administration approves here the roles people asked for when signing up."),
    terms: [] },
  { path: /^\/cuenta/, title: L("Mi cuenta", "My account"), guide: "cuenta",
    what: L("Sus datos, sus roles y lo que está pendiente de aprobación. También puede pedir que se borren sus datos.", "Your details, your roles and what is pending approval. You can also ask for your data to be deleted."),
    terms: [] },
  { path: /^\/captura/, title: L("CAPTURAR", "CAPTURE"), guide: "capturar",
    what: L("Para tomar fotos en el sitio. Cada foto queda con su ubicación, su hora y su huella digital, y se guarda en el teléfono si no hay señal.", "To take photos on site. Each photo keeps its location, its time and its digital fingerprint, and is stored on the phone if there is no signal."),
    steps: [L("Elija el área y pulse «Tomar foto».", "Choose the area and press “Take photo”."), L("Espere a que aparezca la posición del GPS.", "Wait for the GPS position to appear."), L("Diga si es habitante o visitante, a qué distancia está y escriba una nota corta.", "Say whether you live there or are visiting, how far you are, and write a short note.")],
    terms: ["gps", "hash"] },
];

PAGE_HELP.push({ path: /^\/verificador/, title: L("VERIFICAR", "VERIFY"), guide: "verificar",
  what: L("Comprueba que un expediente es el mismo que registró el sistema. No necesita cuenta y nada sale de su navegador.", "Checks that a case file is the same one the system recorded. No account needed and nothing leaves your browser."),
  steps: [L("Busque el expediente en «Expedientes publicados», o elija «Cargar un archivo» y arrastre el ZIP completo.", "Find the case file under “Published case files”, or choose “Load a file” and drop the whole ZIP."), L("Pulse «Verificar» y lea el resultado de arriba hacia abajo.", "Press “Verify” and read the result from top to bottom."), L("Si tiene la huella de la clave publicada por la organización, escríbala para compararla.", "If you have the key fingerprint published by the organisation, type it to compare.")],
  terms: ["hash", "cadena", "firma", "sello"] });

export const pageHelp = (path: string) => PAGE_HELP.find((p) => p.path.test(path));
