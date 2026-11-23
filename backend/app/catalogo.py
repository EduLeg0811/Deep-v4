"""Catálogo de blocos declarado no código (ADR 0004; o texto de referência é `docs/catalogo_blocos.md`).

Por ora só os blocos de conteúdo que passam pela ficha do trecho (fase 3): id, nome, a pergunta a que o bloco
responde, a fronteira (o que cobre e para onde vai o que não cobre), a pergunta da ficha e a frase de escopo (a
consulta semântica do bloco e o protótipo do seu vetor). Ficam de fora a Sinonimologia (base por formas, sem pergunta
de bloco), a Relação A × B e a Historiologia (sem a ficha). `VERSAO` muda a cada mudança de texto: entra na chave de
cache da ficha.
"""
from __future__ import annotations

from dataclasses import dataclass

VERSAO = "2026-11-22.3"


@dataclass(frozen=True)
class Bloco:
    id: str
    nome: str
    responde: str
    fronteira: str
    pergunta: str
    escopo: str  # {termo}
    minimo: int = 0  # trechos na base abaixo dos quais ela é marcada como fraca (docs/catalogo_blocos.md)
    teto: int = 20  # trechos que a base do bloco lê, no máximo
    rotulo: str = ""  # o que o campo «rotulo» de cada item diz neste bloco (os `extra` do catálogo), se houver

    def escopo_de(self, termo: str) -> str:
        return self.escopo.replace("{termo}", termo)


