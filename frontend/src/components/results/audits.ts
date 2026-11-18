/** O verso de cada card dos resultados (lib/audit): monta, com os números da pesquisa, de onde vieram os trechos, a
 *  seleção feita, o resumo do pedido e as etapas do registro de chamadas. As chaves: mod:<módulo>, dossie:<seção>,
 *  definologia, relDef, tabelas, foco, orquestracao, sist:<seção>, termos, panorama, canon, pair:verbetes, pair:pontes. */
import { type CardAudit, PROMPT_SUMMARY, SETTINGS_OF } from "../../lib/audit";
import type { CanonBase, ModuleResult, Reading, Research, ResearchResult, Sistematizacao } from "../../lib/types";

const n = (x: number) => x.toLocaleString("pt-BR");
export const WORD_CARDS = ["definicao_lexicografica", "etimologia", "sinonimia", "traducao", "cognatos"];
const THEMATIC = ["analogias_campos", "analogias_parafatos", "analogias_atributos", "analogias_antagonicos", "casuistica", "autopesquisa", "descritores", "desambiguacao", "especialidades"];
const REASONING = ["desambiguacao"];
const DOSSIE_LABEL: Record<string, string> = {
  definicao: "Definição nuclear", atributos: "Características", contextos: "Contextos de uso", relacoes: "Relações conceituais",
  distincoes: "Distinções importantes", outro: "Compreensão aprofundada",
};

export interface AuditInput {
  research: Research;
  rAll: ResearchResult;
  /** O que a aba mostra (a consulta inteira, um conceito ou a relação). */
  r: ResearchResult;
  /** O conceito escolhido da consulta «A e B» ("" na consulta inteira e na relação). */
  part: string;
  /** A relação «A e B» está escolhida. */
  isRel: boolean;
  canon?: CanonBase;
  reading?: Reading;
  sist?: Sistematizacao;
}

/** Os números da base canônica: dos candidatos aos que entraram. */
function canonLines(c?: CanonBase): string[] {
  if (!c) return [];
  const s = c.stats;
  if (c.kind === "relation") {
    return [
      `${n(s.relationCandidates ?? s.candidates)} parágrafos candidatos sobre a relação, com nota da IA (Decisions API)`,
      `${n(s.relation ?? 0)} sobre a relação e ${n(s.definitions ?? 0)} de definição dos conceitos entraram (corte ${c.cut ?? "—"})`,
      ...(c.questions?.length ? [`${c.questions.length} perguntas do Orquestrador, cada uma com os trechos que a respondem`] : []),
    ];
  }
  return [
    `${n(s.candidates)} parágrafos candidatos → ${n(s.rated)} com nota da IA (Decisions API)`,
    `fora: ${n(s.belowMin)} abaixo do corte ${c.cut ?? c.minLevel ?? "—"} e ${n(s.duplicates)} repetidos`,
    `${n(c.items.length)} na base (teto ${n(c.max)})${s.pinned ? `, ${n(s.pinned)} deles fixos (verbete, glossário)` : ""}`,
  ];
}

/** A triagem da base temática de um card: quantos passaram no corte, quantos o card leu, a lente e o reforço. */
function blockLines(c: CanonBase | undefined, key: string): string[] {
  const b = c?.blocks?.[key];
  if (!b) return [];
  return [
    `triagem da base temática pela IA: ${n(b.passed)} trechos com nota ≥ ${b.cut} (mínimo ${b.min}, teto ${b.max})`,
    `${n(b.chosen)} lidos pelo card${b.fixed ? `, mais ${b.fixed} fixos` : ""}${b.weak ? "; completado abaixo do corte para chegar ao mínimo" : ""}`,
    ...(b.widenedTo != null ? [`poucos trechos no corte da triagem: a base desceu ao corte da canônica (${b.widenedTo})`] : []),
    ...(b.lens ? [`lente do Orquestrador: ${b.lens}`] : []),
    ...(b.searched ? [`sem trechos na base: a busca semântica voltada ao card trouxe ${b.searched}, e ${b.reinforced ?? 0} passaram no corte`] : []),
  ];
}

