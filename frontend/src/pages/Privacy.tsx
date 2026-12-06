import ModuleEntry from "../components/ModuleEntry";
import { L } from "../i18n";
import { PrivacyText } from "./Register";

export default function Privacy() {
  return <ModuleEntry id="observar">
    <div className="me-card reg-card"><PrivacyText /><a className="small" href="/">{L("Volver", "Back")}</a></div>
  </ModuleEntry>;
}