BLOCOS: tuple[Bloco, ...] = (
    Bloco("definologia", "Definologia", "O que o conceito é e para que serve?",
          "a definição nuclear (natureza, mecanismo, finalidade) e o papel teático. Traços → caracterologia; tipos → "
          "taxologia; o que não é → desambiguacao.",
          "O trecho diz o que o conceito é (natureza, finalidade, papel)?",
          "o que é {termo}: definição, natureza e finalidade"),
    Bloco("caracterologia", "Caracterologia", "Como o conceito é?",
          "propriedades, qualificadores e funções constitutivas (permanentes) do próprio conceito. O que resulta de "
          "vivê-lo → efeitologia; traços da consciência → atributologia; valores → cosmoeticologia; veículos → "
          "holossomatologia.",
          "O trecho atribui ao conceito uma propriedade, qualificador ou função que lhe é própria?",
          "características, propriedades e funções de {termo}"),
    Bloco("taxologia", "Taxologia", "Que tipos ele tem?",
          "tipos, variantes, modalidades, graus e classificações do conceito. Quando a fonte nomeia uma classificação "
          "ou escala, use o nome como título e reúna no mesmo item o critério e os tipos documentados; "
          "separe classificações diferentes. Conceitos vizinhos não são tipos → "
          "desambiguacao ou relacoes.",
          "O trecho distingue tipos, variantes, graus ou modalidades do conceito?",
          "tipos, modalidades e classificação de {termo}"),
    Bloco("desambiguacao", "Desambiguação", "Com o que se confunde, e o que separa?",
          "noções vizinhas com que o conceito é confundido e o critério que os separa. O oposto → antonimologia; "
          "relação sem contraste → relacoes.",
          "O trecho distingue o conceito de outra noção, dizendo a diferença?",
          "diferença entre {termo} e noções semelhantes"),
    Bloco("antonimologia", "Antonimologia", "O que é o contrário?",
          "o oposto, o avesso do conceito. O que o bloqueia → criteriologia (condição) ou atributologia (trafar).",
          "O trecho aponta o OPOSTO do conceito (a noção contrária)?",
          "o oposto de {termo}"),
    Bloco("criteriologia", "Criteriologia", "Em que condições ocorre?",
          "condições, requisitos e circunstâncias objetivas (ambiente, momento, energia, técnica prévia) e bloqueios "
          "que não são traço da consciência. Traços e faculdades → atributologia; resultados → efeitologia.",
          "O trecho diz uma condição, requisito ou circunstância para o conceito ocorrer, ou o que o impede (sem ser "
          "um traço da consciência)?",
          "condições e requisitos para {termo}"),
    Bloco("efeitologia", "Efeitologia", "O que resulta dele?",
          "resultados, consequências, benefícios e prejuízos de viver ou aplicar o conceito. Desenvolvimento de um "
          "traço → atributologia; função constitutiva → caracterologia.",
          "O trecho diz um resultado ou consequência do conceito?",
          "efeitos e consequências de {termo}"),
    Bloco("holossomatologia", "Holossomatologia", "Como se manifesta nos veículos?",
          "o conceito no soma, no energossoma, no psicossoma, no mentalsoma e no paracérebro.",
          "O trecho liga o conceito a um veículo de manifestação da consciência?",
          "{termo} no soma, no energossoma, no psicossoma e no mentalsoma"),
    Bloco("parafatologia", "Parafatologia", "Que fenômenos o acompanham?",
          "fenômenos parapsíquicos, projetivos, energéticos e perceptivos; vivências multidimensionais ligadas ao "
          "conceito.",
          "O trecho liga o conceito a um fenômeno parapsíquico ou vivência multidimensional?",
          "fenômenos parapsíquicos ligados a {termo}"),
    Bloco("atributologia", "Atributologia", "Que traços da consciência ele envolve?",
          "faculdades (lucidez, memória, atenção, discernimento) e traços (trafores, trafares, posturas) que o "
          "conceito exige, mobiliza, desenvolve ou compromete. Condições objetivas → criteriologia; outros "
          "resultados → efeitologia.",
          "O trecho liga o conceito a uma faculdade ou traço da consciência, dizendo se o conceito o exige, mobiliza, "
          "desenvolve ou compromete?",
          "faculdades e traços da consciência envolvidos em {termo}"),
    Bloco("tecnicas_conscienciologia", "Técnicas da Conscienciologia", "Que técnicas nomeadas se ligam ao conceito?",
          "técnicas, métodos e protocolos explicitamente nomeados no corpus conscienciológico e ligados ao conceito. Um item por "
          "método, com o nome da fonte no título, o propósito, a relação com o conceito e, se documentadas, as etapas "
          "ou os componentes no texto, na sequência da fonte, com a citação que cobre cada etapa. "
          "Quando uma citação reúne parágrafos consecutivos, leia todos. Priorize a técnica em que o conceito dá nome, compõe ou executa o método. "
          "Mera menção, instrumento genérico, característica, etapa avulsa ou modo de fazer sem nome não é uma técnica.",
          "O trecho nomeia uma técnica da Conscienciologia e mostra como o conceito se liga a ela?",
          "técnicas nomeadas da Conscienciologia que usam, ensinam ou incluem {termo}"),
    Bloco("paratecnologia", "Paratecnologia", "Como se aplica na prática?",
          "procedimentos, exercícios e modos de aplicar o conceito descritos no corpus. Uma técnica nomeada e as "
          "etapas, componentes e instrumentos descritos como parte dela pertencem ao card Técnicas da Conscienciologia. "
          "Características, condições e exemplos sem ação própria não viram procedimentos.",
          "O trecho descreve um procedimento ou exercício aplicado ao conceito, independente de técnica nomeada?",
          "procedimentos e exercícios para aplicar {termo}"),
    Bloco("exemplologia", "Exemplologia", "Em que casos aparece?",
          "casos, fatos, episódios, personalidades e situações concretas do conceito.",
          "O trecho traz um caso, fato ou situação concreta do conceito?",
          "exemplos e casos de {termo}"),
    Bloco("autopesquisa", "Autopesquisa", "Como a pessoa se avalia?",
          "perguntas, indicadores e critérios para a pessoa aferir a própria vivência do conceito.",
          "O trecho dá uma pergunta, indicador ou critério para a pessoa avaliar a si mesma quanto ao conceito?",
          "como avaliar a própria vivência de {termo}"),
    Bloco("terapeuticologia", "Terapeuticologia", "Que desvios e que remédio?",
          "patologias, desvios e assédios documentados, bem como profilaxia ou autoterapia dirigida a um desvio "
          "identificado. Benefício ou prejuízo geral do conceito → efeitologia. Procedimento sem finalidade "
          "preventiva ou terapêutica demonstrada → paratecnologia. Técnica nomeada como método → técnicas da Conscienciologia.",
          "O trecho trata de um desvio ou patologia ligada ao conceito, ou da prevenção e terapia dele?",
          "patologias, profilaxia e terapia de {termo}"),
    Bloco("cosmoeticologia", "Cosmoeticologia", "Que valores e limites?",
          "valores, princípios, limites e qualificação cosmoética do conceito.",
          "O trecho qualifica o conceito por um valor, princípio ou limite cosmoético?",
          "a dimensão cosmoética de {termo}"),
    Bloco("interassistenciologia", "Interassistenciologia", "Como serve à assistência?",
          "assistência a outras consciências, tenepes, grupocarma e ressarcimento ligados ao conceito.",
          "O trecho liga o conceito à assistência a outras consciências (tenepes, grupocarma, ressarcimento)?",
          "{termo} na interassistência e na tenepes"),
    Bloco("relacoes", "Relações conceituais", "Com que conceitos se liga, e como?",
          "relação DITA entre o conceito e outro conceito NOMEADO, com o tipo (parte de, inclui, causa, efeito, "
          "pré-requisito, condição, instrumento…). Trecho que só é vizinho do tema, sem dizer a relação, não conta.",
          "O trecho diz que tipo de relação o conceito tem com outro conceito nomeado?",
          "relação de {termo} com outros conceitos"),
    Bloco("campos", "Campos", "Em que especialidades se situa?",
          "especialidades da Conscienciologia (ou áreas externas) em que o conceito é tratado.",
          "O trecho situa o conceito numa especialidade da Conscienciologia ou numa área do conhecimento?",
          "{termo} nas especialidades da Conscienciologia"),
)

