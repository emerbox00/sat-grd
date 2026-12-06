/** Instalación de CAPTURAR como aplicación (PWA). Chrome y Edge en Android y computador avisan con el evento
 *  beforeinstallprompt, que hay que guardar apenas llega; Safari en iPhone no lo tiene y se instala a mano. */
type BIPEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

let deferred: BIPEvent | null = null;
const subs = new Set<() => void>();
const notify = () => subs.forEach((f) => f());

if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e as BIPEvent; notify(); });
  window.addEventListener("appinstalled", () => { deferred = null; notify(); });
}

export const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const canPrompt = () => deferred !== null;
export async function promptInstall(): Promise<boolean> {
  if (!deferred) return false;
  const d = deferred;
  await d.prompt();
  const r = await d.userChoice.catch(() => ({ outcome: "dismissed" }));
  deferred = null; notify();
  return r.outcome === "accepted";
}
export function isInstalled() {
  return window.matchMedia?.("(display-mode: standalone)").matches || (navigator as Navigator & { standalone?: boolean }).standalone === true;
}
export function platform(): "ios" | "android" | "otro" {
  const ua = navigator.userAgent;
  if (/iPhone|iPad|iPod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  if (/Android/i.test(ua)) return "android";
  return "otro";
}
