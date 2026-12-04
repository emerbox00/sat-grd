/** Logo de SAT-GRD: tres capas (satélite, campo, registro) atravesadas por un eje que marca un lugar.
 *  Los colores vienen de variables CSS, así que se adapta al tema oscuro y al claro. */
export function LogoMark({ size = 26 }: { size?: number }) {
  const rombo = (y: number, v: string) =>
    <path d={`M32 ${y} L56 ${y + 11} L32 ${y + 22} L8 ${y + 11} Z`} fill={`var(${v})`} stroke="var(--logo-cut)" strokeWidth={1.6} strokeLinejoin="round" />;
  return <svg className="logo-mark" width={size} height={size} viewBox="0 2 64 60" aria-hidden focusable="false">
    {rombo(34, "--logo-l3")}{rombo(23, "--logo-l2")}{rombo(12, "--logo-l1")}
    <path d="M32 4 L32 56" stroke="var(--logo-axis)" strokeWidth={2.6} strokeLinecap="round" />
    <circle cx="32" cy="23" r="3.6" fill="var(--logo-cut)" stroke="var(--logo-axis)" strokeWidth={2.4} />
    <circle cx="32" cy="58" r="2.6" fill="var(--logo-axis)" />
  </svg>;
}

export default function Logo({ size = 26 }: { size?: number }) {
  return <span className="logo-full"><LogoMark size={size} /><span className="logo-word">SAT<i>·</i>GRD</span></span>;
}
