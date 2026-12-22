"""Os radicais (app/radicais.py): cada corte com os casos que o motivam."""
from app import radicais
from app.textutil import norm


def test_flexao_guarda_os_acentos_e_tira_genero_e_numero():
    assert radicais.flexao("lúcida") == "lúcid"
    assert radicais.flexao("lúcidos") == "lúcid"
    assert radicais.flexao("projeção") == "projeç"
    assert radicais.flexao("consciencial") == "consciencia"
    assert radicais.flexao("conscin") == "conscin"


def test_corte_casa_titulos_sem_pegar_palavras_demais():
    assert radicais.corte(norm("proéxis"), 5) == "proex"  # casa «Proexologia»
    assert radicais.corte(norm("recéxis"), 5) == "recex"
    assert radicais.corte("recin", 5) == "recin"  # não casa «Reciclofilia»
    assert radicais.corte("assediadores", 4) == "assediador"


def test_derivado_junta_as_flexoes_de_um_derivado():
    assert radicais.derivado("assediadores") == radicais.derivado("assediador") == "assediador"
    assert radicais.derivado("lucida") == radicais.derivado("lucido") == "lucid"


def test_derivacional_tira_o_sufixo_do_catalogo():
    assert radicais.derivacional("assediadores") == "assed"
    assert radicais.derivacional("projecao") == "proje"  # o mínimo de letras: «proj» pegaria demais
    assert radicais.derivacional("decantacao") == "decant"
    assert radicais.derivacional("proexis") == ""  # sem sufixo do catálogo
    assert radicais.derivacional("mental") == ""  # «ment» é curto demais


def test_comum_pelas_variantes_ou_pelo_sufixo():
    assert radicais.comum("proexis", ["proexologia", "proexista"]) == "proex"
    assert radicais.comum("assedio", ["assedios", "assediologia"]) == "assed"
    assert radicais.comum("lucida", []) == "lucid"
    assert radicais.comum("tenepes", []) == "tenepes"


def test_temas_do_tesauro():
    assert radicais.temas("proexis", 5) == ["proexis", "proex"]
    assert radicais.temas("lucida", 5) == ["lucida", "lucid"]
    assert radicais.temas("recin", 5) == ["recin"]


def test_com_prefixo_guarda_o_prefixo_do_termo():
    casos = {"dessoma": "dessom", "dessomatologia": "dessomat", "cosmoética": "cosmoet", "governante": "govern",
             "complicador": "complic", "taxologia": "taxo", "soma": "soma"}
    assert {t: radicais.com_prefixo(t) for t in casos} == casos


def test_da_familia_separa_a_familia_do_termo_da_palavra_sem_o_prefixo():
    dentro = [("dessoma", "dessomática"), ("dessoma", "Segunda Dessoma"), ("dessoma", "pós-dessomático"),
              ("cosmoética", "anticosmoético"), ("grupocarmologia", "grupocarma"), ("complicador", "complicar")]
    fora = [("dessoma", "ressoma"), ("dessoma", "soma"), ("dessoma", "Macrossoma Idiota"),
            ("holopensene", "autopensenidade"), ("psicossoma", "somatologia")]
    assert [p for p in dentro if not radicais.da_familia(*p)] == []
    assert [p for p in fora if radicais.da_familia(*p)] == []
    assert radicais.da_familia("recuperação de cons", "recuperar os cons")  # a locução tem a regra dela
