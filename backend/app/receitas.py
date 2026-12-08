"""As receitas dos cards e os arranjos (ADR 0004, fase 5), só dados.

Card: os blocos que reúne (na ordem), o título e se tem síntese própria. Arranjo: uma lista de cards (uma aba, o
Caderno, o MEGACONS). O planejador lê daqui o que produzir; `arranjos.py` escreve as sínteses e os declara à tela.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CardReceita:
    id: str
    titulo: str
    blocos: tuple[str, ...]
    sintese: bool = False
    extras: tuple[str, ...] = ()  # o que a tela junta ao card fora dos blocos («areas_externas»: as áreas do E1)


@dataclass(frozen=True)
class Arranjo:
    id: str
    titulo: str
    cards: tuple[str, ...]
    tipo: str = "aba"  # aba, caderno, megacons


RECEITAS: tuple[CardReceita, ...] = (
    CardReceita("sintese", "Síntese", ("definologia", "caracterologia", "relacoes"), sintese=True),
    CardReceita("tipos_limites", "Limites", ("desambiguacao", "antonimologia")),
    CardReceita("funcionamento", "Como funciona", ("criteriologia", "efeitologia")),
    CardReceita("manifestacao", "Manifestação", ("holossomatologia", "parafatologia")),
    CardReceita("consciencia", "A consciência", ("atributologia",)),
    CardReceita("pratica", "Prática", ("tecnicas_conscienciologia", "paratecnologia", "exemplologia", "autopesquisa")),
    CardReceita("valores", "Valores", ("terapeuticologia", "cosmoeticologia", "interassistenciologia")),
    CardReceita("campos_blocos", "Campos", ("campos",), extras=("areas_externas",)),
    # fase 6d: língua e apoio (o texto dos cards de hoje)
    CardReceita("etimologia_blocos", "Etimologia", ("etimologia", "etimologia_cons")),
    CardReceita("sinonimos_blocos", "Sinônimos", ("sinonimia", "sinonimologia")),
    CardReceita("terminologia_blocos", "Terminologia", ("definicao_lexicografica", "traducao", "cognatos")),
    CardReceita("remissiologia", "Remissiologia", ("verbetes_afins", "pensatas_afins")),
)
# os cards que leem só o que a pesquisa já tem (nenhum lote, nenhum plano)
SEM_PRODUCAO = frozenset({"etimologia_blocos", "sinonimos_blocos", "terminologia_blocos", "remissiologia"})
POR_CARD: dict[str, CardReceita] = {c.id: c for c in RECEITAS}
_TODOS = tuple(c.id for c in RECEITAS)

ARRANJOS: tuple[Arranjo, ...] = (
    Arranjo("compreensao_blocos", "Compreensão", _TODOS),
    Arranjo("caderno_blocos", "Caderno: os blocos", _TODOS, tipo="caderno"),
    # o MEGACONS de hoje (CadernoView/megacons.py): vitrines e busca; só declarado nesta fase
    Arranjo("megacons", "MEGACONS", ("vitrine_verbetes", "vitrine_pensatas", "busca_lexica"), tipo="megacons"),
)
POR_ARRANJO: dict[str, Arranjo] = {a.id: a for a in ARRANJOS}
