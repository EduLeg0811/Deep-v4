import {
  BookOpen,
  CheckCircle2,
  Compass,
  Download,
  ExternalLink,
  FilePenLine,
  Hash,
  Layers,
  Loader2,
  Quote,
  RotateCcw,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TriangleAlert,
  Wrench,
} from "lucide-react";
import { motion } from "motion/react";
import { useMemo, useState } from "react";
import { api } from "../lib/api";
import { useAddCitations } from "../lib/citations";
import { MODELO_RACIOCINIO, MODELOS } from "../lib/modelos.gerado";
import { toneVars, type Tone } from "../lib/tones";
import type {
  ArtigoCitacaoBibliografia,
  ArtigoCitacaoWord,
  ArtigoEnfoque,
  ArtigoExtensao,
  ArtigoResult,
  Research,
} from "../lib/types";
import type { Typography } from "./ViewToolbar";
import {
  applyArtigoStreamEvent,
  ArtigoLogPanel,
  createInitialArtigoLog,
  type ArtigoRunLog,
} from "./ArtigoLogPanel";
import { cx, InfoTip, Markdown, Pill, PillTabs, Segmented, ToneCard } from "./ui";

type CiteDisplayMode = "trechos" | "bibliografico" | "numerado";
type EffortOption = "low" | "medium" | "high";

const EXTENSAO_OPTIONS: { value: ArtigoExtensao; label: string; hint: string }[] = [
  { value: "conciso", label: "Conciso", hint: "3 seções · ~6–7 parágrafos" },
  { value: "padrao", label: "Padrão", hint: "4 seções · ~10–12 parágrafos" },
  { value: "aprofundado", label: "Aprofundado", hint: "5 seções · ~15–18 parágrafos" },
  { value: "completo", label: "Completo", hint: "Até 8 seções · cobertura máxima das ideias do Deep Research" },
];

const CITACAO_WORD_OPTIONS: { value: ArtigoCitacaoWord; label: string }[] = [
  { value: "bibliografico", label: "Por obra (Livro, cap., pág.)" },
  { value: "numerado", label: "Numerado [1] + Bibliografia" },
];

const EFFORT_OPTIONS: { value: EffortOption; label: string }[] = [
  { value: "low", label: "Baixo" },
  { value: "medium", label: "Médio" },
  { value: "high", label: "Alto" },
];

const ENFOQUE_CARDS: {
  value: ArtigoEnfoque;
  label: string;
  desc: string;
  tone: Tone;
  icon: typeof Compass;
}[] = [
  {
    value: "teatico",
    label: "Teático (Equilibrado)",
    desc: "Equilibra base conceitual, mecanismo/holossoma e aplicação.",
    tone: "indigo",
    icon: Compass,
  },
  {
    value: "teorico",
    label: "Teórico-Conceitual",
    desc: "Prioriza natureza, propriedades, distinções e relações.",
    tone: "sky",
    icon: Layers,
  },
  {
    value: "paratecnologico",
    label: "Paratecnológico",
    desc: "Prioriza técnicas, procedimentos, autopesquisa e efeitos.",
    tone: "sage",
    icon: Wrench,
  },
  {
    value: "assistencial",
    label: "Cosmoético-Assistencial",
    desc: "Prioriza qualificação evolutiva, profilaxia e interassistência.",
    tone: "amber",
    icon: Scale,
  },
];

const CITE_GROUP_RE = /\[\s*(T\d+(?:\s*[,;]\s*T?\d+)*)\s*\]/g;
const CITE_NUM_RE = /T?(\d+)/g;

function substituirCitacoesBibliografia(
  texto: string,
  bibMap: Record<string, ArtigoCitacaoBibliografia>,
): string {
  return texto.replace(CITE_GROUP_RE, (_full, inner: string) => {
    const rotulos: string[] = [];
    for (const m of inner.matchAll(CITE_NUM_RE)) {
      const cid = `T${m[1]}`;
      const rotulo = bibMap[cid]?.rotulo ?? cid;
      if (rotulo && !rotulos.includes(rotulo)) rotulos.push(rotulo);
    }
    return rotulos.length ? `*(${rotulos.join("; ")})*` : "";
  });
}

