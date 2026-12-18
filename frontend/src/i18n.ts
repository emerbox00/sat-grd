/** Idioma de la interfaz (español o inglés). Se guarda en el navegador y se comparte entre los tres módulos.
 *  Uso: L("Entrar", "Sign in"). Cambiar de idioma recarga la página para que todo quede en el mismo idioma. */
export type Lang = "es" | "en";
const KEY = "satgrd.lang";

function initial(): Lang {
  // Las pruebas automáticas corren siempre en español.
  if (import.meta.env?.MODE === "test") return "es";
  // Un enlace puede fijar el idioma: /revisar?lang=en, /verificador.html?lang=en
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search).get("lang") : null;
  if (q === "es" || q === "en") {
    try { localStorage.setItem(KEY, q); } catch { /* almacenamiento no disponible */ }
    return q;
  }
  try {
    const v = localStorage.getItem(KEY);
    if (v === "es" || v === "en") return v;
  } catch { /* almacenamiento no disponible */ }
  const nav = typeof navigator !== "undefined" ? navigator.language || "" : "";
  // Quien no usa el navegador en español (un jurado en Alemania, por ejemplo) ve la versión en inglés.
  return !nav || nav.toLowerCase().startsWith("es") ? "es" : "en";
}

export const lang: Lang = initial();
if (typeof document !== "undefined") document.documentElement.lang = lang;

export const L = (es: string, en: string) => (lang === "en" ? en : es);
/** Configuración regional para fechas y números. */
export const LOC = lang === "en" ? "en-US" : "es-CO";

export function setLang(v: Lang) {
  try { localStorage.setItem(KEY, v); } catch { /* sin almacenamiento */ }
  const u = new URL(location.href);
  if (u.searchParams.has("lang")) { u.searchParams.delete("lang"); history.replaceState(null, "", u); }
  location.reload();
}
