import { createContext, useContext, useEffect, useState } from "react";
import { evidenceUrl } from "../api";

/** Cómo obtiene la línea de tiempo cada imagen: en OBSERVAR, del servidor; en VERIFICAR, de los archivos cargados. */
export interface TimelineEnv { image: (evidenceId: string) => Promise<string | null>; standalone: boolean }
export const TimelineEnvCtx = createContext<TimelineEnv>({ image: (id) => evidenceUrl(id), standalone: false });

/** URL de una imagen: null mientras carga, "" si no está disponible. */
export function useImage(id: string | undefined) {
  const [src, setSrc] = useState<string | null>(null);
  const env = useContext(TimelineEnvCtx);
  useEffect(() => { let ok = true; setSrc(null); if (id) env.image(id).then((u) => ok && setSrc(u ?? "")).catch(() => ok && setSrc("")); return () => { ok = false; }; }, [id, env]);
  return src;
}
