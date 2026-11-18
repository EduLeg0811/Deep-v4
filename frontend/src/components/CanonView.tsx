import { BarChart3, BookMarked, BookOpenText, LayoutGrid, ListChecks, Shapes, Workflow, X } from "lucide-react";
import { useMemo, useState } from "react";
import { CITE_RE, citeIds, citeNum, useCitationsMap } from "../lib/citations";
import { fold, InlineCorpus } from "../lib/text";
import { Fragment, type ReactNode } from "react";
import type { CanonBase, CanonItem, ModuleResult, RatedItem, ResearchResult, SenseInfo } from "../lib/types";
import { MODULE_TONES, type Tone } from "../lib/tones";
import { Chip, FlowDiagram, OverlapMatrix, type FlowLink, type FlowNode } from "./CanonXray";
import { MODULE_LABELS, moduleTitle } from "./results/modules";
import { SenseCard } from "./SenseCard";
import { SidePanelLayout } from "./SidePanel";
import { cx, InfoTip, MetaLine, Pill, ToneCard } from "./ui";
import { WORD_CARDS } from "./results/audits";

const ASPECTS: Record<string, string> = {
  definicao: "definição", caracteristicas: "características", contextos: "contextos", relacoes: "relações",
  contrapontos: "contrapontos", fenomenos: "fenômenos", atributos: "atributos",
};
const VIA: Record<string, string> = {
  verbete: "verbete", glossary: "glossário literal", thesaurus: "forma do Thesaurus", semantic: "busca semântica",
  sinonimo: "sinônimo do corpus",
};
// cards que leem a base (o dossiê lê a base inteira) e os da Terminologia (análise linguística: leem só o termo)
const CONCEPT_CARDS = ["sinonimologia", "descritores", "casuistica", "autopesquisa", "desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos",
  "analogias_atributos", "analogias_antagonicos"];

/** Pesquisas anteriores à 1.4.56: a base temática «sinonimia» da triagem é o da atual Sinonimologia. */
function legacyCanon(canon?: CanonBase): CanonBase | undefined {
  const ren = (k: string) => (k === "sinonimia" ? "sinonimologia" : k);
  if (!canon || !(canon.blocks?.sinonimia || canon.items.some((x) => x.blocks?.includes("sinonimia")))) return canon;
  return {
    ...canon,
    blocks: canon.blocks && Object.fromEntries(Object.entries(canon.blocks).map(([k, v]) => [ren(k), v])),
    items: canon.items.map((x) => ({
      ...x, blocks: x.blocks?.map(ren),
      blockScores: x.blockScores && Object.fromEntries(Object.entries(x.blockScores).map(([k, v]) => [ren(k), v])),
    })),
  };
}
const DOSSIE = "Dossiê";
const levelKey = (x: Pick<CanonItem, "level" | "pinned">) => (x.level ? `nota ${x.level}` : x.pinned ? "fixo (sem nota)" : "sem nota");
// faixa da nota contínua (0–10, largura 1; o 10 exato fica na de cima); sem ela, a nota de 1 a 5
const band = (s: number) => Math.min(9, Math.floor(s));
const bandLabel = (i: number) => `${i}–${i + 1}`;
const bandKey = (x: Pick<CanonItem, "level" | "pinned" | "score">) => (x.score != null ? bandLabel(band(x.score)) : levelKey(x));
// ordem da seção «Por nota»: da faixa (ou nota) mais alta à mais baixa, depois os fixos e os sem nota
const levelRank = (k: string) => (/^\d+–/.test(k) ? -100 - Number(k.split("–")[0]) : k.startsWith("nota ") ? -Number(k.slice(5)) : k.startsWith("fixo") ? 1 : 2);
const fmtScore = (n: number) => n.toFixed(1).replace(".", ",");
const formatSpan = (rows: number[]) =>
  rows.length > 1 && rows[rows.length - 1] - rows[0] === rows.length - 1
    ? `${rows[0]}–${rows[rows.length - 1]}`
    : rows.join(", ");

/** Recorte do card «Como a base foi montada» aberto no painel lateral: grupo e valor. */
/** «card»: a base temática de um card (label = chave do card). */
/** Do raio-x: «camada» (encontrados de uma camada do léxico), «nabase» (na base, de uma camada), «forma» (uma forma do
 *  léxico), «par» (trechos em comum entre duas bases temáticas, label «a|b»), «semuso» (na base, sem base temática). */
/* As chaves `blocks`/`blockScores` dos trechos são as gravadas nas pesquisas: a base temática de cada card. */
type PickSel = { group: "obra" | "aspecto" | "nota" | "base" | "citados" | "avaliados" | "abaixo" | "repetidos" | "card"
  | "camada" | "fora" | "fixos" | "formulas" | "nabase" | "definicao" | "forma" | "par" | "semuso" | "fundo"; label: string };
const LAYERS: Record<string, string> = { nucleo: "Núcleo", familia: "Família", vizinhanca: "Vizinhança", semantica: "Semântica",
  relacao: "Relação", definicao: "Definição", sinonimos: "Sinônimos" };
const LAYER_ORDER = ["relacao", "definicao", "nucleo", "familia", "vizinhanca", "sinonimos", "semantica"];
const LAYER_HINT: Record<string, string> = {
  nucleo: "o termo, as variantes, as siglas e a forma por extenso", familia: "prefixadas e compostas",
  vizinhanca: "sinônimos de outra raiz", semantica: "trechos de mesmo sentido, sem o termo literal",
  sinonimos: "termo raro: os sinônimos que o corpus usa para ele (sugeridos pela IA, contados nas obras)",
  relacao: "os conceitos juntos no parágrafo, cada um em qualquer forma do Thesaurus",
  definicao: "um conceito só no parágrafo: o que ele é e os seus traços",
};
/** Camada de onde o trecho veio (os fixos à parte). */
const layerOf = (x: Pick<CanonItem, "pinned" | "via" | "layer">) =>
  x.pinned ? "fixos" : x.via === "semantic" ? "semantica" : x.layer ?? "nucleo";
