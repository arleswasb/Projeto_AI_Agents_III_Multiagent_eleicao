"""Testes das ferramentas de candidato, município, voto cruzado e seções atípicas."""
import pytest

from eleicao_ma import tools


def test_resultado_candidatos_estado():
    r = tools.resultado_candidatos(cargo="Governador")
    assert r["vencedor"] == "CADU DE LULA"
    assert r["candidatos"][0] == {
        "candidato": "CADU DE LULA",
        "partido": "PT",
        "votos": 1073024,
        "percentual_validos": 50.77,
    }
    assert r["candidatos"][1]["votos"] == 1040399
    assert r["diferenca_votos"] == 32625
    assert r["votos_validos"] == 2113423
    assert r["brancos"] == 35873
    assert r["nulos"] == 80214


def test_resultado_candidatos_fecha_com_total_por_tipo():
    for cargo in tools.CARGOS:
        r = tools.resultado_candidatos(cargo=cargo)
        total = tools.total_por_tipo(cargo=cargo)["total_votos"]
        assert r["votos_validos"] + r["brancos"] + r["nulos"] == total


def test_resultado_candidatos_municipio_sem_acento():
    r = tools.resultado_candidatos(cargo="Governador", municipio="mossoro")
    assert r["vencedor"] == "ALLYSON"
    assert r["candidatos"][0]["votos"] == 95118
    assert r["candidatos"][1]["votos"] == 60085


def test_resultado_candidatos_zona():
    r = tools.resultado_candidatos(cargo="Presidente", zona="3")
    assert r["vencedor"] == "LULA"
    assert r["candidatos"][0]["votos"] == 54553


@pytest.mark.parametrize(
    "kwargs, trecho",
    [
        ({}, "cargo é obrigatório"),
        ({"cargo": "Senador"}, "inválido"),
        ({"cargo": "Governador", "municipio": "Xique"}, "não encontrado"),
        ({"cargo": "Governador", "zona": "abc"}, "inválido"),
        ({"cargo": "Governador", "zona": 9999}, "não encontrada"),
    ],
)
def test_resultado_candidatos_erros(kwargs, trecho):
    assert trecho in tools.resultado_candidatos(**kwargs)["error"]


def test_ranking_municipios_abstencao():
    r = tools.ranking_municipios(metrica="abstencao_pct", top_n=3)
    assert r["total_municipios"] == 167
    assert [m["municipio"] for m in r["municipios"]] == [
        "PEDRO AVELINO",
        "JOÃO DIAS",
        "GALINHOS",
    ]
    assert r["municipios"][0]["valor"] == 27.68


def test_ranking_municipios_ordem_asc():
    r = tools.ranking_municipios(metrica="sem_biometria_pct", ordem="asc", top_n=1)
    assert r["municipios"][0]["municipio"] == "CORONEL EZEQUIEL"
    assert r["municipios"][0]["valor"] == 3.16


def test_ranking_municipios_por_candidato():
    r = tools.ranking_municipios(
        metrica="votos_candidato_pct", cargo="Governador", candidato="allyson", top_n=1
    )
    assert r["candidato"] == "ALLYSON"
    assert r["municipios"][0] == {
        "municipio": "GROSSOS",
        "valor": 71.68,
        "aptos": 9558,
        "votos_candidato": 5720,
        "votos_validos": 7980,
    }


@pytest.mark.parametrize(
    "kwargs, trecho",
    [
        ({}, "metrica"),
        ({"metrica": "renda"}, "metrica"),
        ({"metrica": "abstencao_pct", "ordem": "maior"}, "ordem"),
        ({"metrica": "abstencao_pct", "top_n": 0}, "top_n"),
        ({"metrica": "votos_candidato_pct"}, "exige cargo e candidato"),
        (
            {"metrica": "votos_candidato_pct", "cargo": "Presidente", "candidato": "Ciro"},
            "Candidatos: FLAVIO BOLSONARO, LULA",
        ),
    ],
)
def test_ranking_municipios_erros(kwargs, trecho):
    assert trecho in tools.ranking_municipios(**kwargs)["error"]


