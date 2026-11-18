import { AnimatePresence, motion } from "motion/react";
import {
  ArrowUpRight,
  Award,
  Briefcase,
  ChevronDown,
  ChevronRight,
  Compass,
  GitCompareArrows,
  Layers,
  Maximize2,
  Minimize2,
  Quote,
  Search,
  Share2,
  Sparkles,
  Tags,
  X,
  type LucideIcon,
} from "lucide-react";
import { useMemo, useState } from "react";
import { fold, InlineCorpus } from "../lib/text";
import { toneVars, type Tone } from "../lib/tones";
import type { ModuleResult, ResearchResult } from "../lib/types";
import { cx } from "./ui";
import type { Tab } from "./results/shared";

interface MapItem {
  id: string;
  title: string;
  body: string;
  badge?: string;
  sourceLabel?: string;
  researchable?: boolean;
}

interface MapAxis {
  id: string;
  title: string;
  subtitle: string;
  tone: Tone;
  icon: LucideIcon;
  tabTarget: Tab;
  tabLabel: string;
  items: MapItem[];
}

function cleanMd(s: string): string {
  return s.replace(/\*\*/g, "").replace(/\s+/g, " ").trim();
}

function parseDossie(text?: string) {
  if (!text?.trim()) return { nuclear: "", teatico: "", sections: new Map<string, string[]>() };
  const sections = new Map<string, string[]>();
  let curTitle = "";
  let curLines: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const h = line.match(/^#{1,6}\s+(.*)$/);
    if (h) {
      if (curTitle) sections.set(fold(curTitle), curLines);
      curTitle = h[1].replace(/\*+/g, "").trim();
      curLines = [];
    } else {
      curLines.push(line);
    }
  }
  if (curTitle) sections.set(fold(curTitle), curLines);

  let nuclear = "";
  let teatico = "";
  for (const [k, lines] of sections) {
    if (k.includes("definic")) {
      const main: string[] = [];
      const tea: string[] = [];
      for (const l of lines) {
        const m = l.match(/^\*{0,2}S[ií]ntese\s+te[aá]tica[.:]*\*{0,2}\s*(.*)$/i);
        if (m) tea.push(m[1]);
        else main.push(l.replace(/^\*{0,2}Defini[cç][aã]o[.:]*\*{0,2}\s*/i, ""));
      }
      nuclear = main.join(" ");
      teatico = tea.join(" ");
    }
  }
  return { nuclear, teatico, sections };
}

function parseBulletOrNumbered(content: string | undefined, defaultBadge: string, sourceLabel: string, prefix: string): MapItem[] {
  if (!content?.trim()) return [];
  const out: MapItem[] = [];
  let idx = 0;
  for (const raw of content.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    // Bullets: "- **Title** (Badge): body" or "- **Title:** body"
    const b = line.match(/^[-*•]\s+\*\*(.+?)\*\*\s*(?:\(([^)]+)\))?\s*[:—–-]?\s*(.*)$/);
    if (b) {
      const title = b[1].replace(/:$/, "").trim();
      let badge = b[2]?.trim() || defaultBadge;
      let body = b[3].trim();
      // Detecta "Predispõe: ..." / "Decorre: ..." / "Opõe: ..." / "Bloqueia: ..."
      const axis = body.match(/^(Predisp[õo]e|Decorre|Op[õo]e|Bloqueia):\s*(.*)$/i);
      if (axis) {
        badge = axis[1];
        body = axis[2];
      }
      if (title) {
        out.push({ id: `${prefix}-${idx++}`, title, body: body || title, badge, sourceLabel, researchable: title.split(/\s+/).length <= 4 });
      }
      continue;
    }
    // Numbered: "01. **Title** (neossinônimo) [T1]" or "**01.** **Title** — body"
    const n = line.match(/^\**\s*\d{1,2}[.)]\s*\**\s*\*\*(.+?)\*\*\s*(.*)$/);
    if (n) {
      const title = n[1].replace(/:$/, "").trim();
      let rest = n[2].trim();
      let badge = defaultBadge;
      if (/\(neossin[oô]nimo\)/i.test(rest)) {
        badge = "Neossinônimo";
        rest = rest.replace(/\(neossin[oô]nimo\)/gi, "").trim();
      }
      rest = rest.replace(/^[—–:-]\s*/, "").trim();
      if (title) {
        out.push({ id: `${prefix}-${idx++}`, title, body: rest, badge, sourceLabel, researchable: title.split(/\s+/).length <= 4 });
      }
    }
  }
  return out;
}

