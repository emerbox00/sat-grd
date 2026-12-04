import { useEffect, useState } from "react";

export type Theme = "dark" | "light";
const KEY = "satgrd.theme";
const EVENT = "satgrd-theme";

export function storedTheme(): Theme {
  try {
    const t = localStorage.getItem(KEY);
    if (t === "dark" || t === "light") return t;
  } catch { /* sin almacenamiento */ }
  return "dark";
}

/** Aplica el tema antes de pintar para evitar el destello del tema equivocado. */
export function applyTheme(t: Theme) {
  document.documentElement.dataset.theme = t;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "dark" ? "#0b1117" : "#eef1f4");
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(storedTheme);
  useEffect(() => {
    const on = (e: Event) => setTheme((e as CustomEvent<Theme>).detail);
    window.addEventListener(EVENT, on);
    return () => window.removeEventListener(EVENT, on);
  }, []);
  const set = (t: Theme) => {
    try { localStorage.setItem(KEY, t); } catch { /* sin almacenamiento */ }
    applyTheme(t);
    window.dispatchEvent(new CustomEvent(EVENT, { detail: t }));
  };
  return [theme, set];
}