// nomes curtos das bases temáticas (diagrama e colunas do mapa)
const BLOCK_SHORT: Record<string, string> = {
  sinonimologia: "Sinonimologia", descritores: "Descritores", casuistica: "Casuística", autopesquisa: "Autopesquisa", desambiguacao: "Desambiguação", especialidades: "Especialidades", analogias_campos: "Campos",
  analogias_parafatos: "Parafatos", analogias_atributos: "Atributos", analogias_antagonicos: "Antagônicos",
};
const BLOCK_ABBR: Record<string, string> = {
  sinonimologia: "Sinon.", descritores: "Descr.", casuistica: "Casuíst.", autopesquisa: "Autopesq.", desambiguacao: "Desamb.", especialidades: "Espec.", analogias_campos: "Campos",
  analogias_parafatos: "Paraf.", analogias_atributos: "Atrib.", analogias_antagonicos: "Antag.",
};
const FATE: Record<Exclude<RatedItem["status"], "base">, string> = {
  abaixo: "abaixo da nota", repetido: "repetido", fora: "fora do teto",
};

function ids(text: string): string[] {
  return [...text.matchAll(CITE_RE)].flatMap((m) => citeIds(m[1]));
}

/** Barras horizontais simples: rótulo, barra proporcional e número. Cada linha abre os seus trechos no painel lateral. */
function Bars({ rows, total, active, onPick, inBase, cutAfter }: {
  rows: [string, number][]; total: number; active?: string; onPick: (label: string) => void;
  /** Quantos de cada linha estão na base: a barra mostra essa parte em cor forte e o resto em cor clara. */
  inBase?: Map<string, number>;
  /** Marca do corte da base, logo depois desta linha. */
  cutAfter?: { label: string; text: string };
}) {
  const max = Math.max(1, ...rows.map(([, n]) => n));
  return (
    <div className="space-y-0.5">
      {rows.map(([label, n]) => (
        <Fragment key={label}>
        <button type="button" onClick={() => onPick(label)} aria-pressed={active === label}
          title={`${label}: ${n} de ${total}${inBase ? ` (${inBase.get(label) ?? 0} na base)` : ""} — clique para ler os trechos`}
          className={cx("grid w-full grid-cols-[minmax(0,1fr)_minmax(4rem,45%)_auto] items-center gap-2 rounded-md px-1.5 py-0.5 text-left text-[12px] transition-colors hover:bg-[var(--tone-bg)]",
            active === label && "bg-[var(--tone-bg)] ring-1 ring-[var(--tone-bd)]")}>
          <span className="truncate text-ink">{label}</span>
          <span className="flex h-2 overflow-hidden rounded-full bg-[var(--tone-bg)]">
            {inBase ? (
              <>
                <span className="h-2 bg-[var(--tone)] opacity-70" style={{ width: `${((inBase.get(label) ?? 0) / max) * 100}%` }} />
                <span className="h-2 bg-[var(--tone)] opacity-25" style={{ width: `${((n - (inBase.get(label) ?? 0)) / max) * 100}%` }} />
              </>
            ) : (
              <span className="block h-2 rounded-full bg-[var(--tone)] opacity-70" style={{ width: `${(n / max) * 100}%` }} />
            )}
          </span>
          <span className="tabular-nums text-muted">{n}</span>
        </button>
        {cutAfter?.label === label && (
          <div className="flex items-center gap-2 px-1.5 py-0.5 text-[10.5px] text-[var(--tone)]" title="Daqui para baixo, os trechos ficam fora da base">
            <span className="h-px flex-1 border-t border-dashed border-[var(--tone-bd)]" />{cutAfter.text}
          </div>
        )}
        </Fragment>
      ))}
    </div>
  );
}

/** Um trecho: número (os da base), pills (destino, fixo, fórmula, nota, aspecto, origem, quem citou), texto e obra. */
function CanonEntry({ x, canon, who, re, status, cards, joinedRows, leadRow }: {
  x: Omit<CanonItem, "id"> & { id?: string }; canon: CanonBase; who?: string[]; re?: RegExp | null; status?: ReactNode;
  /** Blocos em cuja base temática o trecho entrou, com a nota da triagem («Parafatos 7,5»). */
  cards?: string[];
  joinedRows?: number[];
  leadRow?: number;
}) {
  const [open, setOpen] = useState(false);
  const long = x.text.length > 420;
  return (
    <>
      <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
        {x.id && (
          <span className="rounded-md border border-[var(--tone-bd)] px-1.5 text-[11px] font-semibold text-[var(--tone)] tabular-nums">
            {canon.numbered ? citeNum(x.id) : x.id}
          </span>
        )}
        {status}
        {x.pinned && <Pill tone="olive"><BookMarked size={11} /> fixo · {VIA[x.via ?? ""] ?? "definição"}{x.concept && ` de ${x.concept}`}</Pill>}
        {x.formula && <Pill tone="olive">fórmula «{canon.term}: …»</Pill>}
        {x.level ? (
          <Pill tone={x.level >= 5 ? "sage" : x.level >= 4 ? "teal" : x.level >= 3 ? "sky" : "rose"}>
            <span title={x.score != null ? "Nota de 1 a 5 · nota contínua de 0 a 10" : undefined}>
              nota {x.level}{x.score != null && ` · ${fmtScore(x.score)}`}
            </span>
          </Pill>
        ) : null}
        {x.aspect && <Pill tone="lav">{ASPECTS[x.aspect] ?? x.aspect}</Pill>}
        {!x.pinned && x.via && VIA[x.via] && <Pill tone="amber">{VIA[x.via]}</Pill>}
        {x.layer && !x.pinned && x.layer !== "sinonimos" && <Pill tone="amber">{x.layer === "familia" ? "família do termo" : x.layer === "vizinhanca" ? "vizinhança"
          : x.layer === "definicao" ? `definição · ${x.concept ?? ""}` : "relação"}</Pill>}
        {x.reinforced && <Pill tone="clay">reforço da base temática · {BLOCK_SHORT[x.reinforced] ?? x.reinforced}</Pill>}
        {x.pair && <Pill tone="olive">verbete do par</Pill>}
        {x.concepts && x.concepts.length > 1 && (
          <Pill tone="olive">também em {x.concepts.filter((c) => c !== canon.term).join(", ")}</Pill>
        )}
        {who && <Pill tone="indigo">citado · {who.join(", ")}</Pill>}
        {joinedRows && joinedRows.length > 1 && (
          <Pill tone="amber">
            <span title="Parágrafos lidos em conjunto pela IA (continuidade ou enunciado de listagem)">
              {leadRow != null ? "lista" : "unidos"} · §§ {formatSpan(joinedRows)}
            </span>
          </Pill>
        )}
        {!!cards?.length && (
          <Pill tone="sky"><span title={`Nota da triagem em cada card: ${cards.join(" · ")}`}>base temática de {cards.length} {cards.length === 1 ? "card" : "cards"}</span></Pill>
        )}
      </div>
      <div className={cx("font-serif text-[1rem] leading-relaxed text-ink", long && !open && "line-clamp-4")}>
        <InlineCorpus text={x.text} re={re} />{x.trimmed && " […]"}
      </div>
      {long && (
        <button className="mt-1 text-[11.5px] text-muted hover:text-[var(--tone)]" onClick={() => setOpen((o) => !o)}>
          {open ? "mostrar menos" : "mostrar tudo"}
        </button>
      )}
      <MetaLine parts={[x.source, x.title, x.page && `Pág. ${x.page}`, x.number && `Nº ${x.number}`]} />
    </>
  );
}

