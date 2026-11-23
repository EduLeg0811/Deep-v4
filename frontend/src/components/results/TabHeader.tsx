import type { ReactNode } from "react";
import { toneVars } from "../../lib/tones";
import type { Tab } from "./shared";
import type { TabSpec } from "./TabBar";

/** Título (até 4 palavras) e explicação de cada aba: para que serve e o que os cards trazem. */
const TAB_INTRO: Partial<Record<Tab, { title: string; text: string }>> = {
  geral: {
    title: "Panorama por obra",
    text: "Quantos parágrafos com o termo cada obra selecionada traz. Clique numa obra para ver os trechos na Busca léxica.",
  },
  mapa: {
    title: "Mapa didático do conceito",
    text: "Visão geral visual, interativa e integrada dos cards gerados, organizada em eixos didáticos para facilitar o estudo e a compreensão na Conscienciologia. Clique nos eixos do diagrama ou expanda qualquer item para ver detalhes e citações.",
  },
  // 1.6.009: uma aba por card de blocos; cada bloco é um card, com a sua base de trechos e o [T#] de cada afirmação
  sintese: { title: "Síntese do conceito", text: "O Foco da pesquisa, a síntese e os blocos do núcleo: Definologia, Caracterologia e Relações. Cada afirmação aponta o trecho [T#] que a sustenta." },
  tipos_limites: { title: "Tipos e limites", text: "As modalidades do conceito (Taxologia), o que ele não é (Desambiguação) e os opostos (Antonimologia)." },
  funcionamento: { title: "Como funciona", text: "Os critérios (Criteriologia) e os efeitos (Efeitologia) do conceito." },
  manifestacao: { title: "Manifestação", text: "Como o conceito aparece no soma e nos veículos (Holossomatologia) e nos parafatos (Parafatologia)." },
  consciencia: { title: "A consciência", text: "O que o conceito exige, mobiliza, desenvolve e compromete na consciência (Atributologia)." },
  pratica: { title: "Prática", text: "Técnicas nomeadas da Conscienciologia, procedimentos, exemplos e perguntas de autopesquisa." },
  valores: { title: "Valores", text: "A terapêutica (Terapeuticologia), a ética (Cosmoeticologia) e a assistência (Interassistenciologia)." },
  campos_blocos: { title: "Campos", text: "As especialidades da Conscienciologia que tratam o conceito; as áreas externas vêm da aba Interrelações." },
  dimensoes: { title: "Dimensões do conceito", text: "Os itens dos blocos reunidos pelo rótulo, entre blocos: o que o conceito exige, mobiliza, favorece, desenvolve, impede ou compromete; os benefícios, prejuízos e efeitos neutros; e os veículos da consciência (soma, energossoma, psicossoma, mentalsoma, paracérebro). À direita, o bloco de onde cada item veio." },
  interrelacoes: {
    title: "O conceito no corpus da Conscienciologia",
    text: "Como o conceito se liga a outros campos: as especialidades da Conscienciologia que o tratam e as áreas de outras disciplinas com que dialoga (as relações conceituais estão na aba Síntese).",
  },
  terminologia: {
    title: "Análise lexicológica",
    text: "A palavra do ponto de vista da linguística, sem o corpus: definição lexicográfica, etimologia, sinonímia, tradução e cognatos.",
  },
  neo: {
    title: "O termo no corpus",
    text: "A palavra dentro do corpus da Conscienciologia: as definições das obras, a origem e a história do termo pela 1ª publicação de cada obra, os outros nomes e os opostos, as locuções, os neologismos derivados, as grafias e os termos associados.",
  },
  lexica: {
    title: "Ocorrências literais no corpus",
    text: "Parágrafos, por obra, em que o termo aparece escrito. O termo idêntico fica em amarelo; as variações (plural, derivados, formas do Thesaurus), em verde.",
  },
  semantica: {
    title: "Trechos pelo sentido",
    text: "Parágrafos que tratam do conceito com outras palavras, achados por semelhança de sentido e filtrados pela IA.",
  },
  verbetes: {
    title: "Verbetes sugeridos",
    text: "Verbetes da Enciclopédia da Conscienciologia afins ao termo, para continuar a leitura.",
  },
  pensatas: {
    title: "Pensatas selecionadas",
    text: "Ortopensatas do Léxico de Ortopensatas que iluminam o conceito.",
  },
  formas: {
    title: "Formas, família e vizinhanças",
    text: "As grafias e formas que o corpus usa para o conceito, os termos que aparecem com ele nos mesmos parágrafos bem acima do acaso e a família da palavra: o radical e os parentes de forma (prefixados, derivados, locuções), com a origem e onde cada um aparece nas obras.",
  },
  grafo: {
    title: "Rede de termos relacionados",
    text: "Mapa dos termos ligados ao conceito no corpus, agrupados por tema. Linhas mais fortes indicam ligações mais frequentes.",
  },
  base: {
    title: "Base da pesquisa",
    text: "Os trechos literais que a IA leu para redigir a Compreensão e as seções, escolhidos pelo poder explicativo e numerados [T#] como nas citações.",
  },
  relatorio: {
    title: "Bastidores da pesquisa",
    text: "Como a pesquisa foi feita: etapas, tempos, chamadas à IA, custos e avisos.",
  },
  tec: { title: "Funções TEC", text: "Cada categoria reúne os excertos classificados no Inventário de Técnicas da pesquisa." },
  caderno: {
    title: "Caderno de estudos",
    text: "Monte o documento Word: escolha as seções, a ordem e quantos itens de cada uma entram.",
  },
};

/** Cabeçalho no topo de cada aba: ícone e título na cor da aba, e a explicação em letra menor. `aside`: à direita
 *  da linha do título (ex.: o botão Megacons do Caderno). */
export function TabHeader({ spec, aside, text, title }: { spec?: TabSpec; aside?: ReactNode; text?: string; title?: string }) {
  const intro = spec && TAB_INTRO[spec.id];
  if (!spec || !intro) return null;
  return (
    <header style={toneVars(spec.tone)} className="space-y-1.5">
      <div className="flex items-center gap-3">
        <h2 className="flex items-center gap-2.5 text-[13px] font-semibold tracking-wide text-[var(--tone)] uppercase">
          <span className="grid size-7 place-items-center rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] [&_svg]:size-3.5">{spec.icon}</span>
          {title ?? intro.title}
        </h2>
        {aside && <div className="ml-auto">{aside}</div>}
      </div>
      {/* sem largura máxima: só quebra se não couber na largura da aba */}
      <p className="text-[12.5px] leading-snug text-muted">{text ?? intro.text}</p>
    </header>
  );
}