function moduleAudit(key: string, mod: ModuleResult | undefined, x: AuditInput): CardAudit {
  const term = x.part || x.research.term;
  const unit = key.startsWith("analogias_") ? "analogias" : key;
  // as analogias: com a triagem, uma chamada por card; sem ela, os quatro numa só (secao:analogias)
  const steps = key === "termos_associados" ? ["associados"] : unit === "analogias" ? [`secao:${key}`, "secao:analogias"] : [`secao:${unit}`];
  const ms = mod?.ms || null;
  const editorial = mod?.editorial ? "Sem trechos no corpus para o card: o texto é uma interpretação editorial (o modelo, com a busca nos arquivos da Conscienciologia)." : undefined;
  if (WORD_CARDS.includes(key)) {
    return { base: `Só a palavra «${term}»: nenhum trecho do corpus.`, prompt: PROMPT_SUMMARY[key], steps, part: x.part, ms,
      settings: SETTINGS_OF.word };
  }
  if (key === "termos_associados") {
    return {
      base: `Os parágrafos do corpus com «${term}»${mod?.paragraphs ? ` (${n(mod.paragraphs)})` : ""}: os derivados do mesmo radical, as locuções e os trechos que o autor destacou.`,
      selection: ["nota de cada candidato: frequência junto ao conceito × especificidade (os genéricos perdem pontos)",
        "saem os sinônimos do próprio conceito e as palavras genéricas demais", "os 50 melhores vão à IA"],
      prompt: PROMPT_SUMMARY.termos_associados, steps, part: x.part, ms, settings: ["model", "effort", "llmCache"],
    };
  }
  const thematic = THEMATIC.includes(key);
  const read = x.reading?.sections?.[key];
  return {
    base: thematic
      ? "A base temática do card: os trechos da Base canônica que a triagem da IA apontou para este aspecto do conceito."
      : `A Base canônica do conceito${read ? `, com os ${n(read)} trechos mais pertinentes ao card apontados primeiro` : ""}.`,
    selection: [...(thematic ? blockLines(x.canon, key) : canonLines(x.canon)),
      ...(mod?.widened && mod.review?.status === "refeito" ? [`refeito pela revisão com a base ampliada (corte da canônica): ${n(mod.focus?.length ?? 0)} trechos lidos`] : [])],
    prompt: PROMPT_SUMMARY[unit] ?? PROMPT_SUMMARY[key], steps, part: x.part, ms,
    note: unit === "analogias" ? "Cada card tem a sua chamada; sem a triagem das bases temáticas, os quatro saem de uma só, e o verso mostra essa chamada inteira." : editorial,
    settings: REASONING.includes(key) ? SETTINGS_OF.reasoning : SETTINGS_OF.section,
  };
}

function dossieAudit(sub: string, x: AuditInput): CardAudit {
  // «seção|título» (o título como veio no texto; o tipo dá o rótulo das pesquisas sem título reconhecido)
  const [kind, title] = sub.split("|");
  const name = title?.trim() || DOSSIE_LABEL[kind] || kind;
  if (x.isRel) {
    return { base: "A base da relação: os parágrafos que reúnem os conceitos e os de definição de cada um (aba Canônica).",
      selection: canonLines(x.canon), prompt: PROMPT_SUMMARY.relacao, steps: ["relacao"], part: "",
      note: `«${name}» é uma das seções da mesma resposta sobre a relação.`, settings: SETTINGS_OF.relation };
  }
  const def = x.canon?.definition;
  return {
    base: "A Base canônica inteira do conceito (aba Canônica).",
    selection: [...canonLines(x.canon), ...(def ? [`a definição nuclear leu antes ${n(def.read)} trechos de definição`] : [])],
    prompt: PROMPT_SUMMARY.dossie, steps: ["canonica"], part: x.part,
    note: `«${name}» é uma das seções da compreensão: as chamadas (em paralelo, quando dividida) somam todas as seções.`,
    settings: SETTINGS_OF.dossie,
  };
}

/** A chave do card no registro (backend/app/cards.py) a partir da chave do verso. */
function cardKey(key: string, isRel: boolean): string | undefined {
  const [kind, sub = ""] = key.split(/:(.*)/s);
  if (kind === "mod") return sub;
  if (kind === "dossie" || kind === "relDef") return isRel || kind === "relDef" ? "relacao" : "dossie";
  if (kind === "definologia") return "dossie";
  if (kind === "tabelas") return "tabelas_comparativas";
  if (kind === "foco") return "foco";
  if (kind === "sist") return "sistematizacao";
  return undefined;
}

export function makeAudit(x: AuditInput): (key: string) => CardAudit | null {
  const inner = makeAuditInner(x);
  return (key) => {
    const a = inner(key);
    const card = cardKey(key, x.isRel);
    return a && card ? { ...a, card } : a;
  };
}

