import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Check, ChevronDown } from "lucide-react";
import { L } from "../i18n";

export interface IconOption { value: string; label: string; icon?: ReactNode; hint?: string }

type Props = {
  label: string; options: IconOption[]; placeholder?: string; disabled?: boolean;
} & ({ multiple?: false; value: string; onChange: (v: string) => void } | { multiple: true; value: string[]; onChange: (v: string[]) => void });

/** Menú desplegable con ícono y nombre en cada opción. Con «multiple», se marcan varias y el menú queda abierto. */
export default function IconSelect(p: Props) {
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  const sel = p.multiple ? p.value : p.value ? [p.value] : [];
  const chosen = p.options.filter((o) => sel.includes(o.value));

  useEffect(() => {
    if (!open) return;
    const out = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", out);
    return () => document.removeEventListener("mousedown", out);
  }, [open]);
  useEffect(() => { if (open) (box.current?.querySelector(`[data-i="${hi}"]`) as HTMLElement | null)?.scrollIntoView({ block: "nearest" }); }, [hi, open]);

  const pick = (v: string) => {
    if (p.multiple) p.onChange(p.value.includes(v) ? p.value.filter((x) => x !== v) : [...p.value, v]);
    else { p.onChange(v); setOpen(false); }
  };
  const key = (e: React.KeyboardEvent) => {
    if (p.disabled) return;
    if (e.key === "Escape") { setOpen(false); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) { setOpen(true); setHi(Math.max(0, p.options.findIndex((o) => sel.includes(o.value)))); return; }
      setHi((h) => (h + (e.key === "ArrowDown" ? 1 : -1) + p.options.length) % p.options.length);
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (!open) { setOpen(true); return; }
      const o = p.options[hi];
      if (o) pick(o.value);
    }
  };

  return <div className="isel field" ref={box}>
    <span id={`${id}-l`}>{p.label}</span>
    <button type="button" className={`isel-btn${open ? " open" : ""}`} disabled={p.disabled} aria-haspopup="listbox" aria-expanded={open}
      aria-labelledby={`${id}-l ${id}-v`} onClick={() => setOpen(!open)} onKeyDown={key}>
      <span id={`${id}-v`} className="isel-val">{chosen.length === 0 ? <span className="muted">{p.placeholder ?? L("Elegir…", "Choose…")}</span>
        : chosen.map((o) => <span key={o.value} className="isel-chip">{o.icon}{o.label}</span>)}</span>
      <ChevronDown size={16} aria-hidden />
    </button>
    {open && <ul className="isel-list" role="listbox" aria-multiselectable={p.multiple || undefined} aria-labelledby={`${id}-l`}>
      {p.options.map((o, i) => {
        const on = sel.includes(o.value);
        return <li key={o.value} data-i={i} role="option" aria-selected={on} className={`${on ? "on" : ""}${i === hi ? " hi" : ""}`}
          onMouseEnter={() => setHi(i)} onMouseDown={(e) => { e.preventDefault(); pick(o.value); }}>
          {p.multiple && <span className={`isel-box${on ? " on" : ""}`} aria-hidden>{on && <Check size={12} />}</span>}
          <span className="isel-ico">{o.icon}</span>
          <span className="isel-txt"><b>{o.label}</b>{o.hint && <small>{o.hint}</small>}</span>
          {!p.multiple && on && <Check size={16} aria-hidden />}
        </li>;
      })}
      {p.multiple && <li className="isel-done" role="presentation"><button type="button" className="btn sm" onMouseDown={(e) => { e.preventDefault(); setOpen(false); }}>{L("Listo", "Done")}</button></li>}
    </ul>}
  </div>;
}
