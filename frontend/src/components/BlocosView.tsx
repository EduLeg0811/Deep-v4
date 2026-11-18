/** ADR 0004/0005: o componente genérico que monta qualquer card de conteúdo a partir dos blocos em JSON
 *  (`result.blocos`), e a aba Compreensão, que mostra o arranjo declarado no backend (`GET /api/arranjos`). As
 *  pesquisas anteriores à 1.6.000 (sem `result.blocos`) mostram o dossiê e os cards de antes (Results.tsx). */
import { Blocks } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { api } from "../lib/api";
import { InlineCorpus } from "../lib/text";
import type { Arranjos, Bloco, BlocoItem, CardReceita, CardSintese, ModuleResult, ResearchResult } from "../lib/types";
import { useFetch } from "../lib/useFetch";
import { capFirst } from "./results/modules";
import { ResultsLayout } from "./ViewMode";
import { cx, Markdown, ToneCard } from "./ui";

const TIPO_LABEL: Partial<Record<BlocoItem["tipo"], string>> = {
  definicao: "definição", orientacao: "orientação", interpretacao: "interpretação",
};
const EXTERNO = "externo";
// rótulos que agrupam os itens: poucos e repetidos (a Atributologia: exige, mobiliza, desenvolve, compromete)
const GROUP_MAX = 4;

const same = (a?: string, b?: string) => (a ?? "").trim().toLowerCase() === (b ?? "").trim().toLowerCase();

/** Os itens agrupados pelo rótulo quando ele classifica (poucos rótulos, cada um em mais de um item, ou o «externo»);
 *  senão, um grupo só (o rótulo vira marca no item). */
export function groupItems(itens: BlocoItem[]): { rotulo: string; itens: BlocoItem[] }[] {
  const labels = itens.map((i) => (same(i.rotulo, i.titulo) ? "" : (i.rotulo ?? "").trim().toLowerCase()));
  const distinct = [...new Set(labels.filter(Boolean))];
  const classifies = distinct.length > 0 && distinct.length <= GROUP_MAX && distinct.length < itens.length
    && distinct.every((l) => l === EXTERNO || labels.filter((x) => x === l).length > 1);
  if (!classifies && !distinct.includes(EXTERNO)) return [{ rotulo: "", itens }];
  const order = classifies ? ["", ...distinct] : ["", EXTERNO];
  const key = (l: string) => (classifies || l === EXTERNO ? l : "");
  return order.map((r) => ({ rotulo: r, itens: itens.filter((_, k) => key(labels[k]) === r) })).filter((g) => g.itens.length);
}

function ItemRow({ it, chip, onResearch }: { it: BlocoItem; chip: boolean; onResearch?: (t: string) => void }) {
  const tipo = TIPO_LABEL[it.tipo];
  const rot = chip && it.rotulo && !same(it.rotulo, it.titulo) ? it.rotulo : "";
  return (
    <li className="flex items-baseline gap-2">
      <span aria-hidden className="text-muted">•</span>
      <span className="prose-cons min-w-0 flex-1">
        <strong className="font-semibold text-ink">{capFirst(it.titulo)}</strong>
        {rot && <span className="ml-1.5 rounded-full border border-[var(--tone-bd)] px-1.5 text-[10.5px] text-[var(--tone)]">{rot}</span>}
        {tipo && <span className="ml-1.5 text-[10.5px] tracking-wide text-muted uppercase">{tipo}</span>}
        {it.fronteira && (  // fase 7: a conferência de fronteira o vê como de outro bloco
          <span className="ml-1.5 text-[10.5px] text-muted italic" title={`A conferência o vê como do bloco «${it.fronteira}».`}>fronteira?</span>
        )}
        {": "}
        <InlineCorpus text={it.texto} onResearch={onResearch} />
      </span>
    </li>
  );
}

const GROUP_TITLE: Record<string, string> = { [EXTERNO]: "Áreas externas" };