function makeAuditInner(x: AuditInput): (key: string) => CardAudit | null {
  const { r, rAll, research } = x;
  return (key) => {
    const [kind, sub = ""] = key.split(/:(.*)/s);
    switch (kind) {
      case "mod":
        return moduleAudit(sub, (sub === "termos_associados" && x.part ? rAll.parts?.find((p) => p.term === x.part)?.modules : r.modules)?.[sub], x);
      case "dossie":
        return dossieAudit(sub, x);  // dossie:<tipo>|<título>
      case "definologia":
        return {
          base: "O verbete da Enciclopédia (quando há) ou a definição do glossário, conferida no corpus; a Definição nuclear vem da compreensão.",
          selection: x.canon?.definition ? [`a definição nuclear leu ${n(x.canon.definition.read)} trechos de definição da base`] : canonLines(x.canon),
          prompt: "A definição literal não passa pela IA. A Definição nuclear é a primeira seção da compreensão: " + PROMPT_SUMMARY.dossie,
          steps: ["canonica"], part: x.part, settings: ["glossaryMode", ...SETTINGS_OF.dossie],
        };
      case "relDef":
        return dossieAudit("definicao|Definologia da relação", { ...x, isRel: true });
      case "tabelas":
        return { base: "A compreensão de cada conceito e os trechos sobre a relação (os mesmos da Relação).",
          prompt: PROMPT_SUMMARY.tabelas, steps: ["tabelas"], part: "", ms: rAll.relation?.tabelasMs ?? null, settings: SETTINGS_OF.tables };
      case "foco": {
        const f = rAll.focus?.reading;
        return {
          base: "Os parágrafos com o conceito e os termos do foco, mais os da Base canônica, com nota pela intenção da pesquisa.",
          selection: f ? [`${n(f.literal)} parágrafos com os termos do foco`, `${n(f.candidates)} candidatos com nota da IA`, `${n(f.chosen)} escolhidos (nota mínima e diversidade)`] : [],
          prompt: PROMPT_SUMMARY.foco, steps: ["foco"], part: "", settings: SETTINGS_OF.reasoning,
        };
      }
      case "orquestracao":
        return { base: "A leitura da consulta pela Porteira (tipo, conceitos, foco) e a tabela de regras de cada aba.",
          selection: [rAll.orchestration?.fonte === "diretor" ? "o diretor de IA detalhou a tabela" : "valeu a tabela de regras (sem o diretor)"],
          prompt: PROMPT_SUMMARY.orquestrador, steps: ["orquestrador"], part: "", ms: rAll.orchestration?.ms ?? null, settings: ["llmCache"] };
      case "sist": {
        const s = x.sist?.sections.find((v) => v.key === sub);
        return {
          base: s?.fileSearch ? "Sem trechos da base para a seção: a busca nos arquivos do corpus (sem trecho conferido)."
            : "Os trechos da Base canônica e os avaliados fora dela, distribuídos entre as seções do roteiro.",
          selection: [
            ...(x.sist?.pool ? [`${n(x.sist.pool)} trechos distribuídos, ${n(x.sist.assigned ?? 0)} ficaram em alguma seção`] : []),
            ...(s?.read ? [`esta seção leu ${n(s.read)} trechos`] : []),
            ...(x.sist?.reinforced ? [`${n(x.sist.reinforced)} vieram do reforço semântico das seções magras`] : []),
          ],
          prompt: PROMPT_SUMMARY.sistema, steps: ["sistema"], part: x.part, ms: s?.ms ?? null,
          note: "O verso mostra todas as chamadas da sistematização (roteiro, seções e remissiologia).", settings: SETTINGS_OF.sist,
        };
      }
      case "termos":
        return { base: "A leitura da consulta (Porteira) e o Thesaurus: o termo, as formas que entram na busca e as do funil.",
          selection: ["as formas do Thesaurus com ocorrência nas obras marcadas entram no funil da base (não na lista léxica)"],
          settings: ["lexicalMatch"] };
      case "panorama":
        return { base: "A busca léxica (BM25) do termo em cada obra marcada" + (research.settings.searchType !== "lexical" ? ", e a semântica" : "") + ".",
          selection: [`${n(r.lexical?.totalFound ?? 0)} parágrafos com o termo nas obras marcadas`, `até ${research.settings.lexicalPerSource} por obra na lista; o resto em «mostrar mais»`],
          settings: [...SETTINGS_OF.lexical, ...(research.settings.searchType !== "lexical" ? SETTINGS_OF.semantic : [])] };
      case "canon":
        return { base: x.canon?.kind === "relation" ? "Os parágrafos que reúnem os conceitos (com as formas do Thesaurus) e os de cada conceito."
          : "A busca léxica do termo e das formas do Thesaurus (núcleo, família, vizinhança), o verbete e o glossário" + (r.lexical?.rare?.rare ? ", e — termo raro — os sinônimos do corpus e a busca semântica" : "") + ".",
          selection: canonLines(x.canon), note: "A nota de cada trecho é da Decisions API (uma pergunta por trecho), não de um texto da LLM.",
          settings: SETTINGS_OF.canon };
      case "pair":
        return sub === "verbetes"
          ? { base: "Os títulos dos verbetes da Enciclopédia nas obras marcadas.", selection: ["entra o verbete cujo título reúne os conceitos"] }
          : { base: "O Thesaurus de cada conceito: os termos que andam com todos eles.", selection: ["um termo é ponte quando aparece ligado a cada um dos conceitos"],
            settings: ["thesaurusRelated"] };
      default:
        return null;
    }
  };
}