function coletarBibliografiaNumerada(artigo: ArtigoResult | null): {
  numByRotulo: Record<string, number>;
  entries: { seq: number; info: ArtigoCitacaoBibliografia }[];
} {
  if (!artigo) return { numByRotulo: {}, entries: [] };
  const texts = [
    artigo.definologia.texto,
    ...artigo.secoes.flatMap((s) => s.paragrafos.map((p) => p.texto)),
  ];
  const numByRotulo: Record<string, number> = {};
  const entries: { seq: number; info: ArtigoCitacaoBibliografia }[] = [];
  for (const txt of texts) {
    for (const m of txt.matchAll(CITE_GROUP_RE)) {
      for (const n of m[1].matchAll(CITE_NUM_RE)) {
        const cid = `T${n[1]}`;
        const info = artigo.citacoesBibliografia[cid] ?? {
          id: cid,
          obra: "",
          capitulo: "",
          secao: "",
          pagina: "",
          rotulo: cid,
        };
        const rotulo = info.rotulo || cid;
        if (!(rotulo in numByRotulo)) {
          const seq = entries.length + 1;
          numByRotulo[rotulo] = seq;
          entries.push({ seq, info });
        }
      }
    }
  }
  return { numByRotulo, entries };
}

function substituirCitacoesNumeradas(
  texto: string,
  bibMap: Record<string, ArtigoCitacaoBibliografia>,
  numByRotulo: Record<string, number>,
): string {
  return texto.replace(CITE_GROUP_RE, (_full, inner: string) => {
    const nums: number[] = [];
    for (const m of inner.matchAll(CITE_NUM_RE)) {
      const cid = `T${m[1]}`;
      const rotulo = bibMap[cid]?.rotulo ?? cid;
      const num = numByRotulo[rotulo];
      if (num != null && !nums.includes(num)) nums.push(num);
    }
    return nums.length ? `**[${nums.join(", ")}]**` : "";
  });
}

function extrairEspecialidadesIniciais(research: Research, artigo: ArtigoResult | null): string[] {
  const seen = new Set<string>();
  const list: string[] = [];
  const push = (raw?: string | null) => {
    const clean = (raw ?? "").trim();
    if (!clean) return;
    const key = clean.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      list.push(clean);
    }
  };
  const r = research.result;
  push(artigo?.especialidade);
  for (const sp of artigo?.especialidadesDisponiveis ?? []) push(sp);
  push(r?.definologia?.especialidade);
  push(r?.neologia?.verbete?.especialidade);
  for (const p of r?.parts ?? []) {
    push(p.definologia?.especialidade);
    push(p.neologia?.verbete?.especialidade);
  }
  for (const v of [...(r?.verbetes ?? []), ...(r?.verbetesMore ?? [])]) push(v.area);
  return list;
}

function contarInsumosPesquisa(research: Research) {
  const r = research.result;
  const ids = new Set<string>();
  for (const it of r?.canon?.items ?? []) if (it.id) ids.add(it.id);
  for (const p of r?.parts ?? []) {
    for (const it of p.canon?.items ?? []) if (it.id) ids.add(it.id);
  }
  for (const it of r?.relation?.canon?.items ?? []) if (it.id) ids.add(it.id);

  let blocosCount = 0;
  for (const store of Object.values(r?.blocos ?? {})) {
    for (const blk of Object.values(store ?? {})) {
      if ((blk.itens?.length ?? 0) > 0 || blk.sintese?.trim()) blocosCount += 1;
    }
  }
  const taxCount = r?.taxonomia?.grupos?.length ?? 0;
  const isBinomio = (r?.multi?.parts?.length ?? 0) >= 2;
  return { canonCount: ids.size, blocosCount, taxCount, isBinomio, parts: r?.multi?.parts ?? [] };
}

