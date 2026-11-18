import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

/** Um nó do funil: rótulo, quantidade e o recorte que ele abre no painel lateral (sem `pick`, não abre). */
export interface FlowNode {
  key: string;
  label: string;
  n: number;
  tone: Tone;
  hint?: string;
  pick?: () => void;
  active?: boolean;
}

/** Ligação entre dois nós (pelas chaves), com quantos trechos passam por ela. */
export interface FlowLink {
  from: string;
  to: string;
  n: number;
}

const W = 960;
const COL_X = [0, 250, 500, 760];
const COL_W = [190, 170, 190, 200];
const NODE_H = 30;
const GAP = 6;
const PAD = 4;

/** Funil da base canônica, em colunas (encontrados → avaliados → destino → leitores). Cada nó abre os seus trechos
 *  no painel lateral; a espessura das ligações acompanha a quantidade de trechos. */
export function FlowDiagram({ columns, links, titles }: { columns: FlowNode[][]; links: FlowLink[]; titles: string[] }) {
  const tall = Math.max(...columns.map((c) => c.length));
  const height = PAD * 2 + 18 + tall * NODE_H + (tall - 1) * GAP;
  const pos = new Map<string, { x: number; y: number; w: number }>();
  columns.forEach((col, ci) => {
    const span = col.length * NODE_H + (col.length - 1) * GAP;
    const top = PAD + 18 + (tall * NODE_H + (tall - 1) * GAP - span) / 2;
    col.forEach((nd, i) => pos.set(nd.key, { x: COL_X[ci], y: top + i * (NODE_H + GAP), w: COL_W[ci] }));
  });
  const max = Math.max(1, ...links.map((l) => l.n));
  const nodeOf = new Map(columns.flat().map((nd) => [nd.key, nd]));
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="mx-auto block h-auto w-full max-w-[900px]" role="img"
      aria-label="Funil da base canônica: dos parágrafos encontrados aos trechos que cada card leu">
      {titles.map((t, ci) => (
        <text key={t} x={COL_X[ci]} y={PAD + 10} className="fill-[var(--color-muted)]" fontSize={13} letterSpacing={0.6}>
          {t.toUpperCase()}
        </text>
      ))}
      {links.filter((l) => l.n > 0 && pos.has(l.from) && pos.has(l.to)).map((l) => {
        const a = pos.get(l.from)!, b = pos.get(l.to)!;
        const x1 = a.x + a.w, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2;
        const mid = (x1 + x2) / 2;
        const tone = nodeOf.get(l.to)?.tone ?? "olive";
        return (
          <path key={`${l.from}-${l.to}`} d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`} fill="none"
            style={toneVars(tone)} stroke="var(--tone)" strokeOpacity={0.22} strokeLinecap="round"
            strokeWidth={2 + 11 * Math.sqrt(l.n / max)}>
            <title>{`${nodeOf.get(l.from)?.label} → ${nodeOf.get(l.to)?.label}: ${l.n}`}</title>
          </path>
        );
      })}
      {columns.flat().map((nd) => {
        const p = pos.get(nd.key)!;
        return (
          <g key={nd.key} style={toneVars(nd.tone)} onClick={nd.pick}
            role={nd.pick ? "button" : undefined} tabIndex={nd.pick ? 0 : undefined} aria-pressed={nd.pick ? !!nd.active : undefined}
            onKeyDown={nd.pick ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); nd.pick!(); } } : undefined}
            className={cx(nd.pick && "cursor-pointer [&:hover>rect]:stroke-[var(--tone)] focus:outline-none [&:focus-visible>rect]:stroke-[var(--tone)]")}>
            <title>{[`${nd.label}: ${nd.n}`, nd.hint, nd.pick && "clique para ler os trechos"].filter(Boolean).join(" — ")}</title>
            <rect x={p.x} y={p.y} width={p.w} height={NODE_H} rx={8} fill="var(--tone-bg)"
              stroke={nd.active ? "var(--tone)" : "var(--tone-bd)"} strokeWidth={nd.active ? 2 : 1} />
            <text x={p.x + 10} y={p.y + NODE_H / 2} dominantBaseline="central" fontSize={13} fill="var(--tone)">
              {nd.label}
            </text>
            <text x={p.x + p.w - 10} y={p.y + NODE_H / 2} dominantBaseline="central" textAnchor="end" fontSize={13}
              fontWeight={600} fill="var(--tone)" className="tabular-nums">
              {nd.n}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** Pílula clicável com rótulo e quantidade (composição da base, trechos sem base temática…). */
export function Chip({ label, n, onClick, active, title }: {
  label: string; n: number; onClick?: () => void; active?: boolean; title?: string;
}) {
  return (
    <button type="button" onClick={onClick} disabled={!onClick || !n} aria-pressed={active} title={title}
      className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[12px] transition-colors",
        "disabled:cursor-default disabled:opacity-50",
        active ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)] ring-1 ring-[var(--tone-bd)]"
          : "border-line text-ink enabled:hover:border-[var(--tone-bd)] enabled:hover:bg-[var(--tone-bg)]")}>
      {label}<span className="font-semibold tabular-nums text-[var(--tone)]">{n}</span>
    </button>
  );
}

/** Sobreposição entre as bases temáticas: na diagonal, o tamanho de cada uma; fora dela, os trechos em comum.
 *  Cada célula abre os seus trechos no painel lateral. */
export function OverlapMatrix({ keys, names, short, count, active, onPick }: {
  keys: string[]; names: Record<string, string>; short: Record<string, string>;
  count: (a: string, b: string) => number; active?: string; onPick: (a: string, b: string) => void;
}) {
  const max = Math.max(1, ...keys.map((k) => count(k, k)));
  return (
    <div className="overflow-x-auto">
      <table className="text-[12px]">
        <thead>
          <tr>
            <th />
            {keys.map((k) => (
              <th key={k} className="px-1 pb-1 text-center font-medium text-muted" title={names[k]}>{short[k] ?? names[k]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {keys.map((a) => (
            <tr key={a}>
              <th className="pr-2 text-left font-normal whitespace-nowrap text-ink">{names[a]}</th>
              {keys.map((b) => {
                const n = count(a, b);
                const on = active === `${a}|${b}` || active === `${b}|${a}`;
                return (
                  <td key={b} className="p-0.5">
                    <button type="button" onClick={() => onPick(a, b)} disabled={!n} aria-pressed={on}
                      title={a === b ? `${names[a]}: ${n} trechos na base temática` : `${names[a]} e ${names[b]}: ${n} trechos em comum`}
                      style={{ backgroundColor: n ? `color-mix(in srgb, var(--tone) ${Math.round(8 + 52 * (n / max))}%, transparent)` : undefined }}
                      className={cx("h-8 w-12 rounded-md text-center tabular-nums transition-shadow disabled:cursor-default",
                        a === b ? "font-semibold text-ink" : "text-ink", !n && "text-muted/50",
                        on ? "ring-2 ring-[var(--tone)]" : "enabled:hover:ring-1 enabled:hover:ring-[var(--tone-bd)]")}>
                      {n || "·"}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
