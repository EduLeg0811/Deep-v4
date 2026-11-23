/** ADR 0004/0005: o componente genérico que monta qualquer card de conteúdo a partir dos blocos em JSON
 *  (`result.blocos`), e a aba Compreensão, que mostra o arranjo declarado no backend (`GET /api/arranjos`). */
import { Blocks } from "lucide-react";
import { motion } from "motion/react";
import { type ReactNode, useState } from "react";
import { api } from "../lib/api";
import { useAddCitations } from "../lib/citations";
import { InlineCorpus } from "../lib/text";
import { dimensoes } from "../lib/dimensoes";
import type { Arranjos, Bloco, BlocoItem, CardReceita, CardSintese } from "../lib/types";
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

/** Um item: o título e a frase; o rótulo (quando o bloco o pede), alinhado à margem direita para não cortar a leitura. */
function ItemRow({ it, onResearch }: { it: BlocoItem; onResearch?: (t: string) => void }) {
  const tipo = TIPO_LABEL[it.tipo];
  const rot = it.rotulo && !same(it.rotulo, it.titulo) && it.rotulo.trim().toLowerCase() !== EXTERNO ? it.rotulo.trim() : "";
  return (
    <li className="flex items-baseline gap-2">
      <span aria-hidden className="text-muted">•</span>
      <span className="prose-cons min-w-0 flex-1">
        <strong className="font-semibold text-ink">{capFirst(it.titulo)}</strong>
        {tipo && <span className="ml-1.5 text-[10.5px] tracking-wide text-muted uppercase">{tipo}</span>}
        {it.fronteira && (  // fase 7: a conferência de fronteira o vê como de outro bloco
          <span className="ml-1.5 text-[10.5px] text-muted italic" title={`A conferência o vê como do bloco «${it.fronteira}».`}>fronteira?</span>
        )}
        {it.sustentacao === "indisponivel" && (
          <span className="ml-1.5 text-[10.5px] text-muted italic" title="A verificação de sustentação deste item ficou indisponível.">apoio indisponível</span>
        )}
        {": "}
        <InlineCorpus text={it.texto} onResearch={onResearch} />
      </span>
      {rot && (
        <span className="ml-2 max-w-[11rem] shrink-0 truncate rounded-full border border-[var(--tone-bd)] px-1.5 text-right text-[10.5px] text-[var(--tone)]"
          title={rot}>{capFirst(rot)}</span>
      )}
    </li>
  );
}

const GROUP_TITLE: Record<string, string> = { [EXTERNO]: "Áreas externas" };