def test_voto_cruzado_estado():
    r = tools.voto_cruzado()
    assert r["secoes_analisadas"] == 8060
    assert r["secoes_cruzadas"] == 3830
    assert r["percentual"] == 47.52
    assert r["combinacoes"]["LULA + ALLYSON"] == 3270
    assert len(r["secoes"]) == 5
    assert r["secoes"][0]["zona"] == 34 and r["secoes"][0]["secao"] == 228


def test_voto_cruzado_municipio():
    r = tools.voto_cruzado(municipio="Mossoró", top_n=2)
    assert r["secoes_analisadas"] == 563
    assert r["secoes_cruzadas"] == 553
    assert len(r["secoes"]) == 2


def test_voto_cruzado_erros():
    assert "não encontrado" in tools.voto_cruzado(municipio="Xique")["error"]
    assert "top_n" in tools.voto_cruzado(top_n=-1)["error"]


def test_secoes_atipicas_unanimidade():
    r = tools.secoes_atipicas(criterio="unanimidade", top_n=1)
    assert r["total_secoes"] == 8115
    assert r["secoes"][0] == {
        "zona": 62,
        "secao": 96,
        "municipio": "POÇO BRANCO",
        "cargo": "Presidente",
        "candidato": "LULA",
        "percentual_validos": 96.22,
    }


def test_secoes_atipicas_abstencao():
    s = tools.secoes_atipicas(criterio="abstencao", top_n=1)["secoes"][0]
    assert (s["zona"], s["secao"], s["municipio"]) == (42, 67, "PARANÁ")
    assert (s["aptos"], s["abstencoes"], s["abstencao_pct"]) == (301, 114, 37.87)
    assert s["agregada"] is False


def test_secoes_atipicas_encerramento():
    s = tools.secoes_atipicas(criterio="encerramento_tardio", top_n=1)["secoes"][0]
    assert s == {
        "zona": 9,
        "secao": 115,
        "municipio": "TIBAU DO SUL",
        "encerramento": "2026-10-25 19:02:01",
    }


def test_secoes_atipicas_erros():
    assert "criterio" in tools.secoes_atipicas()["error"]
    assert "criterio" in tools.secoes_atipicas(criterio="cor")["error"]


def test_functions_registra_as_novas():
    for nome in (
        "resultado_candidatos",
        "ranking_municipios",
        "voto_cruzado",
        "secoes_atipicas",
    ):
        assert nome in tools.FUNCTIONS


def test_search_secoes_padrao_inalterado():
    r = tools.search_secoes(tipo_voto="Nulo", cargo="Presidente", top_n=3)
    assert r["resumo"].endswith("Abaixo, as 3 com mais votos.")
    assert set(r["secoes"][0]) == {"ZONA_N", "SECAO_N", "NM_MUNICIPIO", "QT_VOTOS_N"}
    assert (r["secoes"][0]["ZONA_N"], r["secoes"][0]["SECAO_N"]) == (25, 105)
    assert r["secoes"][0]["QT_VOTOS_N"] == 26


def test_search_secoes_por_municipio_e_abstencoes():
    r = tools.search_secoes(municipio="natal", ordenar_por="abstencoes", top_n=3)
    pares = [(s["ZONA_N"], s["SECAO_N"], s["ABSTENCOES"]) for s in r["secoes"]]
    assert pares == [(4, 443, 127), (3, 312, 114), (3, 379, 114)]
    assert r["filtros_aplicados"]["municipio"] == "natal"
    assert "abstencoes" in r["resumo"]


def test_search_secoes_ordem_asc():
    r = tools.search_secoes(zona=3, ordenar_por="comparecimento", ordem="asc", top_n=1)
    s = r["secoes"][0]
    assert (s["ZONA_N"], s["SECAO_N"], s["COMPARECIMENTO"]) == (3, 399, 245)


def test_search_secoes_erros_novos():
    assert "ordenar_por" in tools.search_secoes(ordenar_por="idade")["error"]
    assert "ordem" in tools.search_secoes(ordem="maior")["error"]
    assert "nenhuma seção" in tools.search_secoes(municipio="Xique")["error"]


def test_total_por_tipo_avisa_que_e_somatorio():
    assert "somatório" in tools.total_por_tipo.__doc__
    assert "search_secoes" in tools.total_por_tipo.__doc__