function parseDesambiguacao(content?: string): MapItem[] {
  if (!content?.trim()) return [];
  const out: MapItem[] = [];
  let curSense = "";
  let idx = 0;
  for (const raw of content.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const h = line.match(/^###\s*\d*\.\s*(.+)$/);
    if (h) {
      curSense = h[1].trim();
      continue;
    }
    const b = line.match(/^[-*•]\s+\*\*(.+?)\*\*\s*:?\s*(.+)$/);
    if (b) {
      const title = b[1].replace(/:$/, "").trim();
      const body = b[2].trim();
      out.push({
        id: `desamb-${idx++}`,
        title,
        body,
        badge: curSense ? curSense.slice(0, 26) + (curSense.length > 26 ? "…" : "") : "Distinção",
        sourceLabel: "Desambiguação",
        researchable: title.split(/\s+/).length <= 4,
      });
    }
  }
  return out;
}

function parseDossieList(lines: string[] | undefined, badge: string, sourceLabel: string, prefix: string): MapItem[] {
  if (!lines?.length) return [];
  return parseBulletOrNumbered(lines.join("\n"), badge, sourceLabel, prefix);
}

const NATUREZA_PT: Record<string, { label: string; tone: Tone }> = {
  ser: { label: "Ser / Veículo", tone: "indigo" },
  processo: { label: "Processo / Prática", tone: "teal" },
  qualidade: { label: "Qualidade / Traço", tone: "amber" },
  fenomeno: { label: "Fenômeno / Parafato", tone: "plum" },
};

const POLARIDADE_PT: Record<string, { label: string; tone: Tone }> = {
  homeostatico: { label: "Homeostático (Ortopensênico)", tone: "sage" },
  nosografico: { label: "Nosográfico (Patopensênico)", tone: "rose" },
  neutro: { label: "Neutro / Instrumental", tone: "sky" },
};

/** Calcula quantos eixos didáticos possuem conteúdo para o badge da aba Mapa. */
export function didacticMapCount(r?: ResearchResult): number | undefined {
  if (!r) return undefined;
  const mods = r.modules ?? {};
  const dossie = parseDossie(r.dossie);
  let count = 0;
  if (mods.sinonimologia?.content || mods.descritores?.content || r.neologia?.etymology?.content) count++;
  if ([...dossie.sections.keys()].some((k) => k.includes("caracter") || k.includes("contexto"))) count++;
  if (mods.analogias_atributos?.content || mods.analogias_antagonicos?.content) count++;
  if (mods.analogias_parafatos?.content || mods.casuistica?.content || mods.autopesquisa?.content) count++;
  if (mods.desambiguacao?.content) count++;
  if (
    [...dossie.sections.keys()].some((k) => k.includes("relac")) ||
    mods.analogias_campos?.content ||
    mods.especialidades?.content ||
    mods.termos_associados?.content
  ) count++;
  return count || undefined;
}

export function DidacticMapView({
  term,
  result,
  running,
  onOpenTab,
  onResearch,
}: {
  term: string;
  result: ResearchResult;
  running: boolean;
  onOpenTab: (t: Tab) => void;
  onResearch?: (term: string) => void;
}) {
  const mods = useMemo<Record<string, ModuleResult | undefined>>(() => result.modules ?? {}, [result.modules]);
  const dossie = useMemo(() => parseDossie(result.dossie), [result.dossie]);

  const axes = useMemo<MapAxis[]>(() => {
    const findSec = (needle: string) => {
      for (const [k, v] of dossie.sections) if (k.includes(needle)) return v;
      return undefined;
    };

    const e1: MapItem[] = [
      ...parseBulletOrNumbered(mods.sinonimologia?.content, "Sinônimo", "Sinonimologia", "sin"),
      ...parseBulletOrNumbered(mods.descritores?.content, "Descritor", "Descritores", "desc"),
    ];
    const e2: MapItem[] = [
      ...parseDossieList(findSec("caracter"), "Característica", "Dossiê", "carac"),
      ...parseDossieList(findSec("contexto"), "Contexto de uso", "Dossiê", "ctx"),
    ];
    const e3: MapItem[] = [
      ...parseBulletOrNumbered(mods.analogias_atributos?.content, "Atributo", "Atributos", "atr"),
      ...parseBulletOrNumbered(mods.analogias_antagonicos?.content, "Antagônico", "Antonimologia", "ant"),
    ];
    const e4: MapItem[] = [
      ...parseBulletOrNumbered(mods.analogias_parafatos?.content, "Parafato", "Parafatos", "para"),
      ...parseBulletOrNumbered(mods.casuistica?.content, "Casuística", "Casuística e Exemplos", "cas"),
      ...parseBulletOrNumbered(mods.autopesquisa?.content, "Autopesquisa", "Autopesquisa", "auto"),
    ];
    const e5: MapItem[] = parseDesambiguacao(mods.desambiguacao?.content);
    const e6: MapItem[] = [
      ...parseDossieList(findSec("relac"), "Relação", "Dossiê", "rel"),
      ...parseBulletOrNumbered(mods.analogias_campos?.content, "Especialidade", "Campos", "camp"),
      ...parseBulletOrNumbered(mods.especialidades?.content, "Área externa", "Interdisciplinar", "esp"),
      ...parseBulletOrNumbered(mods.termos_associados?.content, "Associado", "Termos Associados", "assoc").slice(0, 8),
    ];

    const list: MapAxis[] = [
      {
        id: "identidade",
        title: "Identidade & Qualificadores",
        subtitle: "Como o termo é nomeado e qualificado no corpus",
        tone: "olive",
        icon: Tags,
        tabTarget: "neo",
        tabLabel: "Ver na Neologia",
        items: e1,
      },
      {
        id: "estrutura",
        title: "Características & Contextos",
        subtitle: "Propriedades nucleares e âmbitos de aplicação",
        tone: "sky",
        icon: Layers,
        tabTarget: "compreensao",
        tabLabel: "Ver na Compreensão",
        items: e2,
      },
      {
        id: "dinamica",
        title: "Dinâmica Evolutiva",
        subtitle: "O que predispõe, o que decorre e o que bloqueia",
        tone: "indigo",
        icon: Award,
        tabTarget: "compreensao",
        tabLabel: "Ver na Compreensão",
        items: e3,
      },
      {
        id: "vivencia",
        title: "Vivência, Casos & Autopesquisa",
        subtitle: "Parafatos, exemplos práticos e perguntas diagnósticas",
        tone: "teal",
        icon: Briefcase,
        tabTarget: "compreensao",
        tabLabel: "Ver na Compreensão",
        items: e4,
      },
      {
        id: "fronteiras",
        title: "Fronteiras & Desambiguação",
        subtitle: "O que não é, nuances e vieses com termos vizinhos",
        tone: "rose",
        icon: GitCompareArrows,
        tabTarget: "compreensao",
        tabLabel: "Ver na Compreensão",
        items: e5,
      },
      {
        id: "rede",
        title: "Rede Conceitual & Ciências",
        subtitle: "Relações estruturais, especialidades e áreas afins",
        tone: "amber",
        icon: Share2,
        tabTarget: "interrelacoes",
        tabLabel: "Ver nas Interrelações",
        items: e6,
      },
    ];
    return list;
  }, [dossie, mods]);

  const [query, setQuery] = useState("");
  const [openAxes, setOpenAxes] = useState<Record<string, boolean>>(() => ({
    identidade: true,
    estrutura: true,
    dinamica: true,
    vivencia: true,
    fronteiras: false,
    rede: false,
  }));
  const [openItems, setOpenItems] = useState<Record<string, boolean>>({});
  const [focusedAxis, setFocusedAxis] = useState<string | null>(null);

  const qFold = fold(query.trim());
  const filteredAxes = useMemo(() => {
    return axes
      .filter((ax) => !focusedAxis || ax.id === focusedAxis)
      .map((ax) => ({
        ...ax,
        items: qFold
          ? ax.items.filter((it) => fold(it.title).includes(qFold) || fold(it.body).includes(qFold) || fold(it.badge ?? "").includes(qFold))
          : ax.items,
      }))
      .filter((ax) => ax.items.length > 0);
  }, [axes, focusedAxis, qFold]);

  const allExpanded = filteredAxes.length > 0 && filteredAxes.every((ax) => openAxes[ax.id] ?? true);
  const toggleAll = () => {
    const next = !allExpanded;
    setOpenAxes(Object.fromEntries(axes.map((a) => [a.id, next])));
    if (!next) setOpenItems({});
  };

  const nat = result.sense?.natureza ? NATUREZA_PT[result.sense.natureza] : undefined;
  const pol = result.sense?.polaridade ? POLARIDADE_PT[result.sense.polaridade] : undefined;
  const coreDef = dossie.nuclear || cleanMd(result.definologia?.text || result.sense?.base || "");
  const totalItems = axes.reduce((s, a) => s + a.items.length, 0);
  const activeAxes = axes.filter((a) => a.items.length > 0);

  // Coordenadas do diagrama radial SVG (centro em 320, 150)
  const cxSvg = 320;
  const cySvg = 150;
  const nodeCoords = useMemo(() => {
    const n = Math.max(1, axes.length);
    return axes.map((ax, i) => {
      const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / n;
      const rx = 210;
      const ry = 104;
      return {
        ax,
        x: cxSvg + rx * Math.cos(angle),
        y: cySvg + ry * Math.sin(angle),
      };
    });
  }, [axes]);

  const handleDiagramClick = (axId: string) => {
    setFocusedAxis((cur) => (cur === axId ? null : axId));
    setOpenAxes((o) => ({ ...o, [axId]: true }));
    setTimeout(() => document.getElementById(`map-axis-${axId}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 80);
  };

  if (!totalItems && !coreDef && running) {
    return (
      <div className="rounded-2xl border border-dashed border-[var(--line)] bg-surface/60 p-8 text-center">
        <Sparkles className="mx-auto mb-2 animate-pulse text-[var(--tone-indigo-fg)]" size={24} />
        <p className="font-serif text-lg text-ink">Construindo o mapa didático de «{term}»…</p>
        <p className="mt-1 text-sm text-muted">Os eixos conceituais vão sendo preenchidos conforme os cards terminam.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* 1. Cartão Hero do Núcleo Conceitual + Diagrama Radial Interativo */}
      <motion.section
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="relative overflow-hidden rounded-3xl border border-[var(--tone-indigo-bd)] bg-gradient-to-br from-[var(--tone-indigo-bg)] via-surface to-[var(--tone-lav-bg)] p-5 shadow-sm sm:p-6"
      >
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center">
          {/* Coluna esquerda: Identidade e Definição Nuclear */}
          <div className="space-y-3.5">
            <div className="flex flex-wrap items-center gap-2">
              <span style={toneVars("indigo")} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-surface/90 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">
                <Sparkles size={11} /> Núcleo do Conceito
              </span>
              {nat && (
                <span style={toneVars(nat.tone)} className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--tone)]">
                  {nat.label}
                </span>
              )}
              {pol && (
                <span style={toneVars(pol.tone)} className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--tone)]">
                  {pol.label}
                </span>
              )}
              {result.canon?.items.length ? (
                <span className="rounded-full border border-line bg-surface/80 px-2.5 py-0.5 text-[11px] text-muted tabular-nums">
                  {result.canon.items.length} trechos na base · {totalItems} nós mapeados
                </span>
              ) : null}
            </div>

            <h3 className="font-serif text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
              {term.charAt(0).toUpperCase() + term.slice(1)}
            </h3>

            {coreDef ? (
              <div className="rounded-2xl border border-line/80 bg-surface/85 p-4 backdrop-blur-sm">
                <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone-indigo-fg)] uppercase">
                  <Quote size={12} /> Definição Nuclear
                </div>
                <p className="font-serif text-[1.02rem] leading-relaxed text-ink">
                  <InlineCorpus text={coreDef} onResearch={onResearch} />
                </p>
                {dossie.teatico && (
                  <div className="mt-3 border-t border-line/70 pt-2.5">
                    <div className="mb-0.5 flex items-center gap-1.5 text-[10.5px] font-semibold tracking-wide text-[var(--tone-teal-fg)] uppercase">
                      <Compass size={11} /> Síntese Teática
                    </div>
                    <p className="font-serif text-[0.95rem] leading-relaxed text-ink-soft">
                      <InlineCorpus text={dossie.teatico} onResearch={onResearch} />
                    </p>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-sm text-muted">Gere o Dossiê ou a Definologia para exibir a síntese nuclear no centro do mapa.</p>
            )}

            {result.focus?.content && (
              <div style={toneVars("clay")} className="rounded-2xl border border-[var(--tone-bd)] bg-[var(--tone-bg)]/80 px-4 py-3 text-[13px] text-ink">
                <span className="mr-1.5 font-semibold text-[var(--tone)] uppercase text-[11px] tracking-wide">Foco da consulta:</span>
                <InlineCorpus text={result.focus.content.split("\n")[0]} onResearch={onResearch} />
              </div>
            )}
          </div>

          {/* Coluna direita: Diagrama Radial Interativo */}
          <div className="rounded-2xl border border-line/70 bg-surface/80 p-3 backdrop-blur-sm">
            <div className="mb-1 flex items-center justify-between px-1 text-[11px] text-muted">
              <span>Mapa radial de eixos · clique para focar</span>
              {focusedAxis && (
                <button type="button" onClick={() => setFocusedAxis(null)}
                  className="inline-flex items-center gap-1 rounded-full bg-line/60 px-2 py-0.5 text-[11px] font-medium text-ink hover:bg-line">
                  <X size={11} /> Mostrar todos
                </button>
              )}
            </div>
            <svg viewBox="0 0 640 300" className="h-auto w-full select-none" role="img" aria-label={`Diagrama didático de ${term}`}>
              <defs>
                <radialGradient id="hubGlow" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor="var(--tone-indigo-bd)" stopOpacity="0.35" />
                  <stop offset="100%" stopColor="var(--tone-indigo-bg)" stopOpacity="0" />
                </radialGradient>
              </defs>
              <circle cx={cxSvg} cy={cySvg} r={76} fill="url(#hubGlow)" />
              {nodeCoords.map(({ ax, x, y }, idx) => {
                const active = ax.items.length > 0;
                const isFocus = focusedAxis === ax.id;
                const mx = (cxSvg + x) / 2;
                const my = (cySvg + y) / 2 + (y < cySvg ? -14 : 14);
                return (
                  <g key={ax.id} style={{ cursor: active ? "pointer" : "default", opacity: focusedAxis && !isFocus ? 0.35 : active ? 1 : 0.4 }}
                    onClick={() => active && handleDiagramClick(ax.id)}>
                    <motion.path
                      d={`M ${cxSvg} ${cySvg} Q ${mx} ${my} ${x} ${y}`}
                      fill="none"
                      stroke={`var(--tone-${ax.tone}-bd)`}
                      strokeWidth={isFocus ? 3 : 2}
                      strokeDasharray={active ? undefined : "4 4"}
                      initial={{ pathLength: 0, opacity: 0 }}
                      animate={{ pathLength: 1, opacity: 1 }}
                      transition={{ duration: 0.55, delay: idx * 0.06 }}
                    />
                    <motion.g
                      initial={{ scale: 0.8, opacity: 0 }}
                      animate={{ scale: isFocus ? 1.06 : 1, opacity: 1 }}
                      transition={{ duration: 0.3, delay: 0.1 + idx * 0.05 }}
                    >
                      <rect
                        x={x - 76}
                        y={y - 22}
                        width={152}
                        height={44}
                        rx={14}
                        fill={`var(--tone-${ax.tone}-bg)`}
                        stroke={`var(--tone-${ax.tone}-fg)`}
                        strokeWidth={isFocus ? 2.2 : 1.2}
                      />
                      <text x={x} y={y - 3} textAnchor="middle" fontSize="11.5" fontWeight="700" fill={`var(--tone-${ax.tone}-fg)`}>
                        {ax.title.split("&")[0].trim()}
                      </text>
                      <text x={x} y={y + 12} textAnchor="middle" fontSize="10" fill="var(--muted)">
                        {ax.items.length} {ax.items.length === 1 ? "item" : "itens"}
                      </text>
                    </motion.g>
                  </g>
                );
              })}
              {/* Nó central */}
              <g onClick={() => setFocusedAxis(null)} style={{ cursor: "pointer" }}>
                <rect x={cxSvg - 68} y={cySvg - 26} width={136} height={52} rx={26}
                  fill="var(--surface)" stroke="var(--tone-indigo-fg)" strokeWidth="2.2" />
                <text x={cxSvg} y={cySvg - 2} textAnchor="middle" fontSize="13.5" fontWeight="700" className="font-serif" fill="var(--ink)">
                  {term.length > 16 ? term.slice(0, 15) + "…" : term}
                </text>
                <text x={cxSvg} y={cySvg + 14} textAnchor="middle" fontSize="10" fill="var(--tone-indigo-fg)">
                  {activeAxes.length}/6 eixos ativos
                </text>
              </g>
            </svg>
          </div>
        </div>
      </motion.section>

      {/* 2. Barra de Controles: Filtro + Chips de Eixos + Expandir/Recolher */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-surface px-3 py-2.5">
        <label className="flex min-w-[12rem] flex-1 items-center gap-2 rounded-xl border border-line bg-paper/60 px-3 py-1.5 text-[13px] focus-within:border-[var(--tone-indigo-fg)]">
          <Search size={14} className="text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filtrar conceitos, qualificadores ou citações no mapa…"
            className="w-full bg-transparent outline-none"
          />
          {query && (
            <button type="button" onClick={() => setQuery("")} className="text-muted hover:text-ink" aria-label="Limpar filtro">
              <X size={13} />
            </button>
          )}
        </label>
        <div className="flex flex-wrap items-center gap-1.5">
          {activeAxes.map((ax) => {
            const active = focusedAxis === ax.id;
            return (
              <button
                key={ax.id}
                type="button"
                onClick={() => setFocusedAxis((cur) => (cur === ax.id ? null : ax.id))}
                style={toneVars(ax.tone)}
                className={cx(
                  "inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11.5px] font-medium transition-all",
                  active
                    ? "border-[var(--tone)] bg-[var(--tone)] text-white shadow-sm"
                    : "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)] hover:brightness-95",
                )}
              >
                <ax.icon size={11} />
                <span>{ax.title.split("&")[0].trim()}</span>
                <span className="opacity-75 tabular-nums">({ax.items.length})</span>
              </button>
            );
          })}
          <button
            type="button"
            onClick={toggleAll}
            className="inline-flex items-center gap-1 rounded-full border border-line bg-paper px-2.5 py-1 text-[11.5px] font-medium text-muted hover:text-ink"
          >
            {allExpanded ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
            {allExpanded ? "Recolher tudo" : "Expandir tudo"}
          </button>
        </div>
      </div>

      {/* 3. Grade dos 6 Eixos Didáticos Coloridos e Expansíveis */}
      {!filteredAxes.length ? (
        <p className="rounded-2xl border border-dashed border-line p-6 text-center text-sm text-muted">
          Nenhum item do mapa corresponde a «{query}».
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {filteredAxes.map((ax, axIdx) => {
            const isOpen = openAxes[ax.id] ?? true;
            const Icon = ax.icon;
            return (
              <motion.div
                key={ax.id}
                id={`map-axis-${ax.id}`}
                layout
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.28, delay: axIdx * 0.04 }}
                style={toneVars(ax.tone)}
                className={cx(
                  "flex flex-col overflow-hidden rounded-2xl border border-[var(--tone-bd)] bg-surface shadow-sm transition-shadow hover:shadow-md",
                  focusedAxis === ax.id && "md:col-span-2 ring-2 ring-[var(--tone-bd)]",
                )}
              >
                {/* Cabeçalho do Eixo */}
                <div className="flex items-start justify-between gap-3 border-b border-[var(--tone-bd)]/50 bg-[var(--tone-bg)]/70 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => setOpenAxes((o) => ({ ...o, [ax.id]: !isOpen }))}
                    className="flex min-w-0 flex-1 items-start gap-2.5 text-left"
                  >
                    <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-xl border border-[var(--tone-bd)] bg-surface text-[var(--tone)]">
                      <Icon size={14} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-serif text-[1.05rem] font-semibold text-ink">{ax.title}</h3>
                        <span className="rounded-full bg-surface/90 px-2 py-0.5 text-[11px] font-medium text-[var(--tone)] tabular-nums">
                          {ax.items.length}
                        </span>
                      </div>
                      <p className="text-[12px] text-muted">{ax.subtitle}</p>
                    </div>
                  </button>
                  <div className="flex shrink-0 items-center gap-1.5 pt-0.5">
                    <button
                      type="button"
                      onClick={() => onOpenTab(ax.tabTarget)}
                      className="hidden items-center gap-1 rounded-lg border border-[var(--tone-bd)] bg-surface px-2 py-1 text-[11px] font-medium text-[var(--tone)] hover:brightness-95 sm:inline-flex"
                      title={ax.tabLabel}
                    >
                      {ax.tabLabel}
                      <ArrowUpRight size={11} />
                    </button>
                    <button
                      type="button"
                      onClick={() => setOpenAxes((o) => ({ ...o, [ax.id]: !isOpen }))}
                      className="grid size-7 place-items-center rounded-lg text-[var(--tone)] hover:bg-surface/80"
                      aria-label={isOpen ? "Recolher eixo" : "Expandir eixo"}
                    >
                      {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                    </button>
                  </div>
                </div>

                {/* Lista de Nós Expansíveis do Eixo */}
                <AnimatePresence initial={false}>
                  {isOpen && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.22 }}
                      className="divide-y divide-line/60 px-4 py-2"
                    >
                      {ax.items.map((it) => {
                        const itemOpen = openItems[it.id] ?? !!qFold;
                        return (
                          <div key={it.id} className="py-2">
                            <div className="flex items-start justify-between gap-2">
                              <button
                                type="button"
                                onClick={() => setOpenItems((o) => ({ ...o, [it.id]: !itemOpen }))}
                                className="group flex min-w-0 flex-1 items-start gap-2 text-left"
                              >
                                <span className="mt-1 shrink-0 text-[var(--tone)] transition-transform group-hover:translate-x-0.5">
                                  {itemOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                                </span>
                                <span className="min-w-0 flex-1">
                                  <span className="font-serif text-[14.5px] font-semibold text-ink group-hover:text-[var(--tone)]">
                                    {it.title}
                                  </span>
                                  {it.badge && (
                                    <span className="ml-2 inline-block rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-1.5 py-px align-middle text-[10px] font-medium text-[var(--tone)]">
                                      {it.badge}
                                    </span>
                                  )}
                                </span>
                              </button>
                              {onResearch && it.researchable && (
                                <button
                                  type="button"
                                  onClick={() => onResearch(it.title)}
                                  className="shrink-0 rounded-md px-1.5 py-0.5 text-[11px] text-muted hover:bg-[var(--tone-bg)] hover:text-[var(--tone)]"
                                  title={`Pesquisar «${it.title}»`}
                                >
                                  <Search size={11} />
                                </button>
                              )}
                            </div>
                            <AnimatePresence initial={false}>
                              {itemOpen && (
                                <motion.div
                                  initial={{ height: 0, opacity: 0 }}
                                  animate={{ height: "auto", opacity: 1 }}
                                  exit={{ height: 0, opacity: 0 }}
                                  transition={{ duration: 0.18 }}
                                  className="overflow-hidden pl-5 pt-1.5"
                                >
                                  {it.body ? (
                                    <p className="font-serif text-[13.5px] leading-relaxed text-ink-soft">
                                      <InlineCorpus text={it.body} onResearch={onResearch} />
                                    </p>
                                  ) : (
                                    <p className="text-[12px] italic text-muted">Item registrado sem descrição complementar.</p>
                                  )}
                                  {it.sourceLabel && (
                                    <div className="mt-1 text-[10.5px] text-muted">Fonte no estudo: {it.sourceLabel}</div>
                                  )}
                                </motion.div>
                              )}
                            </AnimatePresence>
                          </div>
                        );
                      })}
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            );
          })}
        </div>
      )}
    </div>
  );
}