/** Um bloco como subseção do card: o nome, a definição nuclear (se houver e o card não tiver síntese), os itens. */
export function BlocoSection({ bloco, nome, withSintese, onResearch }: {
  bloco: Bloco; nome: string; withSintese: boolean; onResearch?: (t: string) => void;
}) {
  const groups = groupItems(bloco.itens);
  if (bloco.markdown?.trim()) {  // fase 6d: língua e apoio (sem itens nem citações), o texto do card de hoje
    return (
      <section>
        <h4 className="mb-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{nome}</h4>
        <Markdown>{bloco.markdown}</Markdown>
      </section>
    );
  }
  return (
    <section>
      <h4 className="mb-1.5 flex items-baseline gap-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">
        {nome}
        {bloco.fraca && <span className="font-normal tracking-normal text-muted normal-case" title={`${bloco.base.length} trechos na base`}>base fraca</span>}
        {bloco.meta?.refeito && <span className="font-normal tracking-normal text-muted normal-case" title="Reprovado no portão da conferência e refeito uma vez.">refeito</span>}
        {bloco.meta?.reprovado && <span className="font-normal tracking-normal text-muted normal-case" title={`Nota ${bloco.meta.portao ?? "?"} de 4 no portão da conferência.`}>reprovado na conferência</span>}
      </h4>
      {withSintese && bloco.sintese && <p className="prose-cons mb-2"><InlineCorpus text={bloco.sintese} onResearch={onResearch} /></p>}
      <div className="space-y-2.5">
        {groups.map((g) => (
          <div key={g.rotulo || "_"}>
            {g.rotulo && <p className="mb-1 text-[11.5px] font-medium text-ink-soft">{GROUP_TITLE[g.rotulo] ?? capFirst(g.rotulo)}</p>}
            <ul className="space-y-1.5">
              {g.itens.map((it, i) => <ItemRow key={i} it={it} chip={groups.length === 1} onResearch={onResearch} />)}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

/** Por que o bloco não tem item: sem base na ficha, reprovado na pertinência ou fora do plano desta pesquisa. */
export function motivoVazio(b?: Bloco): { texto: string; gera: boolean } {
  const v = b?.meta?.vazio;
  if (!b) return { texto: "não pedido nesta pesquisa", gera: true };
  if (v === "sem base") return { texto: "sem base", gera: false };
  if (v === "não pertinente") {
    const p = typeof b.meta?.pertinencia === "number" ? ` (${Math.round(b.meta.pertinencia * 100)}%)` : "";
    return { texto: `não pertinente${p}`, gera: true };
  }
  return { texto: "sem item", gera: false };
}

const cheio = (b?: Bloco) => !!(b && (b.itens.length || b.sintese || b.markdown?.trim()));

/** O card genérico: a síntese do card, cada bloco com item como subseção; os vazios, numa linha no fim, com o motivo
 *  e, quando dá, o botão «Gerar» (fase 6c: produção sob demanda). */
export function BlocoCard({ card, blocos, nomes, sintese, onResearch, onGerar, busy }: {
  card: CardReceita; blocos: Record<string, Bloco>; nomes: Record<string, { nome: string }>;
  sintese?: CardSintese; onResearch?: (t: string) => void;
  onGerar?: (ids: string[]) => void; busy?: boolean;
}) {
  const nome = (b: string) => nomes[b]?.nome ?? blocos[b]?.nome ?? b;
  const cheios = card.blocos.filter((b) => cheio(blocos[b]));
  const vazios = card.blocos.filter((b) => !cheios.includes(b));
  const geraveis = vazios.filter((b) => motivoVazio(blocos[b]).gera);
  const sint = sintese?.texto?.trim();
  const btn = (ids: string[], label: string) => onGerar && ids.length > 0 && (
    <button type="button" disabled={busy} onClick={() => onGerar(ids)}
      className="ml-1.5 rounded-full border border-[var(--tone-bd)] px-2 py-px text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-50">
      {busy ? "Gerando…" : label}
    </button>
  );
  return (
    <ToneCard tone="lav" icon={<Blocks size={14} />} title={card.titulo} collapsible={!cheios.length && !geraveis.length}
      defaultOpen={!!cheios.length || !!geraveis.length}
      aside={!cheios.length ? <span className="text-[11px] text-muted">vazio</span> : null} className="h-full">
      {sint && <p className="prose-cons mb-3"><InlineCorpus text={sint} onResearch={onResearch} /></p>}
      {!cheios.length ? (
        <p className="text-sm text-muted">
          Os blocos deste card ficaram vazios: {vazios.map((b) => `${nome(b)} (${motivoVazio(blocos[b]).texto})`).join("; ")}.
          {btn(geraveis, "Gerar este card")}
        </p>
      ) : (
        <div className={cx("space-y-4", sint && "border-t border-[var(--line)] pt-3")}>
          {cheios.map((b) => (
            <BlocoSection key={b} bloco={blocos[b]} nome={nome(b)} withSintese={!sint} onResearch={onResearch} />
          ))}
        </div>
      )}
      {cheios.length > 0 && vazios.length > 0 && (
        <div className="mt-3 space-y-1 border-t border-[var(--line)] pt-2 text-[11.5px] text-muted">
          {vazios.map((b) => {
            const m = motivoVazio(blocos[b]);
            return <p key={b}>{nome(b)}: {m.texto}.{m.gera && btn([b], "Gerar")}</p>;
          })}
        </div>
      )}
    </ToneCard>
  );
}

/** Os blocos do conceito escolhido: pelo nome; se a pesquisa tem um só conceito, o único que houver. */
export function blocosOf(all: Record<string, Record<string, Bloco>> | undefined, term?: string | null) {
  if (!all) return undefined;
  if (term && all[term]) return { term, blocos: all[term] };
  const keys = Object.keys(all);
  return keys.length === 1 ? { term: keys[0], blocos: all[keys[0]] } : undefined;
}

/** Quantos cards do arranjo têm item (o número da aba, sem esperar a declaração: todos os blocos com item). */
export function blocosCount(blocos?: Record<string, Bloco>): number {
  return blocos ? Object.values(blocos).filter(cheio).length : 0;
}

/** A aba Compreensão: o arranjo `compreensao_blocos`. `gerar`: a pesquisa (concluída, com a ficha guardada)
 *  e o conceito, para a produção sob demanda; o que volta fica por cima dos blocos da pesquisa até ela ser relida. */
export function BlocosView({ blocos, sinteses, onResearch, running, gerar }: {
  blocos?: Record<string, Bloco>; sinteses?: Record<string, CardSintese>; onResearch?: (t: string) => void; running?: boolean;
  gerar?: { researchId: string; term: string };
}) {
  const { data, error } = useFetch<Arranjos>("arranjos", api.arranjos);
  const [extra, setExtra] = useState<{ key: string; blocos: Record<string, Bloco>; sinteses: Record<string, CardSintese> } | null>(null);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);
  const key = gerar ? `${gerar.researchId}|${gerar.term}` : "";
  const mine = extra?.key === key ? extra : null;
  if (error) return <p className="text-sm text-muted">Declaração dos cards indisponível: {error}</p>;
  if (!data) return <p className="text-sm text-muted">Carregando…</p>;
  if (!blocos || !Object.keys(blocos).length) {
    return <p className="text-sm text-muted">{running ? "Os blocos chegam ao longo da pesquisa." : "Esta pesquisa não tem blocos."}</p>;
  }
  const onGerar = gerar && !running ? (ids: string[]) => {
    setBusy(true);
    setFail(null);
    api.gerarBlocos(gerar.researchId, gerar.term, ids)
      .then((r) => setExtra({ key, blocos: r.blocos, sinteses: r.sinteses }))
      .catch((e) => setFail(e instanceof Error ? e.message : String(e)))
      .finally(() => setBusy(false));
  } : undefined;
  return (
    <>
      {fail && <p className="mb-2 text-sm text-muted">Não foi possível gerar: {fail}</p>}
      <BlocosArranjo decl={data} blocos={mine?.blocos ?? blocos} sinteses={mine ? { ...sinteses, ...mine.sinteses } : sinteses}
        onResearch={onResearch} onGerar={onGerar} busy={busy} />
    </>
  );
}

export function BlocosArranjo({ decl, blocos, sinteses, onResearch, arranjo = "compreensao_blocos", onGerar, busy }: {
  decl: Arranjos; blocos: Record<string, Bloco>; sinteses?: Record<string, CardSintese>; onResearch?: (t: string) => void;
  arranjo?: string; onGerar?: (ids: string[]) => void; busy?: boolean;
}) {
  const ids = decl.arranjos.find((a) => a.id === arranjo)?.cards ?? [];
  const cards = ids.map((id) => decl.cards.find((c) => c.id === id)).filter((c): c is CardReceita => !!c);
  return (
    <ResultsLayout>
      {cards.map((c, i) => (
        <motion.div key={c.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
          <BlocoCard card={c} blocos={blocos} nomes={decl.blocos} sintese={sinteses?.[c.id]} onResearch={onResearch}
            onGerar={onGerar} busy={busy} />
        </motion.div>
      ))}
    </ResultsLayout>
  );
}

/** 1.6.000 (ADR 0005): o Mapa didático lê o resultado no formato de antes (o Dossiê em Markdown e as seções da
 *  Compreensão); aqui ele é montado dos blocos do conceito, sem chamada nova. Pesquisas antigas: o resultado fica igual. */
const MAPA_SECOES: Record<string, string> = {
  analogias_atributos: "atributologia", analogias_parafatos: "parafatologia", analogias_antagonicos: "antonimologia",
  analogias_campos: "campos", casuistica: "exemplologia", autopesquisa: "autopesquisa", desambiguacao: "desambiguacao",
};

function linhas(b?: Bloco): string {
  return (b?.itens ?? []).map((it) => `- **${it.titulo}:** ${it.texto}`).join("\n");
}

export function resultadoParaMapa(r: ResearchResult, blocos?: Record<string, Bloco>, sinteses?: Record<string, CardSintese>): ResearchResult {
  if (!blocos || r.dossie) return r;
  const nuclear = sinteses?.sintese?.texto || blocos.definologia?.sintese || "";
  const secoes: [string, string][] = [
    ["Definição nuclear", nuclear],
    ["Características", linhas(blocos.caracterologia)],
    ["Contextos", [linhas(blocos.paratecnologia), linhas(blocos.exemplologia)].filter(Boolean).join("\n")],
    ["Relações", linhas(blocos.relacoes)],
  ];
  const dossie = secoes.filter(([, t]) => t.trim()).map(([h, t]) => `### ${h}\n${t}`).join("\n\n");
  const modules = { ...r.modules };
  for (const [mod, bid] of Object.entries(MAPA_SECOES)) {
    const content = linhas(blocos[bid]);
    if (content && !modules[mod]) modules[mod] = { label: blocos[bid]?.nome ?? bid, content, error: null, ms: 0 } as ModuleResult;
  }
  return { ...r, dossie: dossie || undefined, modules };
}
