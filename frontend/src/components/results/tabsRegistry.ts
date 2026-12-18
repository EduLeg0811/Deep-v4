import type { Tone } from "../../lib/tones";
import { BLOCO_TABS, type Tab } from "./shared";

type TabGroupId = "bases" | "termo" | "verpon" | "vitrines" | "taxonomia" | "blocos" | "saida";
type ResearchNavMode = "deep" | "corpus";
type CitationPolicy = "bank" | "corpus_semantic" | "caderno" | "none";

interface TabDeclaration {
  id: Tab;
  label: string;
  group: TabGroupId;
  order: number;
  tone: Tone;
  intro: { title: string; text: string };
  modes: readonly ResearchNavMode[];
  citationPolicy: CitationPolicy;
  counted: boolean;
  ownTone?: boolean;
  step?: string;
}

const TAB_GROUP_ORDER: readonly { id: TabGroupId; label: string }[] = [
  { id: "bases", label: "Bases" },
  { id: "termo", label: "Termo" },
  { id: "verpon", label: "Verpon" },
  { id: "vitrines", label: "Vitrines" },
  { id: "taxonomia", label: "Taxonomia" },
  { id: "blocos", label: "Blocos" },
  { id: "saida", label: "Saída" },
];

export const TAB_REGISTRY: Record<Tab, TabDeclaration> = {
  porteira: {
    id: "porteira", label: "Porteira", group: "bases", order: 1, tone: "clay",
    intro: { title: "Raio-X da consulta", text: "Como a pesquisa foi montada na Porteira: termo final, acepção ou nuance, órbitas usadas e detalhes das buscas léxica, semântica e híbrida." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: false,
  },
  geral: {
    id: "geral", label: "Visão geral", group: "bases", order: 2, tone: "clay",
    intro: { title: "Panorama por obra", text: "Quantos parágrafos com o termo cada obra selecionada traz. Clique numa obra para ver os trechos na Busca léxica." },
    modes: ["deep"], citationPolicy: "none", counted: false,
  },
  hibrida: {
    id: "hibrida", label: "Híbrida", group: "bases", order: 5.5, tone: "olive",
    intro: { title: "Base híbrida", text: "Os trechos da busca léxica e da semântica numa lista só, sem repetição, pela fusão por posição: cada trecho soma pontos pela posição que tem em cada lista, porque as notas das duas buscas não se comparam." },
    modes: ["corpus"], citationPolicy: "none", counted: true, ownTone: true,
  },
  lexica: {
    id: "lexica", label: "Léxica", group: "bases", order: 3, tone: "sky",
    intro: { title: "Ocorrências literais no corpus", text: "Parágrafos, por obra, em que o termo aparece escrito. O termo idêntico fica em amarelo; as variações (plural, derivados, formas do Thesaurus), em verde." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: true, ownTone: true, step: "lexica",
  },
  expandida: {
    id: "expandida", label: "Léxica expandida", group: "bases", order: 4, tone: "sky",
    intro: { title: "Ocorrências literais no corpus", text: "Parágrafos das formas expandidas do campo semântico nas obras selecionadas." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: true, ownTone: true,
  },
  semantica: {
    id: "semantica", label: "Semântica", group: "bases", order: 5, tone: "teal",
    intro: { title: "Trechos pelo sentido", text: "Parágrafos que tratam do conceito com outras palavras, achados por semelhança de sentido e filtrados pela IA." },
    modes: ["deep", "corpus"], citationPolicy: "corpus_semantic", counted: true, ownTone: true, step: "semantica",
  },
  base: {
    id: "base", label: "Canônica", group: "bases", order: 6, tone: "olive",
    intro: { title: "Base da pesquisa", text: "Os trechos literais que a IA leu para redigir a Compreensão e as seções, escolhidos pelo poder explicativo e numerados [T#] como nas citações." },
    modes: ["deep"], citationPolicy: "none", counted: true, step: "canonica",
  },
  taxonomia: {
    id: "taxonomia", label: "Taxonomia", group: "taxonomia", order: 1, tone: "teal",
    intro: { title: "Taxonomia emergente do tema", text: "Estratificação indutiva da Base Canônica em grupos reais de afinidade de conteúdo, organizados em sub-abas com subdivisões em cards, epígrafes e Aportes Singulares." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "taxonomia",
  },
  formas: {
    id: "formas", label: "Formas", group: "termo", order: 1, tone: "indigo",
    intro: { title: "Formas, família e vizinhanças", text: "As grafias e formas que o corpus usa para o conceito, os termos que aparecem com ele nos mesmos parágrafos bem acima do acaso e a família da palavra: o radical e os parentes de forma (prefixados, derivados, locuções), com a origem e onde cada um aparece nas obras." },
    modes: ["deep"], citationPolicy: "none", counted: false, ownTone: true,
  },
  terminologia: {
    id: "terminologia", label: "Terminologia", group: "termo", order: 2, tone: "sage",
    intro: { title: "Análise lexicológica", text: "A palavra do ponto de vista da linguística, sem o corpus: definição lexicográfica, etimologia, sinonímia, tradução e cognatos." },
    modes: ["deep"], citationPolicy: "none", counted: true,
  },
  grafo: {
    id: "grafo", label: "Grafos", group: "termo", order: 3, tone: "plum",
    intro: { title: "Rede de termos relacionados", text: "Mapa dos termos ligados ao conceito no corpus, agrupados por tema. Linhas mais fortes indicam ligações mais frequentes." },
    modes: ["deep"], citationPolicy: "none", counted: false, step: "grafo",
  },
  neo: {
    id: "neo", label: "Neologia", group: "verpon", order: 1, tone: "olive",
    intro: { title: "O termo no corpus", text: "A palavra dentro do corpus da Conscienciologia: as definições das obras, a origem e a história do termo pela 1ª publicação de cada obra, os outros nomes e os opostos, as locuções, os neologismos derivados, as grafias e os termos associados." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "neologia",
  },
  verbetes: {
    id: "verbetes", label: "Verbetes", group: "vitrines", order: 1, tone: "amber",
    intro: { title: "Verbetes sugeridos", text: "Verbetes da Enciclopédia da Conscienciologia afins ao termo, para continuar a leitura." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: true, ownTone: true, step: "vitrines",
  },
  pensatas: {
    id: "pensatas", label: "Pensatas", group: "vitrines", order: 2, tone: "rose",
    intro: { title: "Pensatas selecionadas", text: "Ortopensatas do Léxico de Ortopensatas que iluminam o conceito." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: true, ownTone: true, step: "vitrines",
  },
  sintese: {
    id: "sintese", label: "Síntese", group: "blocos", order: 1, tone: "lav",
    intro: { title: "Síntese do conceito", text: "O Foco da pesquisa, a síntese e os blocos do núcleo: Definologia, Caracterologia e Relações. Cada afirmação aponta o trecho [T#] que a sustenta." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  tipos_limites: {
    id: "tipos_limites", label: "Limites", group: "blocos", order: 2, tone: "lav",
    intro: { title: "Limites", text: "O que o conceito não é (Desambiguação) e os opostos (Antonimologia). Os tipos e modalidades estão na aba Taxonomia." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  funcionamento: {
    id: "funcionamento", label: "Como funciona", group: "blocos", order: 3, tone: "lav",
    intro: { title: "Como funciona", text: "Os critérios (Criteriologia) e os efeitos (Efeitologia) do conceito." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  manifestacao: {
    id: "manifestacao", label: "Manifestação", group: "blocos", order: 4, tone: "lav",
    intro: { title: "Manifestação", text: "Como o conceito aparece no soma e nos veículos (Holossomatologia) e nos parafatos (Parafatologia)." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  consciencia: {
    id: "consciencia", label: "A consciência", group: "blocos", order: 5, tone: "lav",
    intro: { title: "A consciência", text: "O que o conceito exige, mobiliza, desenvolve e compromete na consciência (Atributologia)." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  pratica: {
    id: "pratica", label: "Prática", group: "blocos", order: 6, tone: "lav",
    intro: { title: "Prática", text: "Técnicas nomeadas da Conscienciologia, procedimentos, exemplos e perguntas de autopesquisa." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  valores: {
    id: "valores", label: "Valores", group: "blocos", order: 7, tone: "lav",
    intro: { title: "Valores", text: "A terapêutica (Terapeuticologia), a ética (Cosmoeticologia) e a assistência (Interassistenciologia)." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  campos_blocos: {
    id: "campos_blocos", label: "Campos", group: "blocos", order: 8, tone: "lav",
    intro: { title: "Campos", text: "As especialidades da Conscienciologia que tratam o conceito; as áreas externas vêm da aba Interrelações." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  dimensoes: {
    id: "dimensoes", label: "Dimensões", group: "blocos", order: 9, tone: "lav",
    intro: { title: "Dimensões do conceito", text: "Os itens dos blocos reunidos pelo rótulo, entre blocos: o que o conceito exige, mobiliza, favorece, desenvolve, impede ou compromete; os benefícios, prejuízos e efeitos neutros; e os veículos da consciência (soma, energossoma, psicossoma, mentalsoma, paracérebro). À direita, o bloco de onde cada item veio." },
    modes: ["deep"], citationPolicy: "bank", counted: true, step: "blocos",
  },
  interrelacoes: {
    id: "interrelacoes", label: "Interrelações", group: "blocos", order: 10, tone: "amber",
    intro: { title: "O conceito no corpus da Conscienciologia", text: "Como o conceito se liga a outros campos: as especialidades da Conscienciologia que o tratam e as áreas de outras disciplinas com que dialoga (as relações conceituais estão na aba Síntese)." },
    modes: ["deep"], citationPolicy: "bank", counted: true,
  },
  mapa: {
    id: "mapa", label: "Mapa", group: "saida", order: 1, tone: "teal",
    intro: { title: "Mapa didático do conceito", text: "Visão geral visual, interativa e integrada dos cards gerados, organizada em eixos didáticos para facilitar o estudo e a compreensão na Conscienciologia. Clique nos eixos do diagrama ou expanda qualquer item para ver detalhes e citações." },
    modes: ["deep"], citationPolicy: "bank", counted: false,
  },
  tec: {
    id: "tec", label: "TEC", group: "saida", order: 2, tone: "lav",
    intro: { title: "Funções TEC", text: "Cada categoria reúne os excertos classificados no Inventário de Técnicas da pesquisa." },
    modes: ["deep"], citationPolicy: "bank", counted: false,
  },
  relatorio: {
    id: "relatorio", label: "Relatório", group: "saida", order: 3, tone: "teal",
    intro: { title: "Bastidores da pesquisa", text: "Como a pesquisa foi feita: etapas, tempos, chamadas à IA, custos e avisos." },
    modes: ["deep", "corpus"], citationPolicy: "none", counted: false,
  },
  artigo: {
    id: "artigo", label: "Artigo", group: "saida", order: 3.5, tone: "indigo",
    intro: { title: "Artigo conscienciológico", text: "Compile os resultados da pesquisa num artigo completo no estilo conscienciológico: título e especialidade, Definologia na abertura, seções temáticas e parágrafos iniciados por palavra-síntese conferida no corpus, com exportação em Word (.docx)." },
    modes: ["deep"], citationPolicy: "bank", counted: false, ownTone: true,
  },
  caderno: {
    id: "caderno", label: "Caderno", group: "saida", order: 4, tone: "clay",
    intro: { title: "Caderno de estudos", text: "Monte o documento Word: escolha as seções, a ordem e quantos itens de cada uma entram." },
    modes: ["deep", "corpus"], citationPolicy: "caderno", counted: false,
  },
};

export const REGISTRY_GROUPS: { id: TabGroupId; label: string; tabs: Tab[] }[] = TAB_GROUP_ORDER.map((g) => ({
  id: g.id,
  label: g.label,
  tabs: (Object.values(TAB_REGISTRY) as TabDeclaration[])
    .filter((d) => d.group === g.id)
    .sort((a, b) => a.order - b.order)
    .map((d) => d.id),
}));

export const REGISTRY_COUNTED: Tab[] = (Object.values(TAB_REGISTRY) as TabDeclaration[])
  .filter((d) => d.counted)
  .map((d) => d.id);

export const REGISTRY_OWN_TONE: Tab[] = (Object.values(TAB_REGISTRY) as TabDeclaration[])
  .filter((d) => d.ownTone)
  .map((d) => d.id);

export const REGISTRY_STEPS: Partial<Record<Tab, string>> = Object.fromEntries(
  (Object.values(TAB_REGISTRY) as TabDeclaration[])
    .filter((d) => d.step)
    .map((d) => [d.id, d.step!]),
);

export function tabAllowedInMode(id: Tab, mode: ResearchNavMode): boolean {
  return TAB_REGISTRY[id].modes.includes(mode);
}

export function tabUsesCitePane(id: Tab, mode: ResearchNavMode): boolean {
  const policy = TAB_REGISTRY[id].citationPolicy;
  if (policy === "bank" || policy === "caderno") return true;
  return policy === "corpus_semantic" && mode === "corpus";
}

// Garante em tempo de compilação que todos os BLOCO_TABS estão no registro.
void BLOCO_TABS;
