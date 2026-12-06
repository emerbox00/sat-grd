import { Download } from "lucide-react";
import { useEffect, useState } from "react";
import { canPrompt, isInstalled, platform, promptInstall, subscribe } from "../capture/install";
import { L } from "../i18n";

/** Botón «Instalar»: abre el diálogo del navegador si existe; si no (iPhone, o un navegador sin la opción),
 *  muestra los pasos para agregar CAPTURAR a la pantalla de inicio. */
export default function InstallButton() {
  const [, force] = useState(0);
  const [help, setHelp] = useState(false);
  useEffect(() => subscribe(() => force((n) => n + 1)), []);
  if (isInstalled()) return null;
  const p = platform();
  const click = async () => { if (canPrompt()) await promptInstall(); else setHelp(true); };
  return <>
    <button type="button" className="btn sm install-btn" onClick={click}><Download size={15} aria-hidden /> {L("Instalar", "Install")}</button>
    {help && <div className="install-help" role="dialog" aria-modal="true" aria-label={L("Cómo instalar", "How to install")} onClick={() => setHelp(false)}>
      <div className="install-card" onClick={(e) => e.stopPropagation()}>
        <h2>{L("Instalar CAPTURAR en este teléfono", "Install CAPTURE on this phone")}</h2>
        {p === "ios" ? <ol>
          <li>{L("Abra esta página en Safari.", "Open this page in Safari.")}</li>
          <li>{L("Toque el botón Compartir (el cuadro con una flecha hacia arriba).", "Tap the Share button (the square with an arrow pointing up).")}</li>
          <li>{L("Elija «Agregar a pantalla de inicio» y luego «Agregar».", "Choose “Add to Home Screen” and then “Add”.")}</li>
        </ol> : p === "android" ? <ol>
          <li>{L("Abra esta página en Chrome.", "Open this page in Chrome.")}</li>
          <li>{L("Toque el menú ⋮ arriba a la derecha.", "Tap the ⋮ menu at the top right.")}</li>
          <li>{L("Elija «Instalar aplicación» o «Agregar a pantalla de inicio».", "Choose “Install app” or “Add to home screen”.")}</li>
        </ol> : <ol>
          <li>{L("En Chrome o Edge, busque el ícono de instalar en la barra de direcciones, o el menú ⋮ → «Instalar SAT-GRD».", "In Chrome or Edge, look for the install icon in the address bar, or the ⋮ menu → “Install SAT-GRD”.")}</li>
          <li>{L("En un celular, abra esta misma dirección y siga los pasos de su teléfono.", "On a phone, open this same address and follow your phone's steps.")}</li>
        </ol>}
        <p className="muted small">{L("Queda un ícono en el teléfono que abre directo la cámara de CAPTURAR, funciona sin señal y conserva las fotos pendientes.", "An icon stays on the phone that opens CAPTURE's camera directly, works offline and keeps pending photos.")}</p>
        <button type="button" className="btn primary" onClick={() => setHelp(false)}>{L("Entendido", "Got it")}</button>
      </div>
    </div>}
  </>;
}