/** Aba Canônica: os trechos da base canônica, que a síntese e as seções sobre o conceito leram, como foram escolhidos e quem
 *  citou cada um. */
export function CanonView({ canon: canonIn, modules, dossie, llm, running, re, sense }: {
  canon?: CanonBase;
  /** 1.5.003: o Sentido que os cards leram (o card abre a aba; a relação não tem). */
  sense?: SenseInfo;
  modules: Record<string, ModuleResult>;
  dossie?: string;
  llm?: ResearchResult["llm"];
  running: boolean;
  re?: RegExp | null;
}) {
  const canon = useMemo(() => legacyCanon(canonIn), [canonIn]);
  const citeMap = useCitationsMap();
  // filtros do painel lateral (valem para qualquer recorte aberto)
  const [source, setSource] = useState("");
  const [aspect, setAspect] = useState("");
  const [layer, setLayer] = useState("");
  const [onlyCited, setOnlyCited] = useState(false);
  const [onlyJoined, setOnlyJoined] = useState(false);
  const [query, setQuery] = useState("");
  // o painel abre com a base canônica inteira
  const [pick, setPick] = useState<PickSel | null>({ group: "base", label: "" });

  // trecho → cards que o citaram
  const citedBy = useMemo(() => {
    const m = new Map<string, string[]>();
    const add = (id: string, who: string) => m.set(id, [...new Set([...(m.get(id) ?? []), who])]);
    ids(dossie ?? "").forEach((id) => add(id, DOSSIE));
    for (const [key, mod] of Object.entries(modules)) {
      for (const id of mod.citations ?? []) add(id, mod.label || MODULE_LABELS[key] || key);
    }
    return m;
  }, [modules, dossie]);

  if (!canon) {
    return running ? null : (
      <p className="text-sm text-muted">
        Esta pesquisa é anterior à base canônica (ou não chegou a montá-la): refaça a pesquisa para ver os trechos que os cards leram.
      </p>
    );
  }
  const items = canon.items;
  const inBase = new Set(items.map((x) => x.id));
  const cited = items.filter((x) => citedBy.has(x.id)).length;
  const st = canon.stats;
  const hasCut = canon.cut != null;
  // a base da relação «A e B»: os parágrafos conjuntos de maior nota, sem corte, sem aspecto e sem fórmulas
  const isRel = canon.kind === "relation";
  const relCut = isRel && canon.cut != null;  // a base da relação em camadas, com corte (desde a 1.4.116)
  const count = (key: (x: CanonItem) => string) => {
    const m = new Map<string, number>();
    items.forEach((x) => { const k = key(x); if (k) m.set(k, (m.get(k) ?? 0) + 1); });
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  };
  // a obra pelo nome: as definições do glossário trazem a obra com outra grafia («200 Teaticas … — Waldo Vieira»)
  const bookKey = (s: string) => fold(s.replace(/\s+—\s+[^—]*$/, "")).trim();
  const bookNames = new Map<string, string>();
  [...items.filter((x) => !x.pinned), ...items].forEach((x) => {
    const k = bookKey(x.source);
    if (!bookNames.has(k)) bookNames.set(k, x.source.replace(/\s+—\s+[^—]*$/, ""));
  });
  const book = (s: string) => bookNames.get(bookKey(s)) ?? s;
  const bySource = count((x) => book(x.source));
  const byAspect = count((x) => ASPECTS[x.aspect ?? ""] ?? "");
  // «Por nota»: todos os parágrafos avaliados (com a parte que entrou na base); pesquisas antigas, só a base
  const ratedLevels = canon.rated?.length ? (() => {
    const all = new Map<string, number>();
    const base = new Map<string, number>();
    const add = (m: Map<string, number>, k: string) => m.set(k, (m.get(k) ?? 0) + 1);
    const baseItem = new Map(items.map((x) => [x.id, x]));
    for (const r of canon.rated!) {
      const x = r.status === "base" ? baseItem.get(r.ref) : r;
      if (!x) continue;
      add(all, bandKey(x));
      if (r.status === "base") add(base, bandKey(x));
    }
    items.filter((x) => x.pinned).forEach((x) => { add(all, bandKey(x)); add(base, bandKey(x)); });  // fixos não são avaliados
    return { all, base };
  })() : null;
  const byLevel = (ratedLevels ? [...ratedLevels.all.entries()] : count(bandKey))
    .sort((a, b) => levelRank(a[0]) - levelRank(b[0]));
  // marca do corte (pesquisas com a nota contínua): antes da primeira faixa abaixo dele
  const firstBelow = hasCut ? byLevel.findIndex(([k]) => /^\d+–/.test(k) && Number(k.split("–")[0]) < canon.cut!) : -1;
  const cutAfter = firstBelow > 0 ? { label: byLevel[firstBelow - 1][0], text: `corte da base · ${canon.cut}` } : undefined;
  const model = (step: string) => llm?.stepModels?.[step];

  const thematic = CONCEPT_CARDS.some((k) => modules[k]?.thematic);
  const questions = canon.questions ?? [];
  const qIndex = (k: string) => questions.findIndex((q) => q.key === k);
  const cardName = (k: string) => (qIndex(k) >= 0 ? `Pergunta ${qIndex(k) + 1}` : k === "relacao" && isRel ? "Relação"
    : modules[k] ? moduleTitle(k, modules[k]) : MODULE_LABELS[k] ?? k);
  const cardsOf = (x: Pick<CanonItem, "blocks" | "blockScores">) =>
    x.blocks?.map((k) => { const n = x.blockScores?.[k]; return `${cardName(k)}${n != null ? ` ${fmtScore(n)}` : ""}`; });
  // regra da triagem de cada base temática (corte, quantos passaram, teto); a pergunta vai no título
  const rules = canon.blocks;
  const ruleOf = (k: string) => {
    const r = rules?.[k];
    if (!r) return undefined;
    const text = `corte ${String(r.cut).replace(".", ",")} · ${r.passed} ${r.passed === 1 ? "passou" : "passaram"} · teto ${r.max}`
      + (r.min ? ` · mín. ${r.min}` : "");
    return { text: text + (r.lens ? " · com lente" : "") + (r.reinforced ? ` · +${r.reinforced} da busca semântica` : ""),
      title: r.questions.join("\n\n") + (r.lens ? `\n\nNesta pesquisa, a base temática procura: ${r.lens}` : "") };
  };
  const reads = (m: ModuleResult) => !m.thematic
    ? (m.focus?.length ? `a base · ${m.focus.length} em foco` : "a base")
    : m.focus?.length ? `base temática · ${m.focus.length}${m.thematicWeak ? " (completada abaixo do corte)" : ""}`
      : "nenhum trecho do assunto";
  const readers: { label: string; reads: string; cites: number; model?: string; card?: string;
    rule?: { text: string; title: string } }[] = [
    { label: DOSSIE, reads: `a base inteira (${items.length})` + (canon.definition ? ` · definição: ${canon.definition.read}` : ""), cites: ids(dossie ?? "").filter((i) => inBase.has(i)).length, model: model("dossie") },
    ...CONCEPT_CARDS.filter((k) => modules[k]).map((k) => ({
      label: moduleTitle(k, modules[k]),
      reads: reads(modules[k]),
      card: modules[k].thematic && modules[k].focus?.length ? k : undefined,
      rule: modules[k].thematic ? ruleOf(k) : undefined,
      cites: (modules[k].citations ?? []).filter((i) => inBase.has(i)).length,
      model: model(k.startsWith("analogias_") ? "secao:analogias" : `secao:${k}`),
    })),
    ...WORD_CARDS.filter((k) => modules[k]).map((k) => ({
      label: modules[k].label || MODULE_LABELS[k], reads: "só o termo (análise linguística, sem o corpus)", cites: 0,
      model: model(`secao:${k}`),
    })),
    // as perguntas do Orquestrador: os trechos que respondem a cada uma, apontados ao card da relação
    ...questions.map((q, i) => ({
      label: `Pergunta ${i + 1}: ${q.text}`, reads: q.n ? `${q.n} ${q.n === 1 ? "trecho responde" : "trechos respondem"}` : "nenhum trecho responde",
      card: q.n ? q.key : undefined, rule: { text: "nota 5 ou mais · até 8", title: `Pergunta à IA, para cada trecho da base:\n${q.text}` },
      cites: 0,
    })),
  ];


  // painel lateral: os trechos do recorte clicado no card «Como a base foi montada» (clicar de novo fecha)
  const toggle = (p: PickSel) => setPick((cur) => (cur && cur.group === p.group && cur.label === p.label ? null : p));
  const inPick = (x: CanonItem, p: PickSel) =>
    p.group === "obra" ? book(x.source) === p.label
      : p.group === "aspecto" ? ASPECTS[x.aspect ?? ""] === p.label
        : p.group === "nota" ? bandKey(x) === p.label
          : p.group === "citados" ? citedBy.has(x.id)
            : p.group === "card" ? !!x.pinned || !!x.blocks?.includes(p.label) : true;
  // avaliados, abaixo da nota e repetidos: da lista de parágrafos avaliados (só nas pesquisas que a guardam)
  const rated = canon.rated;
  const byId = new Map(items.map((x) => [x.id, x]));
  const label = (id: string) => (canon.numbered ? citeNum(id) : id);
  type Shown = { r?: RatedItem; x: Omit<CanonItem, "id"> & { id?: string } };
  const fromRated = (keep: (r: RatedItem) => boolean): Shown[] => (rated ?? []).filter(keep)
    .flatMap((r): Shown[] => {
      if (r.status !== "base") return [{ r, x: r }];
      const x = byId.get(r.ref);
      return x ? [{ r, x }] : [];
    })
    .sort((a, b) => (b.x.score ?? b.x.level ?? 0) - (a.x.score ?? a.x.level ?? 0));
  const ratedGroup = pick && (pick.group === "avaliados" ? () => true : pick.group === "abaixo"
    ? (r: RatedItem) => r.status === "abaixo" : pick.group === "repetidos" ? (r: RatedItem) => r.status === "repetido" : null);
  const byNote = pick?.group === "nota" && rated?.length
    ? [...fromRated((r) => bandKey(r.status === "base" ? byId.get(r.ref) ?? {} : r) === pick.label),
      ...items.filter((x) => x.pinned && bandKey(x) === pick.label).map((x) => ({ x }))]
    : null;
  // todos os trechos, cada um com o seu destino: os avaliados (pesquisas que os guardam) e os fixos, que não são avaliados
  const hasRated = !!rated?.length;
  const allShown: Shown[] = hasRated ? [...fromRated(() => true), ...items.filter((x) => x.pinned).map((x) => ({ x }))]
    : items.map((x) => ({ x }));
  const baseOnly = (keep: (x: CanonItem) => boolean): Shown[] => items.filter(keep).map((x) => ({ x }));
  const defIds = new Set(canon.definition?.ids ?? []);
  const xray = (p: PickSel): Shown[] | null => {
    const [a, b] = p.label.split("|");
    switch (p.group) {
      case "camada": return allShown.filter((s) => !s.x.pinned && layerOf(s.x) === p.label);
      case "fora": return fromRated((r) => r.status === "fora");
      case "fixos": return baseOnly((x) => !!x.pinned);
      case "formulas": return baseOnly((x) => !!x.formula);
      case "nabase": return baseOnly((x) => !x.pinned && !x.formula && layerOf(x) === p.label);
      case "fundo": return allShown.filter((s) => !!s.x.deep);
      case "definicao": return baseOnly((x) => !!x.pinned || defIds.has(x.id));
      case "forma": return allShown.filter((s) => s.x.form === p.label);
      case "par": return baseOnly((x) => !x.pinned && !!x.blocks?.includes(a) && !!x.blocks?.includes(b));
      case "semuso": return baseOnly((x) => !x.pinned && !x.blocks?.length);
      default: return null;
    }
  };
  const picked: Shown[] = !pick ? []
    : xray(pick) ?? byNote ?? (ratedGroup ? fromRated(ratedGroup) : items.filter((x) => inPick(x, pick)).map((x) => ({ x })));
  const pickTitle = pick && {
    obra: pick.label, aspecto: `Aspecto · ${pick.label}`, base: isRel ? "Base da relação" : "Base canônica", citados: "Citados",
    nota: /^\d+–/.test(pick.label) ? `Nota ${pick.label}` : pick.label.charAt(0).toUpperCase() + pick.label.slice(1),
    card: `Base temática · ${cardName(pick.label)}`, avaliados: "Parágrafos avaliados", abaixo: hasCut ? `Abaixo do corte ${canon.cut}` : `Abaixo da nota ${canon.minLevel ?? 3}`, repetidos: "Repetidos",
    camada: `Base de entrada · ${LAYERS[pick.label] ?? pick.label}`, fora: isRel ? "Fora das vagas" : "Fora do teto", fixos: isRel ? "Fixos · verbetes do par" : "Fixos · verbete e glossário",
    formulas: `Fórmulas «${canon.term}: …»`, nabase: `Na base · ${LAYERS[pick.label] ?? pick.label}`, fundo: "Vindos de mais fundo",
    definicao: "Lidos pela definição nuclear", forma: `Forma · ${pick.label}`, semuso: "Na base, sem base temática",
    par: (() => { const [a, b] = pick.label.split("|"); return a === b ? `Base temática · ${cardName(a)} (sem os fixos)` : `Em comum · ${cardName(a)} e ${cardName(b)}`; })(),
  }[pick.group];
  const fatePill = (r?: RatedItem) => !r || pick?.group === "abaixo" ? null
    : r.status === "base" ? <Pill tone="sage">na base</Pill>
      : r.status === "repetido" && r.twin ? <Pill tone="rose">repetido de {label(r.twin)}</Pill>
        : r.status === "repetido" && r.twinOut ? (
          <Pill tone="rose">
            <span title="O trecho que ficou no lugar deste não coube na base">
              repetido de: {[book(r.twinOut.source), r.twinOut.title].filter(Boolean).join(" · ")} (fora da base)
            </span>
          </Pill>
        )
        : <Pill tone={r.status === "abaixo" ? "rose" : "amber"}>{FATE[r.status]}</Pill>;
  const at = (group: PickSel["group"]) => (pick?.group === group ? pick.label : undefined);
  // filtros sobre o recorte aberto: as opções e as contagens são as do recorte
  const joinedOf = (x: Shown["x"]) => {
    const cidRef = x.id ? citeMap.get(x.id) : undefined;
    return {
      rows: x.contextRows ?? cidRef?.contextRows,
      lead: x.leadRow ?? cidRef?.leadRow,
    };
  };
  const joinedN = picked.filter(({ x }) => (joinedOf(x).rows?.length ?? 0) > 1).length;
  const q = fold(query.trim());
  const visible = picked.filter(({ x }) => (!source || book(x.source) === source) && (!aspect || x.aspect === aspect)
    && (!layer || layerOf(x) === layer) && (!onlyCited || (!!x.id && citedBy.has(x.id)))
    && (!onlyJoined || (joinedOf(x).rows?.length ?? 0) > 1)
    && (!q || fold(`${x.title} ${x.text}`).includes(q)));
  const optCount = (key: (x: Shown["x"]) => string) => {
    const m = new Map<string, number>();
    picked.forEach(({ x }) => { const k = key(x); if (k) m.set(k, (m.get(k) ?? 0) + 1); });
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  };
  const filtered = !!(source || aspect || layer || onlyCited || onlyJoined || q);
  const clearFilters = () => { setSource(""); setAspect(""); setLayer(""); setOnlyCited(false); setOnlyJoined(false); setQuery(""); };
  const sel = "h-7 min-w-0 rounded-lg border border-line bg-surface px-1.5 text-[12px] text-ink outline-none focus:border-[var(--tone-bd)]";
  const panel = pick && (
    <ToneCard tone="amber" fixedTone icon={<BookOpenText size={14} />}
      title={`${pickTitle} · ${picked.length} ${picked.length === 1 ? "trecho" : "trechos"}${filtered ? ` (${visible.length} com os filtros)` : ""}`}
      aside={
        <button type="button" onClick={() => setPick(null)} aria-label="Fechar o painel"
          className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink">
          <X size={14} />
        </button>
      }>
      <div className="mb-4 grid grid-cols-2 gap-1.5 border-b border-line/60 pb-3 text-[12px]">
        <select aria-label="Filtrar por obra" className={cx(sel, "col-span-2")} value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">Todas as obras</option>
          {optCount((x) => book(x.source)).map(([k, n]) => <option key={k} value={k}>{k} ({n})</option>)}
          {source && !picked.some(({ x }) => book(x.source) === source) && <option value={source}>{source} (0)</option>}
        </select>
        {!isRel && <select aria-label="Filtrar por aspecto" className={sel} value={aspect} onChange={(e) => setAspect(e.target.value)}>
          <option value="">Todos os aspectos</option>
          {optCount((x) => x.aspect ?? "").map(([k, n]) => <option key={k} value={k}>{ASPECTS[k] ?? k} ({n})</option>)}
        </select>}
        <select aria-label="Filtrar por camada" className={sel} value={layer} onChange={(e) => setLayer(e.target.value)}>
          <option value="">Todas as camadas</option>
          {optCount((x) => layerOf(x)).map(([k, n]) => <option key={k} value={k}>{k === "fixos" ? "Fixos" : LAYERS[k] ?? k} ({n})</option>)}
        </select>
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Buscar no texto…"
          aria-label="Buscar no texto dos trechos" className={cx(sel, "px-2.5")} />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-ink">
              <input type="checkbox" checked={onlyCited} onChange={(e) => setOnlyCited(e.target.checked)} /> só os citados
            </label>
            {(joinedN > 0 || onlyJoined) && (
              <label className="inline-flex items-center gap-1.5 text-ink" title="Filtrar apenas trechos que tiveram parágrafos vizinhos unidos">
                <input type="checkbox" checked={onlyJoined} onChange={(e) => setOnlyJoined(e.target.checked)} /> só unidos ({joinedN})
              </label>
            )}
          </div>
          {filtered && (
            <button type="button" onClick={clearFilters} className="text-[11.5px] text-muted hover:text-[var(--tone)] hover:underline">
              limpar
            </button>
          )}
        </div>
      </div>
      <ol className="space-y-4">
        {visible.map(({ r, x }, i) => {
          const j = joinedOf(x);
          return (
            <li key={x.id ?? `r${i}`} className="border-b border-line/50 pb-4 last:border-0 last:pb-0">
              <CanonEntry x={x} canon={canon} who={x.id ? citedBy.get(x.id) : undefined} re={re} status={fatePill(r)}
                cards={pick?.group === "card" ? undefined : cardsOf(x)} joinedRows={j.rows} leadRow={j.lead} />
            </li>
          );
        })}
        {!visible.length && <li className="text-sm text-muted">{picked.length ? "Nenhum trecho com esses filtros." : "Nenhum trecho neste recorte."}</li>}
      </ol>
    </ToneCard>
  );

  // raio-x: o funil em colunas (encontrados por camada → avaliados → destino → leitores)
  const on = (group: PickSel["group"], l = "") => pick?.group === group && pick.label === l;
  const node = (key: string, label: string, n: number, tone: Tone, sel?: PickSel, hint?: string): FlowNode => ({
    key, label, n, tone, hint, pick: sel && n ? () => toggle(sel) : undefined, active: !!sel && on(sel.group, sel.label),
  });
  const tally = (list: Shown[], key: (s: Shown) => string) => {
    const m = new Map<string, number>();
    list.forEach((s) => { const k = key(s); if (k) m.set(k, (m.get(k) ?? 0) + 1); });
    return m;
  };
  const found = tally(allShown.filter((s) => !s.x.pinned), (s) => layerOf(s.x));
  const pinnedN = items.filter((x) => x.pinned).length;
  const statusN = (status: RatedItem["status"]) => rated?.filter((r) => r.status === status).length ?? 0;
  const layerKeys = LAYER_ORDER.filter((k) => found.get(k));
  const blockKeys = CONCEPT_CARDS.filter((k) => modules[k]?.thematic);
  const blockN = (k: string) => items.filter((x) => x.pinned || x.blocks?.includes(k)).length;
  const colFound: FlowNode[] = [
    ...(pinnedN ? [node("fixos", "Fixos", pinnedN, "olive", { group: "fixos", label: "" }, isRel
      ? (relCut ? "o verbete de cada conceito: não é avaliado" : "os verbetes cujo título reúne os conceitos: não são avaliados")
      : "o verbete e as definições literais do glossário: não são avaliados")] : []),
    ...(hasRated ? layerKeys.map((k) => node(k, LAYERS[k], found.get(k)!, "amber", { group: "camada", label: k }, LAYER_HINT[k]))
      : [node("enc", "Base de entrada", st.candidates, "amber")]),
  ];
  const colRated = [node("aval", "Avaliados pela IA", st.candidates, "sky", hasRated ? { group: "avaliados", label: "" } : undefined,
    isRel ? (relCut ? "nota de 0 a 10: o quanto o parágrafo mostra a relação ou, com um conceito só, o quanto o explica"
      : "nota de 0 a 10: o quanto o parágrafo mostra a relação") : "nota de 0 a 10 e aspecto para cada parágrafo")];
  const colFate = isRel ? [
    ...(relCut && statusN("abaixo") ? [node("abaixo", `Abaixo do corte ${canon.cut}`, statusN("abaixo"), "rose", { group: "abaixo", label: "" },
      "só mencionam os conceitos, sem mostrar a relação nem explicá-los")] : []),
    ...(statusN("fora") ? [node("fora", "Fora das vagas", statusN("fora"), "amber", { group: "fora", label: "" },
      relCut ? "passaram no corte, mas não couberam nas vagas" : `avaliados, mas abaixo dos ${canon.max} de maior nota`)] : []),
    node("base", canon.card ? "Canônica da relação" : "Base da relação", items.length, "sage", { group: "base", label: "" },
      canon.card ? `o verbete e a definição de cada conceito (das canônicas deles) e os parágrafos conjuntos, até ${canon.max}`
        : relCut ? "o verbete e a definição de cada conceito e os parágrafos sobre a relação" : `até ${canon.max} parágrafos conjuntos`),
  ] : [
    node("abaixo", `Abaixo do corte ${canon.cut ?? canon.minLevel ?? ""}`.trim(), hasRated ? statusN("abaixo") : st.belowMin, "rose",
      hasRated ? { group: "abaixo", label: "" } : undefined, "só mencionam ou usam o termo sem explicá-lo"),
    node("repetidos", "Repetidos", hasRated ? statusN("repetido") : st.duplicates, "rose", hasRated ? { group: "repetidos", label: "" } : undefined,
      "o mesmo texto, ou a mesma ideia com outra redação, de um trecho que ficou"),
    ...(hasRated && statusN("fora") ? [node("fora", "Fora do teto", statusN("fora"), "amber", { group: "fora", label: "" },
      `passaram no corte, mas não couberam nas ${canon.max} vagas`)] : []),
    node("base", "Base canônica", items.length, "sage", { group: "base", label: "" }, `até ${canon.max} trechos`),
  ];
  const colReaders: FlowNode[] = [
    canon.card
      ? node("card-relacao", "Relação", canon.card.read, "indigo", { group: "card", label: "relacao" },
        `base temática do card: os verbetes, até ${canon.card.defs} trechos de cada conceito e até ${canon.card.max} parágrafos conjuntos`)
      : node("comp", "Compreensão", items.length, "indigo", { group: "base", label: "" }, "lê a base inteira"),
    ...(canon.definition ? [node("def", "Definição nuclear", canon.definition.read, "clay", { group: "definicao", label: "" },
      "os fixos e os trechos que melhor definem o termo")] : []),
    ...questions.map((q, i) => node(`card-${q.key}`, `Pergunta ${i + 1}`, q.n, "clay", q.n ? { group: "card", label: q.key } : undefined,
      q.text)),
    ...(blockKeys.length ? blockKeys.map((k) => node(`card-${k}`, BLOCK_SHORT[k] ?? cardName(k), blockN(k), MODULE_TONES[k] ?? "sky",
      { group: "card", label: k }, `base temática de ${cardName(k)} (fixos incluídos)`))
      : CONCEPT_CARDS.some((k) => modules[k]) ? [node("blocos", "Cards (a base inteira)", items.length, "sky")] : []),
  ];
  const flowLinks: FlowLink[] = [
    ...colFound.filter((x) => x.key !== "fixos").map((x) => ({ from: x.key, to: "aval", n: x.n })),
    { from: "fixos", to: "base", n: pinnedN },
    ...colFate.filter((x) => x.key !== "base").map((x) => ({ from: "aval", to: x.key, n: x.n })),
    { from: "aval", to: "base", n: hasRated ? statusN("base") : Math.max(0, items.length - pinnedN) },
    ...colReaders.map((x) => ({ from: "base", to: x.key, n: x.n })),
  ];
  // composição da base e o léxico canônico (a forma que trouxe cada trecho; pesquisas a partir da 1.4.8)
  const inBaseLayer = tally(items.filter((x) => !x.pinned && !x.formula).map((x) => ({ x })), (s) => layerOf(s.x));
  const formulasN = items.filter((x) => x.formula).length;
  const deepN = allShown.filter((s) => s.x.deep).length;
  const hasForms = allShown.some((s) => s.x.form);
  const formsOf = (match: (x: Pick<CanonItem, "pinned" | "via" | "layer" | "concept">) => boolean) => {
    const all = tally(allShown.filter((s) => !s.x.pinned && match(s.x)), (s) => s.x.form ?? "");
    const base = tally(items.filter((x) => !x.pinned && match(x)).map((x) => ({ x })), (s) => s.x.form ?? "");
    return { rows: [...all.entries()].sort((a, b) => b[1] - a[1]), base };
  };
  // colunas do léxico: as camadas do termo; na relação, cada conceito (as formas dos parágrafos de um conceito só)
  const relConcepts = [...new Set(allShown.map((s) => s.x.layer === "definicao" ? s.x.concept ?? "" : "").filter(Boolean))];
  const lexCols = isRel
    ? relConcepts.map((c) => ({ key: c, label: c, hint: `as formas de «${c}» que trouxeram os parágrafos de um conceito só`,
      ...formsOf((x) => x.layer === "definicao" && x.concept === c) }))
    : ["nucleo", "familia", "vizinhanca", ...(allShown.some((s) => s.x.layer === "sinonimos") ? ["sinonimos"] : [])]
      .map((k) => ({ key: k, label: LAYERS[k], hint: LAYER_HINT[k], ...formsOf((x) => layerOf(x) === k) }));
  const pairN = (a: string, b: string) => items.filter((x) => !x.pinned && !!x.blocks?.includes(a) && !!x.blocks?.includes(b)).length;
  const unusedN = items.filter((x) => !x.pinned && !x.blocks?.length).length;
  const blockNames = Object.fromEntries(blockKeys.map((k) => [k, cardName(k)]));

  return (
    <SidePanelLayout panel={panel} label="painel de trechos">
    <div className="space-y-5">
      {sense && <SenseCard sense={sense} />}
      <ToneCard tone="olive" icon={<Workflow size={14} />} title="Raio-x da base" audit="canon"
        aside={<InfoTip label="Como a base é montada">
          {isRel ? relCut ? <>Cada conceito foi buscado com as suas formas do Thesaurus. Os parágrafos que reúnem os conceitos
            receberam da IA uma nota de 0 a 10 pelo quanto mostram a relação (com o objetivo do Orquestrador, quando há); os que
            têm um conceito só, pelo quanto o explicam. Na base: o verbete de cada conceito (fixo), os trechos que melhor
            definem e caracterizam cada um e os parágrafos sobre a relação, todos com nota {canon.cut} ou mais, com um mínimo
            de 3 por obra e sem repetidos. Os verbetes da Enciclopédia cujo título reúne os conceitos concorrem com nota, como
            os demais. {canon.card ? <>A canônica traz todos os parágrafos conjuntos que passaram no corte; o card da Relação e as
            tabelas leem a base temática dele: os verbetes, até {canon.card.defs} trechos de cada conceito (tirados da canônica
            do conceito, com os mesmos números) e até {canon.card.max} parágrafos conjuntos.</> : "A Compreensão da relação e as tabelas leem a base inteira."}</>
          : <>A IA deu a cada parágrafo que reúne os conceitos uma nota de 0 a 10: o quanto ele mostra a relação entre
            eles. Ficaram os {canon.max} de maior nota, sem corte de nota, com um mínimo de 3 por obra e sem repetidos. Os verbetes
            da Enciclopédia cujo título reúne os conceitos entram fixos, primeiro. A Compreensão da relação lê a base inteira.</>
          : <>{hasCut
            ? <>A IA deu nota (0–10: quanto o parágrafo acrescenta sobre o conceito) e aspecto a cada parágrafo encontrado. Ficaram os
              de nota {canon.cut} ou mais, sem</>
            : <>A IA deu nota (1–5) e aspecto a cada parágrafo encontrado. Ficaram os de nota {canon.minLevel ?? 3} ou mais, sem</>}{" "}
          repetidos (também a mesma ideia com outra redação), até {canon.max} trechos, com um mínimo por obra e por aspecto. O verbete e as definições literais do glossário
          entram fixos, primeiro; depois, as fórmulas curtas «{canon.term}: …», com qualquer nota (a escala pune a
          brevidade). {thematic
            ? "Depois, a triagem das bases temáticas: cada card (Desambiguação, Parafatos, Casuística…) faz a sua pergunta a todos os trechos da base, e a IA dá a cada um uma nota de 0 a 10. A base temática do card são os fixos mais os trechos no corte dele ou acima, até o teto; se faltarem trechos para o mínimo, entram os logo abaixo do corte. O Dossiê lê a base canônica geral (ver «O que cada card leu»)."
            : "Sem a triagem das bases temáticas, todos os cards sobre o conceito leram esta mesma base."}</>}
        </InfoTip>}>
        <FlowDiagram titles={["Base de entrada", "Avaliação", "Destino", "Quem lê"]}
          columns={[colFound, colRated, colFate, colReaders]} links={flowLinks} />
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Na base</span>
          <Chip label="fixos" n={pinnedN} onClick={() => toggle({ group: "fixos", label: "" })} active={on("fixos")}
            title={isRel ? (relCut ? "O verbete de cada conceito" : "Os verbetes cujo título reúne os conceitos") : "O verbete e as definições literais do glossário"} />
          {!isRel && <Chip label="fórmulas" n={formulasN} onClick={() => toggle({ group: "formulas", label: "" })} active={on("formulas")}
            title={`«${canon.term}: …», com vaga reservada e qualquer nota`} />}
          {LAYER_ORDER.filter((k) => inBaseLayer.get(k)).map((k) => (
            <Chip key={k} label={LAYERS[k].toLowerCase()} n={inBaseLayer.get(k)!} onClick={() => toggle({ group: "nabase", label: k })}
              active={on("nabase", k)} title={LAYER_HINT[k]} />
          ))}
          <Chip label="citados" n={cited} onClick={() => toggle({ group: "citados", label: "" })} active={on("citados")}
            title={`${items.length ? Math.round((cited / items.length) * 100) : 0}% da base citada pelos cards`} />
          {!!deepN && (
            <Chip label="vindos de mais fundo" n={deepN} onClick={() => toggle({ group: "fundo", label: "" })} active={on("fundo")}
              title="Abaixo dos avaliados pelo BM25, trazidos por terem o termo no título, em negrito ou na Definologia" />
          )}
        </div>
      </ToneCard>

      {hasForms && (
        <ToneCard tone="amber" icon={<Shapes size={14} />} title="Léxico canônico">
          <p className="mb-3 text-[12.5px] leading-snug text-muted">
            {isRel ? "As formas de cada conceito (o termo e as do Thesaurus) que trouxeram os parágrafos de um conceito só"
              : "As formas do termo que trouxeram parágrafos, por camada"}; a parte forte da barra é a que entrou na base. Clique numa
            forma para ler os seus trechos.
          </p>
          <div className={cx("grid gap-5", isRel ? "md:grid-cols-2" : "md:grid-cols-3")}>
            {lexCols.map(({ key: k, label, hint, rows, base }) => {
              const total = rows.reduce((t, [, n]) => t + n, 0);
              return (
                <div key={k}>
                  <div className="mb-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase" title={hint}>
                    {label} · {total}
                  </div>
                  {rows.length ? (
                    <Bars rows={rows} total={total} inBase={base} active={at("forma")}
                      onPick={(l) => toggle({ group: "forma", label: l })} />
                  ) : <p className="px-1.5 text-[12px] text-muted">Nenhum parágrafo nesta camada.</p>}
                </div>
              );
            })}
          </div>
        </ToneCard>
      )}

      <ToneCard tone="olive" icon={<BarChart3 size={14} />} title="Distribuição da base">
        <div className={cx("grid gap-5", isRel ? "md:grid-cols-2" : "md:grid-cols-3")}>
          <div>
            <div className="mb-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Por obra</div>
            <Bars rows={bySource} total={items.length} active={at("obra")} onPick={(l) => toggle({ group: "obra", label: l })} />
          </div>
          {!isRel && <div>
            <div className="mb-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Por aspecto</div>
            <Bars rows={byAspect} total={items.length} active={at("aspecto")} onPick={(l) => toggle({ group: "aspecto", label: l })} />
          </div>}
          <div>
            <div className="mb-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Por nota</div>
            <Bars rows={byLevel} total={ratedLevels ? byLevel.reduce((a, [, n]) => a + n, 0) : items.length} inBase={ratedLevels?.base} cutAfter={cutAfter}
              active={at("nota")} onPick={(l) => toggle({ group: "nota", label: l })} />
          </div>
        </div>
      </ToneCard>

      <ToneCard tone="sage" icon={<ListChecks size={14} />} title="O que cada card leu">
        <table className="w-full text-[12.5px]">
          <thead>
            <tr className="border-b border-line text-left text-[11px] text-muted">
              <th className="py-1.5 pr-3 font-medium">Bloco</th>
              <th className="py-1.5 pr-3 font-medium">Leu</th>
              <th className="py-1.5 pr-3 font-medium">Triagem</th>
              <th className="py-1.5 pr-3 text-right font-medium">Trechos citados</th>
              <th className="py-1.5 font-medium">Modelo</th>
            </tr>
          </thead>
          <tbody>
            {readers.map((x) => (
              <tr key={x.label} className="border-b border-line/50 last:border-0">
                <td className="py-1.5 pr-3 text-ink">{x.label}</td>
                <td className="py-1.5 pr-3 text-muted">
                  {x.card ? (
                    <button type="button" onClick={() => toggle({ group: "card", label: x.card! })} aria-pressed={at("card") === x.card}
                      title="Clique para ler os trechos da base temática deste card"
                      className={cx("rounded-md px-1 text-left underline decoration-dotted underline-offset-2 hover:text-[var(--tone)]",
                        at("card") === x.card && "bg-[var(--tone-bg)] text-[var(--tone)]")}>
                      {x.reads}
                    </button>
                  ) : x.reads}
                </td>
                <td className="py-1.5 pr-3 text-muted">
                  {x.rule ? <span title={`Pergunta da triagem:\n${x.rule.title}`} className="cursor-help">{x.rule.text}</span> : "—"}
                </td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{x.cites || "—"}</td>
                <td className="py-1.5 text-muted">{x.model ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-[11px] text-muted">
          {thematic
            ? "«Base temática»: os fixos (verbete e glossário) e os trechos que a triagem apontou para o assunto do card; o card não leu os demais. «Triagem»: o corte da nota, quantos trechos o alcançaram e o teto (passe o mouse para ver a pergunta)."
            : "«Em foco»: os trechos da base apontados ao card como os mais pertinentes ao seu assunto; os demais também valem."}
        </p>
      </ToneCard>

      {blockKeys.length > 1 && (
        <ToneCard tone="sky" icon={<LayoutGrid size={14} />} title="Sobreposição entre as bases temáticas">
          <p className="mb-3 text-[12.5px] leading-snug text-muted">
            Na diagonal, quantos trechos da base cada card leu (sem os fixos, que todos leem); fora dela, quantos dois cards leram
            em comum. Clique numa célula para ler os trechos.
          </p>
          <OverlapMatrix keys={blockKeys} names={blockNames} short={BLOCK_ABBR} count={pairN} active={at("par")}
            onPick={(a, b) => toggle({ group: "par", label: `${a}|${b}` })} />
          <div className="mt-3">
            <Chip label="na base, sem nenhuma base temática" n={unusedN} onClick={() => toggle({ group: "semuso", label: "" })} active={on("semuso")}
              title="Trechos que só a compreensão leu" />
          </div>
        </ToneCard>
      )}
    </div>
    </SidePanelLayout>
  );
}