export function ArtigoView({
  research,
  typo,
  onSaved,
  onResearch,
}: {
  research: Research;
  typo?: Typography;
  onSaved?: (id: string) => Promise<void>;
  onResearch?: (term: string) => void;
}) {
  const savedArtigo = research.result?.artigo ?? null;
  const [localArtigo, setLocalArtigo] = useState<{ rid: string; data: ArtigoResult } | null>(null);
  const artigo = localArtigo?.rid === research.id ? localArtigo.data : savedArtigo;

  const defaultModel = useMemo(() => {
    const cand = savedArtigo?.params?.model ?? research.settings.reasoningModel ?? MODELO_RACIOCINIO;
    return (MODELOS as readonly string[]).includes(cand) ? cand : MODELO_RACIOCINIO;
  }, [savedArtigo?.params?.model, research.settings.reasoningModel]);

  const defaultEffort = useMemo<EffortOption>(() => {
    const cand = savedArtigo?.params?.effort ?? research.settings.dossieEffort ?? "medium";
    return cand === "low" || cand === "medium" || cand === "high" ? cand : "medium";
  }, [savedArtigo?.params?.effort, research.settings.dossieEffort]);

  const [model, setModel] = useState<string>(defaultModel);
  const [effort, setEffort] = useState<EffortOption>(defaultEffort);
  const [extensao, setExtensao] = useState<ArtigoExtensao>(savedArtigo?.params?.extensao ?? "padrao");
  const [enfoque, setEnfoque] = useState<ArtigoEnfoque>(savedArtigo?.params?.enfoque ?? "teatico");
  const [especialidade, setEspecialidade] = useState<string>(savedArtigo?.params?.especialidade ?? "");
  const [direcionamento, setDirecionamento] = useState<string>(savedArtigo?.params?.direcionamento ?? "");
  const [citacaoWord, setCitacaoWord] = useState<ArtigoCitacaoWord>(savedArtigo?.params?.citacaoWord ?? "bibliografico");

  const [citeMode, setCiteMode] = useState<CiteDisplayMode>("trechos");
  const [studioOpen, setStudioOpen] = useState<boolean>(!savedArtigo);
  const [busy, setBusy] = useState<boolean>(false);
  const [runLog, setRunLog] = useState<ArtigoRunLog | null>(null);
  const [openingWord, setOpeningWord] = useState<boolean>(false);
  const [wordMsg, setWordMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const addCitations = useAddCitations();

  const especialidadesOpcoes = useMemo(
    () => extrairEspecialidadesIniciais(research, artigo),
    [research, artigo],
  );
  const insumos = useMemo(() => contarInsumosPesquisa(research), [research]);
  const numerada = useMemo(() => coletarBibliografiaNumerada(artigo), [artigo]);
  const wordStyle: ArtigoCitacaoWord = citeMode === "numerado" ? "numerado" : citeMode === "bibliografico" ? "bibliografico" : citacaoWord;

  const gerar = async (regenerar: boolean) => {
    setBusy(true);
    setError(null);
    setWordMsg(null);
    setStudioOpen(false);
    setRunLog(createInitialArtigoLog());
    try {
      const resp = await api.gerarArtigoStream(
        research.id,
        {
          model,
          effort,
          extensao,
          enfoque,
          especialidade,
          direcionamento: direcionamento.trim(),
          citacaoWord,
          regenerar,
        },
        (ev) => setRunLog((cur) => (cur ? applyArtigoStreamEvent(cur, ev) : cur)),
      );
      if (resp.citations?.length) addCitations?.(resp.citations);
      setLocalArtigo({ rid: research.id, data: resp.artigo });
      void onSaved?.(research.id).catch(() => undefined);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setRunLog((cur) => (cur ? applyArtigoStreamEvent(cur, { type: "error", message: msg }) : cur));
      setStudioOpen(true);
    } finally {
      setBusy(false);
    }
  };

  const abrirNoWord = async () => {
    setOpeningWord(true);
    setWordMsg(null);
    setError(null);
    try {
      const r = await api.openArtigoWord(research.id, wordStyle);
      setWordMsg(
        r.docxStale
          ? "O arquivo já estava aberto no Word (feche-o para atualizar na próxima abertura)."
          : `Artigo aberto no Microsoft Word (${wordStyle === "numerado" ? "referências numeradas" : "citações por obra"}).`,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setOpeningWord(false);
    }
  };

  const renderTexto = (texto: string) => {
    if (!artigo) return texto;
    if (citeMode === "bibliografico") return substituirCitacoesBibliografia(texto, artigo.citacoesBibliografia);
    if (citeMode === "numerado") return substituirCitacoesNumeradas(texto, artigo.citacoesBibliografia, numerada.numByRotulo);
    return texto;
  };

  const usd = (v: number) =>
    v.toLocaleString("pt-BR", {
      style: "currency",
      currency: "USD",
      minimumFractionDigits: v < 1 ? 4 : 2,
    });

  const extHint = EXTENSAO_OPTIONS.find((o) => o.value === extensao)?.hint ?? "";
  const scale = typo?.fontScale ?? 1;
  const lh = typo?.lineHeight ?? 1.65;

  return (
    <div className="space-y-6">
      {/* Estúdio Editorial: parâmetros de modelo, esforço e estrutura do artigo */}
      <section
        style={toneVars("indigo")}
        className="card-3d card-glow relative overflow-hidden rounded-2xl border border-line bg-surface"
      >
        <div
          aria-hidden
          className="h-1 w-full"
          style={{
            background:
              "linear-gradient(90deg, var(--tone-indigo-fg) 0%, var(--tone-sage-fg) 52%, var(--tone-rose-fg) 100%)",
          }}
        />
        <header
          role="button"
          tabIndex={0}
          onClick={() => !busy && setStudioOpen((o) => !o)}
          onKeyDown={(e) => {
            if (!busy && (e.key === "Enter" || e.key === " ")) {
              e.preventDefault();
              setStudioOpen((o) => !o);
            }
          }}
          className="flex cursor-pointer flex-wrap items-center justify-between gap-3 px-5 py-3.5"
        >
          <div className="flex items-center gap-2.5">
            <span className="grid size-8 place-items-center rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]">
              <SlidersHorizontal size={15} />
            </span>
            <div>
              <h3 className="text-[13px] font-semibold tracking-wide text-[var(--tone)] uppercase">
                Parâmetros da Redação Conscienciológica
              </h3>
              <p className="text-[12px] text-muted">
                {studioOpen
                  ? "Ajuste modelo, esforço e recorte editorial antes de compilar os resultados da pesquisa"
                  : `${model} · esforço ${{ low: "baixo", medium: "médio", high: "alto" }[effort]} · ${EXTENSAO_OPTIONS.find((x) => x.value === extensao)?.label ?? extensao} · clique para ajustar ou regenerar`}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Pill tone="olive">{insumos.canonCount} trechos na canônica</Pill>
            {insumos.blocosCount > 0 && <Pill tone="lav">{insumos.blocosCount} blocos conferidos</Pill>}
            {insumos.taxCount > 0 && <Pill tone="teal">{insumos.taxCount} grupos taxonômicos</Pill>}
            {insumos.isBinomio && <Pill tone="rose">Binômio: {insumos.parts.join(" × ")}</Pill>}
          </div>
        </header>

        {studioOpen && (
          <div className="space-y-5 border-t border-line/70 px-5 pt-4 pb-5">
            {/* Linha 1: Modelo, Esforço e Extensão */}
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="space-y-1.5">
                <div className="flex items-center gap-1 text-[12px] font-medium text-ink-soft">
                  <span>Modelo da LLM</span>
                  <InfoTip label="Sobre os modelos">
                    O modelo planeja as seções/epígrafes e redige a prosa conscienciológica. A conferência de
                    sustentação nos trechos usa sempre a Decisions API calibrada.
                  </InfoTip>
                </div>
                <Segmented
                  full
                  value={model}
                  onChange={setModel}
                  options={MODELOS.map((m) => ({
                    value: m,
                    label: m.replace(/^gpt-/, ""),
                  }))}
                />
                <p className="text-[11px] text-muted">Selecionado: <span className="font-medium text-ink">{model}</span></p>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center gap-1 text-[12px] font-medium text-ink-soft">
                  <span>Esforço de raciocínio</span>
                  <InfoTip label="Sobre o esforço">
                    Controla a profundidade de planejamento argumentativo e encadeamento conceitual na etapa de
                    redação do artigo.
                  </InfoTip>
                </div>
                <Segmented full value={effort} onChange={setEffort} options={EFFORT_OPTIONS} />
                <p className="text-[11px] text-muted">
                  {effort === "high"
                    ? "Máxima coesão conceitual (leva mais segundos)"
                    : effort === "medium"
                      ? "Equilíbrio ideal entre fluidez, rigor e velocidade"
                      : "Redação rápida e direta"}
                </p>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center gap-1 text-[12px] font-medium text-ink-soft">
                  <span>Extensão do artigo</span>
                </div>
                <Segmented
                  full
                  value={extensao}
                  onChange={setExtensao}
                  options={EXTENSAO_OPTIONS.map(({ value, label }) => ({ value, label }))}
                />
                <p className="text-[11px] text-muted">{extHint}</p>
              </div>
            </div>

            {/* Linha 2: Enfoque editorial */}
            <div className="space-y-1.5">
              <div className="text-[12px] font-medium text-ink-soft">Enfoque editorial</div>
              <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
                {ENFOQUE_CARDS.map((card) => {
                  const Icon = card.icon;
                  const active = enfoque === card.value;
                  return (
                    <button
                      key={card.value}
                      type="button"
                      disabled={busy}
                      onClick={() => setEnfoque(card.value)}
                      style={toneVars(card.tone)}
                      className={cx(
                        "flex flex-col items-start gap-1 rounded-xl border p-3 text-left transition-all",
                        active
                          ? "border-[var(--tone)] bg-[var(--tone-bg)] shadow-xs ring-1 ring-[var(--tone)]/25"
                          : "border-line bg-paper/60 hover:border-[var(--tone-bd)] hover:bg-surface",
                      )}
                    >
                      <span className="flex items-center gap-1.5 text-[12.5px] font-semibold text-[var(--tone)]">
                        <Icon size={13} />
                        {card.label}
                      </span>
                      <span className="text-[11.5px] leading-snug text-muted">{card.desc}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Linha 3: Especialidade, Referências no Word e Direcionamento opcional */}
            <div className="grid gap-4 md:grid-cols-2">
              <label className="space-y-1">
                <span className="block text-[12px] font-medium text-ink-soft">
                  Especialidade conscienciológica
                </span>
                <select
                  value={especialidade}
                  disabled={busy}
                  onChange={(e) => setEspecialidade(e.target.value)}
                  className="w-full rounded-xl border border-line bg-paper px-3 py-2 text-[13px] text-ink outline-none transition-colors focus:border-[var(--tone)]"
                >
                  <option value="">Automática (escolhida pelos resultados)</option>
                  {especialidadesOpcoes.map((sp) => (
                    <option key={sp} value={sp}>
                      {sp}
                    </option>
                  ))}
                </select>
              </label>

              <div className="space-y-1.5">
                <span className="block text-[12px] font-medium text-ink-soft">
                  Referências no Word (.docx)
                </span>
                <Segmented
                  full
                  value={citacaoWord}
                  onChange={(v) => {
                    setCitacaoWord(v);
                    if (citeMode !== "trechos") setCiteMode(v);
                  }}
                  options={CITACAO_WORD_OPTIONS}
                />
                <p className="text-[11px] text-muted">
                  {citacaoWord === "numerado"
                    ? "Números [1], [2] no texto + relação numerada da Bibliografia ao final."
                    : "Citações (Livro, capítulo, seção, página) no texto + Referências do Corpus."}
                </p>
              </div>
            </div>

            <label className="block space-y-1">
              <span className="block text-[12px] font-medium text-ink-soft">
                Direcionamento autoral <span className="font-normal text-muted">(opcional)</span>
              </span>
              <input
                type="text"
                maxLength={240}
                value={direcionamento}
                disabled={busy}
                onChange={(e) => setDirecionamento(e.target.value)}
                placeholder="Ex.: destacar critérios de autopesquisa, repercussões mentalsomáticas ou relação com a tenepes…"
                className="w-full rounded-xl border border-line bg-paper px-3.5 py-2 text-[13px] text-ink placeholder:text-muted/65 outline-none transition-colors focus:border-[var(--tone)]"
              />
            </label>

            {/* Botão de geração + status */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line/60 pt-3.5">
              <p className="text-[12px] text-muted">
                Padrão formal: abertura com <b className="text-ink-soft">Definologia.</b>, seções temáticas e todo
                parágrafo iniciado por <b className="text-ink-soft">Palavra-síntese.</b> conferida na base canônica.
              </p>

              <div className="flex items-center gap-2.5">
                {artigo && !busy && (
                  <button
                    type="button"
                    onClick={() => setStudioOpen(false)}
                    className="rounded-xl px-3 py-2 text-xs font-medium text-muted hover:bg-line/50 hover:text-ink"
                  >
                    Fechar ajustes
                  </button>
                )}
                <button
                  type="button"
                  disabled={busy || insumos.canonCount < 3}
                  onClick={() => void gerar(Boolean(artigo))}
                  className="inline-flex items-center gap-2 rounded-xl bg-[var(--tone-indigo-fg)] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition hover:brightness-110 disabled:opacity-50"
                >
                  {busy ? (
                    <>
                      <Loader2 size={15} className="animate-spin" />
                      Compilando, redigindo e conferindo…
                    </>
                  ) : artigo ? (
                    <>
                      <RotateCcw size={15} />
                      Regenerar artigo
                    </>
                  ) : (
                    <>
                      <Sparkles size={15} />
                      Compilar e redigir artigo
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        )}
      </section>

      {error && (
        <div className="flex items-start gap-2.5 rounded-2xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-4 py-3 text-sm text-[var(--tone-rose-fg)]">
          <TriangleAlert size={16} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {runLog && (
        <ArtigoLogPanel
          key={runLog.startedAt}
          log={runLog}
          defaultExpanded={runLog.status !== "done"}
        />
      )}

      {insumos.canonCount < 3 && !artigo && (
        <ToneCard tone="amber" fixedTone title="Base insuficiente para artigo" icon={<TriangleAlert size={14} />}>
          <p className="text-sm text-muted">
            Esta pesquisa reuniu menos de 3 trechos na base canônica. Amplie as obras selecionadas nos Ajustes e
            refaça a pesquisa para habilitar a redação do artigo.
          </p>
        </ToneCard>
      )}

      {/* Barra de leitura e exportação Word + Folha Editorial do Artigo */}
      {artigo && (
        <motion.div
          key={artigo.stats.geradoEm}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28 }}
          className="space-y-4"
        >
          {/* Barra de ações: modo de citação na tela e exportação exclusiva .docx */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-surface/90 px-4 py-2.5 shadow-xs">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="text-[12px] font-medium text-muted">Citações:</span>
              <PillTabs
                small
                label="Formato das citações"
                value={citeMode}
                onChange={(m) => {
                  setCiteMode(m);
                  if (m === "bibliografico" || m === "numerado") setCitacaoWord(m);
                }}
                className="bg-paper text-xs"
                options={[
                  { value: "trechos", label: "Auditoria [T#]", icon: Quote },
                  { value: "bibliografico", label: "Por obra (Livro, cap., pág.)", icon: BookOpen },
                  { value: "numerado", label: "Numerado [1] + Bibliografia", icon: Hash },
                ]}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {!studioOpen && (
                <button
                  type="button"
                  onClick={() => setStudioOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-paper px-3 py-1.5 text-xs font-medium text-ink-soft transition hover:bg-line/50 hover:text-ink"
                >
                  <FilePenLine size={13} />
                  Ajustar / Regenerar
                </button>
              )}
              <button
                type="button"
                disabled={openingWord || busy}
                onClick={() => void abrirNoWord()}
                title={`Abrir no Word (${wordStyle === "numerado" ? "referências numeradas [1]" : "citações por obra"})`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink transition hover:bg-paper disabled:opacity-50"
              >
                {openingWord ? <Loader2 size={13} className="animate-spin" /> : <ExternalLink size={13} />}
                Abrir no Word
              </button>
              <a
                href={api.artigoDocxUrl(research.id, wordStyle)}
                title={`Baixar .docx (${wordStyle === "numerado" ? "referências numeradas [1] + Bibliografia" : "citações por obra"})`}
                className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:brightness-105"
              >
                <Download size={13} />
                Baixar .docx ({wordStyle === "numerado" ? "[1]" : "Obra"})
              </a>
            </div>
          </div>

          {wordMsg && (
            <p className="flex items-center gap-1.5 px-1 text-xs text-[var(--tone-sage-fg)]">
              <CheckCircle2 size={13} />
              {wordMsg}
            </p>
          )}

          {/* Folha Editorial do Artigo */}
          <article className="card-3d relative overflow-hidden rounded-3xl border border-line bg-surface px-6 py-8 sm:px-11 sm:py-10">
            <div
              aria-hidden
              className="absolute inset-x-0 top-0 h-1"
              style={{
                background:
                  "linear-gradient(90deg, var(--canon-def) 0%, var(--tone-sage-fg) 50%, var(--tone-rose-fg) 100%)",
              }}
            />

            {/* Cabeçalho do Artigo: Título + Especialidade */}
            <header className="border-b-2 border-[var(--tone-rose-bd)] pb-6">
              <div className="mb-2.5 flex flex-wrap items-center gap-2">
                <Pill tone="rose" className="px-2.5 py-0.5 text-[11.5px] tracking-wide italic">
                  {artigo.especialidade}
                </Pill>
                {artigo.binomio && <Pill tone="lav">Estudo de Binômio / Relação</Pill>}
                <Pill
                  tone={
                    artigo.estadoConferencia === "conferido"
                      ? "sage"
                      : artigo.estadoConferencia === "parcial"
                        ? "amber"
                        : "rose"
                  }
                >
                  <ShieldCheck size={11} />
                  {artigo.estadoConferencia === "conferido"
                    ? "Prosa conferida no corpus"
                    : artigo.estadoConferencia === "parcial"
                      ? "Conferida com nuances"
                      : "Conferência indisponível"}
                </Pill>
              </div>

              <h1 className="font-serif text-[1.95rem] leading-tight font-semibold tracking-tight text-[var(--canon-def)] sm:text-[2.3rem]">
                {artigo.titulo}
              </h1>

              <div className="mt-3 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-muted tabular-nums">
                <span>{artigo.stats.secoes} seções</span>
                <span>•</span>
                <span>{artigo.stats.paragrafos} parágrafos</span>
                <span>•</span>
                <span>{artigo.stats.palavras.toLocaleString("pt-BR")} palavras</span>
                <span>•</span>
                <span>
                  {artigo.stats.trechosCitados} trechos citados em {artigo.stats.obrasCitadas}{" "}
                  {artigo.stats.obrasCitadas === 1 ? "obra" : "obras"}
                </span>
                <span>•</span>
                <span>
                  {artigo.params.model} ({EFFORT_OPTIONS.find((e) => e.value === artigo.params.effort)?.label.toLowerCase() ?? artigo.params.effort})
                </span>
                {artigo.stats.custoUsd > 0 && (
                  <>
                    <span>•</span>
                    <span>{usd(artigo.stats.custoUsd)}</span>
                  </>
                )}
              </div>
            </header>

            {/* Corpo do Artigo */}
            <div
              style={{ fontSize: `${scale}rem`, lineHeight: lh }}
              className="mt-7 space-y-8 text-ink"
            >
              {/* 1º Parágrafo: Definologia (destaque lateral verde-escuro) */}
              <div
                style={toneVars("sage")}
                className="rounded-r-2xl border-l-[3.5px] border-[var(--tone-sage-fg)] bg-[var(--tone-sage-bg)]/55 px-5 py-4"
              >
                <Markdown
                  onResearch={onResearch}
                  className="text-justify [&_p]:m-0 [&_strong:first-child]:text-[var(--tone-sage-fg)]"
                >
                  {`**Definologia.** ${renderTexto(artigo.definologia.texto)}`}
                </Markdown>
              </div>

              {/* Seções Temáticas Numeradas */}
              {artigo.secoes.map((sec, sIdx) => (
                <section key={`${sIdx}-${sec.subtitulo}`} className="space-y-4">
                  <h2 className="flex items-baseline gap-2 border-b border-[var(--tone-indigo-bd)]/70 pb-1.5 font-serif text-[1.32rem] leading-snug font-semibold text-[var(--canon-def)]">
                    <span className="font-serif text-[1.18rem] font-bold text-[var(--tone-rose-fg)] tabular-nums">
                      {sIdx + 1}.
                    </span>
                    <span>{sec.subtitulo}</span>
                  </h2>

                  <div className="space-y-3.5">
                    {sec.paragrafos.map((par, pIdx) => (
                      <div key={`${sIdx}-${pIdx}-${par.epigrafe}`}>
                        <Markdown
                          onResearch={onResearch}
                          className="text-justify [&_p]:m-0 [&_strong:first-child]:text-[var(--tone-sage-fg)]"
                        >
                          {`**${par.epigrafe.replace(/\.+$/, "")}.** ${renderTexto(par.texto)}`}
                        </Markdown>
                      </div>
                    ))}
                  </div>
                </section>
              ))}

              {/* Bibliografia Numerada OU Referências do Corpus */}
              {citeMode === "numerado" && numerada.entries.length > 0 ? (
                <footer className="border-t border-line pt-6">
                  <h2 className="mb-3 border-b border-[var(--tone-rose-bd)]/70 pb-1.5 font-serif text-[1.18rem] font-semibold text-[var(--tone-rose-fg)]">
                    Bibliografia
                  </h2>
                  <ol className="space-y-2 text-[0.92em] leading-relaxed text-ink-soft">
                    {numerada.entries.map(({ seq, info }) => {
                      const resto = [info.capitulo, info.secao, info.pagina].filter(Boolean).join(", ");
                      return (
                        <li key={seq} className="flex items-baseline gap-2.5">
                          <span className="w-6 shrink-0 text-right font-semibold text-[var(--canon-def)] tabular-nums">
                            {seq}.
                          </span>
                          <span>
                            {info.obra ? (
                              <>
                                <em className="text-ink">{info.obra}</em>
                                {resto ? `, ${resto}.` : "."}
                              </>
                            ) : (
                              `${info.rotulo}.`
                            )}
                          </span>
                        </li>
                      );
                    })}
                  </ol>
                </footer>
              ) : (
                artigo.referencias.length > 0 && (
                  <footer className="border-t border-line pt-6">
                    <h2 className="mb-3 border-b border-[var(--tone-rose-bd)]/70 pb-1.5 font-serif text-[1.18rem] font-semibold text-[var(--tone-rose-fg)]">
                      Referências do Corpus
                    </h2>
                    <ul className="space-y-2 text-[0.92em] leading-relaxed text-ink-soft">
                      {artigo.referencias.map((ref, idx) => (
                        <li key={idx} className="flex items-start gap-2.5">
                          <span className="mt-0.5 shrink-0 text-xs font-bold text-[var(--canon-def)]">▪</span>
                          <Markdown className="[&_p]:m-0">{ref}</Markdown>
                        </li>
                      ))}
                    </ul>
                  </footer>
                )
              )}
            </div>
          </article>

          {/* Avisos discretos de nuances da conferência (sem poluir a prosa) */}
          {artigo.avisosConferencia.length > 0 && (
            <details
              style={toneVars("amber")}
              className="group rounded-2xl border border-[var(--tone-bd)] bg-[var(--tone-bg)]/55 px-4 py-3 text-xs"
            >
              <summary className="flex cursor-pointer list-none items-center justify-between gap-2 font-medium text-[var(--tone)] [&::-webkit-details-marker]:hidden">
                <span className="flex items-center gap-2">
                  <ShieldCheck size={14} />
                  Notas de auditoria da conferência ({artigo.avisosConferencia.length}{" "}
                  {artigo.avisosConferencia.length === 1 ? "frase preservada com nuance" : "frases preservadas com nuance"})
                </span>
                <span className="text-[11px] text-muted group-open:hidden">ver detalhes</span>
              </summary>
              <ul className="mt-2.5 space-y-1.5 border-t border-[var(--tone-bd)]/60 pt-2.5 text-ink-soft">
                {artigo.avisosConferencia.map((av, idx) => (
                  <li key={idx} className="leading-snug">
                    <span className="font-semibold text-ink">{av.epigrafe}.</span>{" "}
                    <span className="text-muted">({av.secao} · apoio {av.status})</span> — «{av.trecho}»{" "}
                    {av.citacoes.length > 0 && (
                      <span className="font-medium text-[var(--tone)]">[{av.citacoes.join(", ")}]</span>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </motion.div>
      )}
    </div>
  );
}