/** Um bloco como subseção do card: o nome, a definição nuclear (se houver e o card não tiver síntese), os itens. */
export function BlocoSection({ bloco, nome, withSintese, onResearch, bare }: {
  bloco: Bloco; nome: string; withSintese: boolean; onResearch?: (t: string) => void;
  /** 1.6.009: o bloco é o próprio card (o nome já está no título): sem o cabeçalho, só as marcas. */
  bare?: boolean;
}) {
  const isDefinologia = bloco.bloco === "definologia";
  const nucleares = isDefinologia
    ? bloco.itens.filter((it) => it.enquadramento !== "complementar" && !it.fronteira)
    : bloco.itens;
  const complementares = isDefinologia
    ? bloco.itens.filter((it) => it.enquadramento === "complementar" || !!it.fronteira)
    : [];
  const groups = groupItems(nucleares);
  const faltam = bloco.meta?.conferenciaIncompleta;
  if (bloco.markdown?.trim()) {  // fase 6d: língua e apoio (sem itens nem citações), o texto do card de hoje
    return (
      <section>
        {!bare && <h4 className="mb-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{nome}</h4>}
        <Markdown>{bloco.markdown}</Markdown>
      </section>
    );
  }
  return (
    <section>
      <h4 className={cx("mb-1.5 flex items-baseline gap-2 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase",
        bare && !(bloco.fraca || bloco.meta?.refeito || bloco.meta?.reprovado || faltam?.length) && "hidden")}>
        {!bare && nome}
        {bloco.fraca && <span className="font-normal tracking-normal text-muted normal-case" title={`${bloco.base.length} trechos na base`}>base fraca</span>}
        {bloco.meta?.refeito && <span className="font-normal tracking-normal text-muted normal-case" title="Reprovado no portão da conferência e refeito uma vez.">refeito</span>}
        {bloco.meta?.reprovado && <span className="font-normal tracking-normal text-muted normal-case" title={`Nota ${bloco.meta.portao ?? "?"} de 4 no portão da conferência.`}>reprovado na conferência</span>}
        {!!faltam?.length && <span className="font-normal tracking-normal text-muted normal-case">conferência incompleta ({faltam.join(", ")})</span>}
      </h4>
      {withSintese && bloco.sintese && <p className="prose-cons mb-2"><InlineCorpus text={bloco.sintese} onResearch={onResearch} /></p>}
      <div className="space-y-2.5">
        {groups.map((g) => (
          <div key={g.rotulo || "_"}>
            {GROUP_TITLE[g.rotulo] && <p className="mb-1 text-[11.5px] font-medium text-ink-soft">{GROUP_TITLE[g.rotulo]}</p>}
            <ul className="space-y-1.5">
              {g.itens.map((it, i) => <ItemRow key={i} it={it} onResearch={onResearch} />)}
            </ul>
          </div>
        ))}
        {complementares.length > 0 && (
          <div className="pt-1">
            <p className="mb-1 text-[11.5px] font-medium text-ink-soft">Aspectos complementares</p>
            <ul className="space-y-1.5">
              {complementares.map((it, i) => <ItemRow key={`comp-${i}`} it={it} onResearch={onResearch} />)}
            </ul>
          </div>
        )}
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
export function BlocosView({ blocos, sinteses, onResearch, running, gerar, card, onSaved }: {
  blocos?: Record<string, Bloco>; sinteses?: Record<string, CardSintese>; onResearch?: (t: string) => void; running?: boolean;
  gerar?: { researchId: string; term: string };
  onSaved?: (id: string) => Promise<void>;
  /** 1.6.009: só este card-receita, com um card por bloco (a aba dele). */
  card?: string;
}) {
  const { data, error } = useFetch<Arranjos>("arranjos", api.arranjos);
  const [extra, setExtra] = useState<{ key: string; blocos: Record<string, Bloco>; sinteses: Record<string, CardSintese> } | null>(null);
  const [busy, setBusy] = useState(false);
  const addCitations = useAddCitations();  // 1.6.013: os trechos que os blocos gerados agora citam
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
      .then(async (r) => {
        addCitations?.(r.citations ?? []);
        setExtra({ key, blocos: r.blocos, sinteses: r.sinteses });
        if (onSaved) {
          await onSaved(gerar.researchId).then(() => setExtra(null)).catch(() => undefined);
        }
      })
      .catch((e) => setFail(e instanceof Error ? e.message : String(e)))
      .finally(() => setBusy(false));
  } : undefined;
  return (
    <>
      {fail && <p className="mb-2 text-sm text-muted">Não foi possível gerar: {fail}</p>}
      {card ? (
        <BlocosDoCard decl={data} card={card} blocos={mine?.blocos ?? blocos} sinteses={mine?.sinteses ?? sinteses}
          onResearch={onResearch} onGerar={onGerar} busy={busy} />
      ) : (
        <BlocosArranjo decl={data} blocos={mine?.blocos ?? blocos} sinteses={mine?.sinteses ?? sinteses}
          onResearch={onResearch} onGerar={onGerar} busy={busy} />
      )}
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

/** 1.6.009: a aba de um card-receita: a síntese do card (se ele a pede) e um card por bloco, na ordem da receita; o
 *  bloco vazio fica como card recolhido, com o motivo e, quando dá, o botão «Gerar». */
export function BlocosDoCard({ decl, card, blocos, sinteses, onResearch, onGerar, busy }: {
  decl: Arranjos; card: string; blocos: Record<string, Bloco>; sinteses?: Record<string, CardSintese>;
  onResearch?: (t: string) => void; onGerar?: (ids: string[]) => void; busy?: boolean;
}) {
  const c = decl.cards.find((x) => x.id === card);
  if (!c) return <p className="text-sm text-muted">Card fora da declaração: {card}.</p>;
  const nome = (b: string) => decl.blocos[b]?.nome ?? blocos[b]?.nome ?? b;
  const sint = sinteses?.[c.id]?.texto?.trim();
  const vazios = c.blocos.filter((b) => !cheio(blocos[b]));
  const geraveis = vazios.filter((b) => motivoVazio(blocos[b]).gera);
  const btn = (ids: string[], label: string) => onGerar && ids.length > 0 && (
    <button type="button" disabled={busy} onClick={() => onGerar(ids)}
      className="ml-1.5 rounded-full border border-[var(--tone-bd)] px-2 py-px text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-50">
      {busy ? "Gerando…" : label}
    </button>
  );
  return (
    <ResultsLayout>
      {sint && (
        <ToneCard tone="lav" icon={<Blocks size={14} />} title={`${c.titulo}: síntese`}>
          <p className="prose-cons"><InlineCorpus text={sint} onResearch={onResearch} /></p>
        </ToneCard>
      )}
      {c.blocos.map((b, i) => {
        const bl = blocos[b];
        const full = cheio(bl);
        const m = motivoVazio(bl);
        return (
          <motion.div key={b} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
            <ToneCard tone="lav" icon={<Blocks size={14} />} title={nome(b)} collapsible={!full && !m.gera} defaultOpen={full || m.gera}
              aside={!full ? <span className="text-[11px] text-muted">vazio</span> : null} className="h-full">
              {full ? <BlocoSection bloco={bl!} nome={nome(b)} withSintese onResearch={onResearch} bare /> : (
                <p className="text-sm text-muted">Sem conteúdo: {m.texto}.{m.gera && btn([b], "Gerar")}</p>
              )}
            </ToneCard>
          </motion.div>
        );
      })}
      {geraveis.length > 1 && <p className="px-1 text-[11.5px] text-muted">{btn(geraveis, "Gerar todos os vazios")}</p>}
    </ResultsLayout>
  );
}

/** 1.6.011: a aba Dimensões, um card por eixo (`lib/dimensoes.ts`); cada item com o bloco de onde veio à direita. */
export function DimensoesView({ blocos, onResearch }: { blocos?: Record<string, Bloco>; onResearch?: (t: string) => void }) {
  const dims = dimensoes(blocos);
  if (!dims.length) {
    return <p className="px-1 text-sm text-muted">Sem item rotulado nos blocos Atributologia, Criteriologia, Efeitologia e Holossomatologia desta pesquisa.</p>;
  }
  return (
    <ResultsLayout>
      {dims.map((d, i) => (
        <motion.div key={d.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
          <ToneCard tone="lav" icon={<Blocks size={14} />} title={d.titulo} className="h-full"
            aside={<span className="text-[11px] text-muted tabular-nums">{d.itens.length}</span>}>
            <ul className="space-y-1.5">
              {d.itens.map(({ bloco, item }, k) => (
                <ItemRow key={k} it={{ ...item, rotulo: blocos?.[bloco]?.nome || bloco }} onResearch={onResearch} />
              ))}
            </ul>
          </ToneCard>
        </motion.div>
      ))}
    </ResultsLayout>
  );
}

/** Quantos blocos de um card-receita têm conteúdo (o número da aba dele). */
export function cardCount(decl: Arranjos | undefined, card: string, blocos?: Record<string, Bloco>): number | undefined {
  const c = decl?.cards.find((x) => x.id === card);
  return c && blocos ? c.blocos.filter((b) => cheio(blocos[b])).length || undefined : undefined;
}

/** 1.6.005: a relação «A e B» em blocos (o mesmo formato da Compreensão): um card por bloco, e as tabelas no fim. */
export function RelacaoView({ blocos, extra, onResearch }: {
  blocos: Record<string, Bloco>; extra?: ReactNode; onResearch?: (t: string) => void;
}) {
  const list = Object.entries(blocos).filter(([, b]) => b.itens?.length);
  return (
    <ResultsLayout>
      {list.map(([id, b]) => (
        <ToneCard key={id} tone="lav" title={b.nome} icon={<Blocks size={14} />} audit={`relacao:${b.nome}`}>
          <ul className="space-y-1.5">
            {b.itens.map((it, i) => <ItemRow key={i} it={it} onResearch={onResearch} />)}
          </ul>
        </ToneCard>
      ))}
      {extra}
    </ResultsLayout>
  );
}

/** Quantos blocos da relação têm itens (o número da aba Compreensão na relação). */
export const relacaoCount = (blocos?: Record<string, Bloco>) => Object.values(blocos ?? {}).filter((b) => b.itens?.length).length;

/** Os trechos [T#] que a relação citou (a linha «Relação» da aba Canônica). */
export const relacaoCitadas = (blocos?: Record<string, Bloco>) =>
  [...new Set(Object.values(blocos ?? {}).flatMap((b) => b.itens.flatMap((it) => it.citacoes ?? [])))];