# mínimo, teto e rótulo do item (docs/catalogo_blocos.md); fora daqui, os padrões da classe
_LIMITES: dict[str, tuple[int, int, str]] = {
    "definologia": (1, 30, ""),
    "caracterologia": (3, 40, "natureza: «qualificador» ou «função»"),
    "taxologia": (0, 20, "o critério da classificação, quando dito"),
    "desambiguacao": (0, 25, "a noção vizinha"),
    "antonimologia": (0, 15, ""),
    "criteriologia": (0, 25, "sentido: «favorece», «exige» ou «impede»"),
    "efeitologia": (0, 25, "valência: «benefício», «prejuízo» ou «neutro»"),
    "holossomatologia": (0, 20, "o veículo: soma, energossoma, psicossoma, mentalsoma ou paracérebro"),
    "parafatologia": (0, 30, ""),
    "atributologia": (0, 30, "relação: «exige», «mobiliza», «desenvolve» ou «compromete»"),
    "paratecnologia": (0, 20, ""),
    "tecnicas_conscienciologia": (0, 20, "o papel do conceito em relação à técnica: «é a técnica», «finalidade», "
                                 "«etapa ou componente», «instrumento» ou «condição de aplicação». "
                                 "Use o papel principal e explique-o no texto"),
    "exemplologia": (0, 20, ""),
    "autopesquisa": (0, 15, ""),
    "terapeuticologia": (0, 20, ""),
    "cosmoeticologia": (0, 20, ""),
    "interassistenciologia": (0, 20, ""),
    "relacoes": (3, 40, "o conceito nomeado e o tipo da relação (parte de, inclui, causa, efeito, pré-requisito…)"),
    "campos": (0, 12, "a especialidade"),
}
BLOCOS = tuple(Bloco(**{**b.__dict__, "minimo": _LIMITES[b.id][0], "teto": _LIMITES[b.id][1],
                        "rotulo": _LIMITES[b.id][2]}) if b.id in _LIMITES else b for b in BLOCOS)
POR_ID: dict[str, Bloco] = {b.id: b for b in BLOCOS}
