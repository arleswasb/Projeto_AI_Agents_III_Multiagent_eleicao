# Plano 1 — Ferramentas novas, trilhas e reexecução

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar aos agentes 4 ferramentas novas e 12 perguntas novas, gravar a trilha de cada execução e reexecutar o benchmark em `results/v3/`, produzindo os dados de que o site precisa.

**Architecture:** As ferramentas continuam funções pandas puras em `tools.py`, expostas pelo FastMCP. Um gravador baseado em `ContextVar` (`trace.py`) recebe eventos dos pontos em que o código já contabiliza chamadas. `evaluate.py` ganha as etapas `run` (agentes + checagem automática + trilhas, sem Groq) e `judge` (juiz LLM sobre as respostas salvas).

**Tech Stack:** Python 3.12, pandas, LangGraph 1.2.20, CrewAI, FastMCP 4.1.4, pytest, Ollama `qwen3:8b`.

**Escopo:** este plano cobre os itens 1–4 e 8 da "Ordem de implementação" da spec
(`docs/superpowers/specs/2026-12-07-dashboard-github-pages-design.md`). O site
(itens 5–7) fica no Plano 2, escrito depois que as trilhas reais existirem, porque
o desenho da Arena depende do detalhe que o CrewAI de fato expõe.

## Global Constraints

- Não alterar `results/*.csv`, `results/ambiente.json` nem os PNGs existentes (resultados do PR #3). A nova rodada vai para `results/v3/`.
- As 20 perguntas `Q01`–`Q20` de `data/perguntas.json` não mudam de texto, gabarito ou ordem; só ganham `"conjunto": "nucleo"`.
- Valores padrão dos parâmetros novos preservam o comportamento atual das ferramentas existentes.
- Toda ferramenta devolve `dict`; entrada inválida ou recorte vazio devolve `{"error": "..."}`.
- Sem gravador ativo, as funções de `trace.py` são no-op.
- Mensagens, docstrings e nomes em português, como no restante do código.
- Rodar comandos a partir da raiz do repositório, com `.venv/bin/python`.
- Não fazer `git push`. Commits locais na branch `feat/dashboard-github-pages`, terminando com `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Estrutura de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `src/eleicao_ma/tools.py` (modificar) | 4 ferramentas novas, auxiliares, `search_secoes` estendida |
| `src/eleicao_ma/mcp_server.py` (modificar) | Expor as 4 novas e os parâmetros novos |
| `src/eleicao_ma/prompts.py`, `arq_b_supervisor.py`, `crew_arqs.py` (modificar) | Descrever e distribuir as ferramentas novas |
| `data/perguntas.json` (modificar) | `conjunto` + `Q21`–`Q32` |
| `src/eleicao_ma/trace.py` (criar) | Gravador de trilha |
| `src/eleicao_ma/utils.py`, `arq_a_gerador_verificador.py`, `systems.py` (modificar) | Emitir eventos e devolver `trilha` |
| `src/eleicao_ma/evaluate.py` (modificar) | `checar_automatico`, etapas `run`/`judge`, gravação das trilhas |
| `tests/test_novas_ferramentas.py`, `tests/test_trace.py` (criar) | Testes das unidades novas |
| `tests/test_mcp_server.py`, `tests/test_judge_and_eval.py` (modificar) | Cobrir servidor, perguntas e etapas |
| `results/v3/` (gerado) | CSVs, `ambiente.json`, `trilhas/` |

---

### Task 1: Quatro ferramentas novas em `tools.py`

**Files:**
- Modify: `src/eleicao_ma/tools.py`
- Test: `tests/test_novas_ferramentas.py` (criar)

**Interfaces:**
- Consumes: `bu`, `_validar_cargo`, `_clean_opt`, `_parse_int` (já existem em `tools.py`/`data.py`).
- Produces:
  - `_norm(texto) -> str`, `_validar_ordem(ordem) -> (str|None, dict|None)`, `_validar_top_n(top_n) -> (int|None, dict|None)`
  - `SECOES: pd.DataFrame` — uma linha por seção, colunas `ZONA_N, SECAO_N, NM_MUNICIPIO, MUNICIPIO_NORM, APTOS, COMPARECIMENTO, ABSTENCOES, SEM_BIOMETRIA, AGREGADA, DT_ENCERRAMENTO`
  - `resultado_candidatos(cargo=None, municipio=None, zona=None) -> dict`
  - `ranking_municipios(metrica=None, cargo=None, candidato=None, ordem="desc", top_n=5) -> dict`
  - `voto_cruzado(municipio=None, zona=None, top_n=5) -> dict`
  - `secoes_atipicas(criterio=None, top_n=5) -> dict`

- [ ] **Step 1: Preparar o ambiente e registrar a linha de base**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirement.txt
.venv/bin/python -m pip install -q --target servidor_libs -r requirements-servidor.txt
.venv/bin/python -m pytest -q
```

Expected: todos os testes passam. Anote a contagem (`N passed`); ela é a linha de base das próximas tarefas. Se algum teste já falhar antes de qualquer mudança, pare e reporte.

- [ ] **Step 2: Escrever os testes que falham**

Criar `tests/test_novas_ferramentas.py`:

```python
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
```

- [ ] **Step 3: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_novas_ferramentas.py -q`
Expected: FAIL com `AttributeError: module 'eleicao_ma.tools' has no attribute 'resultado_candidatos'`.

- [ ] **Step 4: Implementar**

Em `src/eleicao_ma/tools.py`:

(a) No topo, acrescentar o import:

```python
import unicodedata
```

(b) Logo depois da função `_validar_cargo`, inserir o bloco de auxiliares:

```python
METRICAS_MUNICIPIO = (
    "comparecimento_pct",
    "abstencao_pct",
    "sem_biometria_pct",
    "votos_candidato_pct",
)
CRITERIOS_ATIPICAS = ("unanimidade", "abstencao", "encerramento_tardio")
ORDENS = ("desc", "asc")


def _norm(texto):
    """Maiúsculas sem acento, para comparar nomes de município e candidato."""
    sem = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sem.upper().split())


def _validar_ordem(ordem):
    ordem = _clean_opt(ordem) or "desc"
    if ordem not in ORDENS:
        return None, {"error": f"ordem '{ordem}' inválida. Use 'desc' ou 'asc'."}
    return ordem, None


def _validar_top_n(top_n):
    top_n = _clean_opt(top_n)
    if top_n is None:
        return 5, None
    n, err = _parse_int(top_n, "top_n")
    if err:
        return None, err
    if n <= 0:
        return None, {
            "error": f"top_n '{top_n}' inválido. Use um número inteiro maior que zero."
        }
    return n, None


def _montar_secoes():
    """Uma linha por seção, com os campos que se repetem em cada linha de voto."""
    s = bu.drop_duplicates(subset=["ZONA_N", "SECAO_N"]).copy()
    for destino, origem in (
        ("APTOS", "QT_APTOS"),
        ("COMPARECIMENTO", "QT_COMPARECIMENTO"),
        ("ABSTENCOES", "QT_ABSTENCOES"),
        ("SEM_BIOMETRIA", "QT_ELEI_BIOM_SEM_HABILITACAO"),
    ):
        s[destino] = pd.to_numeric(s[origem], errors="coerce").fillna(0).astype(int)
    s["MUNICIPIO_NORM"] = s["NM_MUNICIPIO"].map(_norm)
    return s[
        [
            "ZONA_N",
            "SECAO_N",
            "NM_MUNICIPIO",
            "MUNICIPIO_NORM",
            "APTOS",
            "COMPARECIMENTO",
            "ABSTENCOES",
            "SEM_BIOMETRIA",
            "AGREGADA",
            "DT_ENCERRAMENTO",
        ]
    ].reset_index(drop=True)


# Não acrescente colunas a `bu`: o resource eleicao-RN://schema lista bu.columns.
_MUN_NORM = bu["NM_MUNICIPIO"].map(_norm)
_BU_NORM = bu.assign(MUNICIPIO_NORM=_MUN_NORM)
SECOES = _montar_secoes()
NOMINAIS = _BU_NORM[_BU_NORM.DS_TIPO_VOTAVEL == "Nominal"]


def _recorte(df, municipio=None, zona=None):
    """Filtra por município (sem acento/caixa) e/ou zona. Exige a coluna MUNICIPIO_NORM."""
    municipio = _clean_opt(municipio)
    zona = _clean_opt(zona)
    if municipio is not None:
        df = df[df["MUNICIPIO_NORM"] == _norm(municipio)]
        if df.empty:
            return None, {"error": f"município '{municipio}' não encontrado no arquivo"}
    if zona is not None:
        z, err = _parse_int(zona, "zona")
        if err:
            return None, err
        df = df[df["ZONA_N"] == z]
        if df.empty:
            return None, {"error": f"zona {z} não encontrada com esses filtros"}
    return df, None


def _achar_candidato(cargo, candidato):
    """Resolve o nome digitado para o NM_VOTAVEL do cargo; o erro lista os candidatos."""
    nomes = sorted(NOMINAIS[NOMINAIS.DS_CARGO_PERGUNTA == cargo]["NM_VOTAVEL"].unique())
    alvo = _norm(candidato)
    exatos = [n for n in nomes if _norm(n) == alvo]
    if exatos:
        return exatos[0], None
    parciais = [n for n in nomes if alvo and alvo in _norm(n)]
    if len(parciais) == 1:
        return parciais[0], None
    return None, {
        "error": (
            f"candidato '{candidato}' não encontrado para {cargo}. "
            f"Candidatos: {', '.join(nomes)}."
        )
    }


def _vencedores_por_secao():
    """Por seção e cargo: mais votado, partido, % dos válidos e margem em p.p."""
    v = NOMINAIS.groupby(
        ["ZONA_N", "SECAO_N", "DS_CARGO_PERGUNTA", "NM_VOTAVEL", "SG_PARTIDO"],
        as_index=False,
    )["QT_VOTOS_N"].sum()
    chave = ["ZONA_N", "SECAO_N", "DS_CARGO_PERGUNTA"]
    v["VALIDOS"] = v.groupby(chave)["QT_VOTOS_N"].transform("sum")
    v["PCT"] = 100 * v["QT_VOTOS_N"] / v["VALIDOS"]
    v = v.sort_values("QT_VOTOS_N", ascending=False)
    g = v.groupby(chave)
    topo = g.head(1).set_index(chave)
    segundo_pct = g["PCT"].apply(lambda s: s.iloc[1] if len(s) > 1 else 0.0)
    topo["MARGEM_PP"] = topo["PCT"] - segundo_pct.reindex(topo.index)
    return topo[["NM_VOTAVEL", "SG_PARTIDO", "PCT", "MARGEM_PP"]]


VENCEDORES = _vencedores_por_secao()
```

(c) Imediatamente antes de `FUNCTIONS = {`, inserir as quatro ferramentas:

```python
def resultado_candidatos(cargo=None, municipio=None, zona=None):
    """Votos e % dos válidos por candidato de um cargo, no estado, município ou zona."""
    cargo, err = _validar_cargo(cargo)
    if err:
        return err
    if cargo is None:
        return {"error": "cargo é obrigatório. Use 'Governador' ou 'Presidente'."}
    r, err = _recorte(_BU_NORM[_BU_NORM.DS_CARGO_PERGUNTA == cargo], municipio, zona)
    if err:
        return err

    nom = (
        r[r.DS_TIPO_VOTAVEL == "Nominal"]
        .groupby(["NM_VOTAVEL", "SG_PARTIDO"])["QT_VOTOS_N"]
        .sum()
        .sort_values(ascending=False)
    )
    validos = int(nom.sum())
    candidatos = [
        {
            "candidato": nome,
            "partido": partido,
            "votos": int(v),
            "percentual_validos": round(100 * v / validos, 2) if validos else None,
        }
        for (nome, partido), v in nom.items()
    ]
    empate = len(candidatos) > 1 and candidatos[0]["votos"] == candidatos[1]["votos"]
    return {
        "cargo": cargo,
        "filtros": {"municipio": _clean_opt(municipio), "zona": _clean_opt(zona)},
        "candidatos": candidatos,
        "votos_validos": validos,
        "brancos": int(r[r.DS_TIPO_VOTAVEL == "Branco"]["QT_VOTOS_N"].sum()),
        "nulos": int(r[r.DS_TIPO_VOTAVEL == "Nulo"]["QT_VOTOS_N"].sum()),
        "vencedor": None if empate or not candidatos else candidatos[0]["candidato"],
        "diferenca_votos": (
            candidatos[0]["votos"] - candidatos[1]["votos"]
            if len(candidatos) > 1
            else None
        ),
    }


def ranking_municipios(metrica=None, cargo=None, candidato=None, ordem="desc", top_n=5):
    """Ranking de municípios por comparecimento, abstenção, biometria ou votação de um candidato."""
    metrica = _clean_opt(metrica)
    if metrica not in METRICAS_MUNICIPIO:
        return {
            "error": (
                f"metrica '{metrica}' inválida. "
                f"Use uma de: {', '.join(METRICAS_MUNICIPIO)}."
            )
        }
    ordem, err = _validar_ordem(ordem)
    if err:
        return err
    n, err = _validar_top_n(top_n)
    if err:
        return err

    m = SECOES.groupby("NM_MUNICIPIO")[
        ["APTOS", "COMPARECIMENTO", "ABSTENCOES", "SEM_BIOMETRIA"]
    ].sum()
    nome = None
    if metrica == "votos_candidato_pct":
        cargo, err = _validar_cargo(cargo)
        if err:
            return err
        if cargo is None or _clean_opt(candidato) is None:
            return {"error": "votos_candidato_pct exige cargo e candidato."}
        nome, err = _achar_candidato(cargo, candidato)
        if err:
            return err
        nom = NOMINAIS[NOMINAIS.DS_CARGO_PERGUNTA == cargo]
        validos = nom.groupby("NM_MUNICIPIO")["QT_VOTOS_N"].sum()
        dele = nom[nom.NM_VOTAVEL == nome].groupby("NM_MUNICIPIO")["QT_VOTOS_N"].sum()
        m["VOTOS_CANDIDATO"] = dele.reindex(m.index).fillna(0).astype(int)
        m["VOTOS_VALIDOS"] = validos.reindex(m.index).fillna(0).astype(int)
        m["VALOR"] = 100 * m["VOTOS_CANDIDATO"] / m["VOTOS_VALIDOS"]
    else:
        coluna = {
            "comparecimento_pct": "COMPARECIMENTO",
            "abstencao_pct": "ABSTENCOES",
            "sem_biometria_pct": "SEM_BIOMETRIA",
        }[metrica]
        m["VALOR"] = 100 * m[coluna] / m["APTOS"]

    m = m.sort_values(["VALOR", "APTOS"], ascending=[ordem == "asc", False]).head(n)
    municipios = []
    for mun, linha in m.iterrows():
        item = {
            "municipio": mun,
            "valor": round(float(linha["VALOR"]), 2),
            "aptos": int(linha["APTOS"]),
        }
        if nome is not None:
            item["votos_candidato"] = int(linha["VOTOS_CANDIDATO"])
            item["votos_validos"] = int(linha["VOTOS_VALIDOS"])
        municipios.append(item)
    return {
        "metrica": metrica,
        "ordem": ordem,
        "cargo": cargo if nome else None,
        "candidato": nome,
        "total_municipios": int(SECOES["NM_MUNICIPIO"].nunique()),
        "municipios": municipios,
    }


def voto_cruzado(municipio=None, zona=None, top_n=5):
    """Seções em que os mais votados para Presidente e Governador são de partidos diferentes."""
    n, err = _validar_top_n(top_n)
    if err:
        return err
    secoes, err = _recorte(SECOES, municipio, zona)
    if err:
        return err

    chaves = pd.MultiIndex.from_frame(secoes[["ZONA_N", "SECAO_N"]])
    pres = VENCEDORES.xs("Presidente", level="DS_CARGO_PERGUNTA").reindex(chaves)
    gov = VENCEDORES.xs("Governador", level="DS_CARGO_PERGUNTA").reindex(chaves)
    t = pd.DataFrame(
        {
            "ZONA_N": secoes["ZONA_N"].values,
            "SECAO_N": secoes["SECAO_N"].values,
            "NM_MUNICIPIO": secoes["NM_MUNICIPIO"].values,
            "PRESIDENTE": pres["NM_VOTAVEL"].values,
            "P_PARTIDO": pres["SG_PARTIDO"].values,
            "P_MARGEM": pres["MARGEM_PP"].values,
            "GOVERNADOR": gov["NM_VOTAVEL"].values,
            "G_PARTIDO": gov["SG_PARTIDO"].values,
            "G_MARGEM": gov["MARGEM_PP"].values,
        }
    ).dropna(subset=["PRESIDENTE", "GOVERNADOR"])
    t = t[(t["P_MARGEM"] > 0) & (t["G_MARGEM"] > 0)]  # empate não tem mais votado
    cruz = t[t["P_PARTIDO"] != t["G_PARTIDO"]].copy()
    cruz["DIVERGENCIA_PP"] = cruz["P_MARGEM"] + cruz["G_MARGEM"]
    combos = (cruz["PRESIDENTE"] + " + " + cruz["GOVERNADOR"]).value_counts().to_dict()
    top = cruz.sort_values("DIVERGENCIA_PP", ascending=False).head(n)
    return {
        "filtros": {"municipio": _clean_opt(municipio), "zona": _clean_opt(zona)},
        "secoes_analisadas": int(len(t)),
        "secoes_cruzadas": int(len(cruz)),
        "percentual": round(100 * len(cruz) / len(t), 2) if len(t) else None,
        "combinacoes": {k: int(v) for k, v in combos.items()},
        "secoes": [
            {
                "zona": int(l.ZONA_N),
                "secao": int(l.SECAO_N),
                "municipio": l.NM_MUNICIPIO,
                "presidente": l.PRESIDENTE,
                "margem_presidente_pp": round(float(l.P_MARGEM), 2),
                "governador": l.GOVERNADOR,
                "margem_governador_pp": round(float(l.G_MARGEM), 2),
            }
            for l in top.itertuples()
        ],
    }


def secoes_atipicas(criterio=None, top_n=5):
    """Seções fora do padrão: quase unanimidade, abstenção extrema ou encerramento tardio."""
    criterio = _clean_opt(criterio)
    if criterio not in CRITERIOS_ATIPICAS:
        return {
            "error": (
                f"criterio '{criterio}' inválido. "
                f"Use um de: {', '.join(CRITERIOS_ATIPICAS)}."
            )
        }
    n, err = _validar_top_n(top_n)
    if err:
        return err

    if criterio == "unanimidade":
        v = VENCEDORES.reset_index().sort_values("PCT", ascending=False).head(n)
        mun = SECOES.set_index(["ZONA_N", "SECAO_N"])["NM_MUNICIPIO"]
        secoes = [
            {
                "zona": int(l.ZONA_N),
                "secao": int(l.SECAO_N),
                "municipio": mun.loc[(l.ZONA_N, l.SECAO_N)],
                "cargo": l.DS_CARGO_PERGUNTA,
                "candidato": l.NM_VOTAVEL,
                "percentual_validos": round(float(l.PCT), 2),
            }
            for l in v.itertuples()
        ]
    elif criterio == "abstencao":
        s = SECOES[SECOES["APTOS"] > 0].assign(
            PCT=lambda d: 100 * d["ABSTENCOES"] / d["APTOS"]
        )
        s = s.sort_values("PCT", ascending=False).head(n)
        secoes = [
            {
                "zona": int(l.ZONA_N),
                "secao": int(l.SECAO_N),
                "municipio": l.NM_MUNICIPIO,
                "aptos": int(l.APTOS),
                "abstencoes": int(l.ABSTENCOES),
                "abstencao_pct": round(float(l.PCT), 2),
                "agregada": bool(l.AGREGADA),
            }
            for l in s.itertuples()
        ]
    else:
        s = SECOES.sort_values("DT_ENCERRAMENTO", ascending=False).head(n)
        secoes = [
            {
                "zona": int(l.ZONA_N),
                "secao": int(l.SECAO_N),
                "municipio": l.NM_MUNICIPIO,
                "encerramento": l.DT_ENCERRAMENTO,
            }
            for l in s.itertuples()
        ]
    return {"criterio": criterio, "total_secoes": int(len(SECOES)), "secoes": secoes}
```

(d) Em `FUNCTIONS`, acrescentar as quatro entradas; em `__all__`, os quatro nomes:

```python
    "resultado_candidatos": resultado_candidatos,
    "ranking_municipios": ranking_municipios,
    "voto_cruzado": voto_cruzado,
    "secoes_atipicas": secoes_atipicas,
```

- [ ] **Step 5: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_novas_ferramentas.py -q`
Expected: todos passam.

Run: `.venv/bin/python -m pytest -q`
Expected: linha de base + os testes novos, nenhum a menos.

- [ ] **Step 6: Commit**

```bash
git add src/eleicao_ma/tools.py tests/test_novas_ferramentas.py
git commit -m "feat: ferramentas de candidato, municipio, voto cruzado e secoes atipicas"
```

---

### Task 2: `search_secoes` com município e ordenação; `total_por_tipo` sem ambiguidade

**Files:**
- Modify: `src/eleicao_ma/tools.py` (função `search_secoes`, docstring de `total_por_tipo`)
- Test: `tests/test_novas_ferramentas.py`

**Interfaces:**
- Consumes: `_norm`, `_MUN_NORM`, `_validar_ordem`, `SECOES` (Task 1).
- Produces: `search_secoes(tipo_voto=None, zona=None, cargo=None, min_votos=None, top_n=5, municipio=None, ordenar_por="votos", ordem="desc") -> dict`. `ordenar_por` em `votos`, `abstencoes`, `comparecimento`, `sem_biometria`.

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar ao fim de `tests/test_novas_ferramentas.py`:

```python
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
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_novas_ferramentas.py -q -k "search_secoes or total_por_tipo"`
Expected: `test_search_secoes_padrao_inalterado` passa (protege o comportamento atual); os outros quatro falham com `TypeError: search_secoes() got an unexpected keyword argument` ou `AssertionError`.

- [ ] **Step 3: Implementar**

(a) Trocar a docstring de `total_por_tipo` por:

```python
    """Devolve só o somatório de votos de um tipo (um número), opcionalmente por cargo.

    Não lista nem ranqueia seções: para "qual seção tem mais votos", use search_secoes.
    """
```

(b) Acrescentar, junto de `ORDENS` (bloco de auxiliares da Task 1):

```python
ORDENACOES = {
    "votos": "QT_VOTOS_N",
    "abstencoes": "ABSTENCOES",
    "comparecimento": "COMPARECIMENTO",
    "sem_biometria": "SEM_BIOMETRIA",
}
```

(c) Substituir a função `search_secoes` inteira por:

```python
def search_secoes(
    tipo_voto=None,
    zona=None,
    cargo=None,
    min_votos=None,
    top_n=5,
    municipio=None,
    ordenar_por="votos",
    ordem="desc",
):
    """Busca seções por tipo de voto, zona, município, cargo e mínimo de votos, e as ordena."""
    tipo_voto = _clean_opt(tipo_voto)
    zona = _clean_opt(zona)
    cargo = _clean_opt(cargo)
    min_votos = _clean_opt(min_votos)
    top_n = _clean_opt(top_n)
    municipio = _clean_opt(municipio)
    ordenar_por = _clean_opt(ordenar_por) or "votos"

    # tolerância: se cargo recebeu um tipo de voto, move para tipo_voto
    if cargo in TIPOS:
        if tipo_voto is None:
            tipo_voto = cargo
        cargo = None

    cargo, err = _validar_cargo(cargo)
    if err:
        return err
    tipo_voto, err = _validar_tipo_voto(tipo_voto)
    if err:
        return err
    if ordenar_por not in ORDENACOES:
        return {
            "error": (
                f"ordenar_por '{ordenar_por}' inválido. "
                f"Use um de: {', '.join(ORDENACOES)}."
            )
        }
    ordem, err = _validar_ordem(ordem)
    if err:
        return err

    if top_n is None:
        top_n_int = 5
    else:
        top_n_int, err = _parse_int(top_n, "top_n")
        if err:
            return err
        if top_n_int <= 0:
            return {
                "error": (
                    f"top_n '{top_n}' inválido. "
                    "Use um número inteiro maior que zero."
                )
            }

    r = bu.copy()
    if tipo_voto is not None:
        r = r[r.DS_TIPO_VOTAVEL == tipo_voto]
    if zona is not None:
        zona_n, err = _parse_int(zona, "zona")
        if err:
            return err
        if zona_n <= 0:
            return {
                "error": (
                    f"zona {zona_n} não existe. "
                    "Omita o parâmetro zona para buscar em todas as zonas."
                )
            }
        r = r[r["ZONA_N"] == zona_n]
    if municipio is not None:
        r = r[_MUN_NORM.reindex(r.index) == _norm(municipio)]
    if cargo is not None:
        r = r[r.DS_CARGO_PERGUNTA == cargo]
    if min_votos is not None:
        mv, err = _parse_int(min_votos, "min_votos")
        if err:
            return err
        if mv < 0:
            return {
                "error": (
                    f"min_votos '{min_votos}' inválido. "
                    "Use um número inteiro maior ou igual a zero."
                )
            }
        r = r[r["QT_VOTOS_N"] >= mv]

    if r.empty:
        return {"error": "nenhuma seção encontrada com esses filtros"}

    agg = r.groupby(["ZONA_N", "SECAO_N", "NM_MUNICIPIO"], as_index=False)[
        "QT_VOTOS_N"
    ].sum()
    padrao = ordenar_por == "votos" and ordem == "desc"
    if padrao:
        # Mantém exatamente a ordenação original, inclusive o desempate.
        agg = agg.sort_values("QT_VOTOS_N", ascending=False)
        resumo = f"Abaixo, as {min(top_n_int, len(agg))} com mais votos."
    else:
        coluna = ORDENACOES[ordenar_por]
        if coluna != "QT_VOTOS_N":
            agg = agg.merge(
                SECOES[["ZONA_N", "SECAO_N", coluna]],
                on=["ZONA_N", "SECAO_N"],
                how="left",
            )
        agg = agg.sort_values(
            [coluna, "ZONA_N", "SECAO_N"], ascending=[ordem == "asc", True, True]
        )
        resumo = (
            f"Abaixo, as {min(top_n_int, len(agg))} primeiras "
            f"ordenadas por {ordenar_por} ({ordem})."
        )
    top = agg.head(top_n_int)

    return {
        "total_found": len(agg),
        "resumo": f"{len(agg)} seções atendem ao filtro. {resumo}",
        "filtros_aplicados": {
            "tipo_voto": tipo_voto,
            "zona": zona,
            "municipio": municipio,
            "cargo": cargo,
            "min_votos": min_votos,
            "ordenar_por": ordenar_por,
            "ordem": ordem,
        },
        "secoes": top.to_dict(orient="records"),
    }
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -q`
Expected: tudo passa, incluindo `tests/test_mcp_server.py` e `tests/test_arqs.py` (comportamento padrão preservado). Se algum teste existente comparar `filtros_aplicados` por igualdade exata, ajuste-o para verificar só as chaves que ele já verificava; não remova as chaves novas.

- [ ] **Step 5: Commit**

```bash
git add src/eleicao_ma/tools.py tests/test_novas_ferramentas.py
git commit -m "feat: search_secoes filtra por municipio e ordena por outras metricas"
```

---

### Task 3: Expor no servidor MCP e entregar aos agentes

**Files:**
- Modify: `src/eleicao_ma/mcp_server.py`, `src/eleicao_ma/prompts.py`, `src/eleicao_ma/arq_b_supervisor.py`, `src/eleicao_ma/crew_arqs.py`
- Test: `tests/test_mcp_server.py`

**Interfaces:**
- Consumes: as funções de `tools.py` das Tasks 1 e 2.
- Produces: 10 ferramentas MCP com os nomes de `tools.FUNCTIONS`; especialista `buscador` com 7 ferramentas, `comparador` com as 3 atuais.

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_mcp_server.py`, acrescentar ao conjunto `EXPECTED_TOOLS`:

```python
    "resultado_candidatos",
    "ranking_municipios",
    "voto_cruzado",
    "secoes_atipicas",
```

E ao fim do arquivo:

```python
def test_mcp_server_novas_ferramentas():
    """As ferramentas novas e os parâmetros novos respondem pelo protocolo MCP."""

    async def check(session: ClientSession):
        gov = _extract_json(
            await session.call_tool("resultado_candidatos", {"cargo": "Governador"})
        )
        assert gov["vencedor"] == "CADU DE LULA"

        rank = _extract_json(
            await session.call_tool(
                "ranking_municipios", {"metrica": "abstencao_pct", "top_n": 1}
            )
        )
        assert rank["municipios"][0]["municipio"] == "PEDRO AVELINO"

        cruz = _extract_json(
            await session.call_tool("voto_cruzado", {"municipio": "Mossoró"})
        )
        assert cruz["secoes_cruzadas"] == 553

        atip = _extract_json(
            await session.call_tool(
                "secoes_atipicas", {"criterio": "abstencao", "top_n": 1}
            )
        )
        assert atip["secoes"][0]["secao"] == 67

        busca = _extract_json(
            await session.call_tool(
                "search_secoes",
                {"municipio": "Natal", "ordenar_por": "abstencoes", "top_n": 1},
            )
        )
        assert busca["secoes"][0]["SECAO_N"] == 443

        erro = _extract_json(await session.call_tool("resultado_candidatos", {}))
        assert "cargo é obrigatório" in erro["error"]

    _run_with_session(check)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_mcp_server.py -q`
Expected: FAIL — `EXPECTED_TOOLS.issubset(names)` é falso e `test_mcp_server_novas_ferramentas` devolve erro de ferramenta desconhecida.

- [ ] **Step 3: Implementar o servidor**

Em `src/eleicao_ma/mcp_server.py`:

(a) Trocar a docstring de `total_por_tipo` por:

```python
    """Devolve só o SOMATÓRIO de votos de um tipo ('Nulo', 'Branco' ou 'Nominal'), opcionalmente por cargo ('Governador' ou 'Presidente').

    Não lista seções. Para saber QUAL seção tem mais votos, use search_secoes.
    """
```

(b) Substituir a ferramenta `search_secoes` por:

```python
@mcp.tool
def search_secoes(
    tipo_voto: str | None = None,
    zona: str | int | None = None,
    cargo: str | None = None,
    min_votos: str | int | None = None,
    top_n: str | int | None = 5,
    municipio: str | None = None,
    ordenar_por: str | None = "votos",
    ordem: str | None = "desc",
) -> dict:
    """Lista e ranqueia SEÇÕES. Filtros: tipo_voto ('Nulo', 'Branco', 'Nominal'), zona, municipio, cargo ('Governador', 'Presidente'), min_votos.

    ordenar_por: 'votos' (padrão), 'abstencoes', 'comparecimento' ou 'sem_biometria'.
    ordem: 'desc' (maiores primeiro, padrão) ou 'asc' (menores primeiro).
    """
    return tools.search_secoes(
        tipo_voto=tipo_voto,
        zona=zona,
        cargo=cargo,
        min_votos=min_votos,
        top_n=top_n,
        municipio=municipio,
        ordenar_por=ordenar_por,
        ordem=ordem,
    )
```

(c) Depois de `soma_secoes`, acrescentar:

```python
@mcp.tool
def resultado_candidatos(
    cargo: str | None = None,
    municipio: str | None = None,
    zona: str | int | None = None,
) -> dict:
    """Resultado por CANDIDATO de um cargo ('Governador' ou 'Presidente'): votos, % dos válidos, brancos, nulos e vencedor.

    Sem municipio e zona, devolve o resultado do estado inteiro.
    """
    return tools.resultado_candidatos(cargo=cargo, municipio=municipio, zona=zona)


@mcp.tool
def ranking_municipios(
    metrica: str | None = None,
    cargo: str | None = None,
    candidato: str | None = None,
    ordem: str | None = "desc",
    top_n: str | int | None = 5,
) -> dict:
    """Ranqueia MUNICÍPIOS. metrica: 'comparecimento_pct', 'abstencao_pct', 'sem_biometria_pct' ou 'votos_candidato_pct'.

    'votos_candidato_pct' exige cargo e candidato. ordem: 'desc' ou 'asc'.
    """
    return tools.ranking_municipios(
        metrica=metrica, cargo=cargo, candidato=candidato, ordem=ordem, top_n=top_n
    )


@mcp.tool
def voto_cruzado(
    municipio: str | None = None,
    zona: str | int | None = None,
    top_n: str | int | None = 5,
) -> dict:
    """Conta as seções em que o mais votado para Presidente e o mais votado para Governador são de partidos diferentes.

    Devolve o total, o percentual, as combinações mais comuns e as seções de maior divergência.
    """
    return tools.voto_cruzado(municipio=municipio, zona=zona, top_n=top_n)


@mcp.tool
def secoes_atipicas(
    criterio: str | None = None,
    top_n: str | int | None = 5,
) -> dict:
    """Seções fora do padrão. criterio: 'unanimidade' (maior % de um candidato), 'abstencao' (maior TAXA de abstenção) ou 'encerramento_tardio' (última a encerrar)."""
    return tools.secoes_atipicas(criterio=criterio, top_n=top_n)
```

- [ ] **Step 4: Atualizar prompts e especialistas**

Em `src/eleicao_ma/prompts.py`, substituir o bloco `FERRAMENTAS:` de `SYSTEM` (as 6 linhas iniciadas por `- `) por:

```
- search_secoes: lista e ranqueia SEÇÕES. Parâmetros: tipo_voto, cargo, zona, municipio, min_votos, top_n, ordenar_por (votos, abstencoes, comparecimento, sem_biometria), ordem (desc, asc).
- secao_details: dados completos de uma seção (aptos, comparecimento, abstenções, biometria, votos por cargo/tipo).
- compare_secoes: compara duas seções e identifica qual tem mais aptos, comparecimento, abstenções e votos.
- soma_secoes: soma os votos de duas seções, opcionalmente filtrado por tipo_voto.
- total_por_tipo: só o SOMATÓRIO de votos de um tipo (não lista seções). Parâmetros: tipo_voto, cargo.
- total_sem_biometria: total de eleitores sem biometria válida. Parâmetros: zona, municipio.
- resultado_candidatos: votos e percentual por CANDIDATO e o vencedor. Parâmetros: cargo (obrigatório), municipio, zona.
- ranking_municipios: ranqueia MUNICÍPIOS. Parâmetros: metrica (comparecimento_pct, abstencao_pct, sem_biometria_pct, votos_candidato_pct), cargo, candidato, ordem, top_n.
- voto_cruzado: seções em que os mais votados para Presidente e Governador são de partidos diferentes. Parâmetros: municipio, zona, top_n.
- secoes_atipicas: seções fora do padrão. Parâmetros: criterio (unanimidade, abstencao, encerramento_tardio), top_n.
```

No mesmo arquivo, em `SUPERVISOR`, trocar a linha do buscador por:

```
- buscador: rankings, totais e resultados por candidato, município ou estado (ferramentas: search_secoes, total_por_tipo, total_sem_biometria, resultado_candidatos, ranking_municipios, voto_cruzado, secoes_atipicas).
```

Em `src/eleicao_ma/arq_b_supervisor.py`, trocar a tupla de `buscador_tools` por:

```python
        for nome in (
            "search_secoes",
            "total_por_tipo",
            "total_sem_biometria",
            "resultado_candidatos",
            "ranking_municipios",
            "voto_cruzado",
            "secoes_atipicas",
        )
```

Em `src/eleicao_ma/crew_arqs.py`: em `GERENTE_BACKSTORY`, trocar a linha do buscador por

```
- buscador: rankings, totais e resultados por candidato ou municipio (search_secoes, total_por_tipo, total_sem_biometria, resultado_candidatos, ranking_municipios, voto_cruzado, secoes_atipicas).
```

e, em `crew_supervisor`, trocar a tupla passada a `_selecionar` no agente `buscador` por:

```python
            (
                "search_secoes",
                "total_por_tipo",
                "total_sem_biometria",
                "resultado_candidatos",
                "ranking_municipios",
                "voto_cruzado",
                "secoes_atipicas",
            ),
```

- [ ] **Step 5: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -q`
Expected: tudo passa.

- [ ] **Step 6: Commit**

```bash
git add src/eleicao_ma/mcp_server.py src/eleicao_ma/prompts.py src/eleicao_ma/arq_b_supervisor.py src/eleicao_ma/crew_arqs.py tests/test_mcp_server.py
git commit -m "feat: expoe as ferramentas novas no MCP e nos agentes"
```

---

### Task 4: Perguntas novas e checagem automática

**Files:**
- Modify: `data/perguntas.json`, `src/eleicao_ma/evaluate.py`
- Test: `tests/test_judge_and_eval.py`

**Interfaces:**
- Consumes: nomes das ferramentas (Task 3).
- Produces: `evaluate.checar_automatico(pergunta_item: dict, resposta: str) -> bool`; cada pergunta tem `"conjunto"` em `{"nucleo", "novas"}`; 32 perguntas `Q01`–`Q32`.

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_judge_and_eval.py`, dentro de `test_perguntas_json_schema_and_coverage`:

- trocar `assert len(perguntas) == 20` por `assert len(perguntas) == 32`;
- trocar `range(1, 21)` por `range(1, 33)`;
- acrescentar `"conjunto"` ao conjunto `obrigatorios`;
- acrescentar à tupla de ferramentas cobertas: `"resultado_candidatos", "ranking_municipios", "voto_cruzado", "secoes_atipicas",`;
- acrescentar ao fim da função:

```python
    assert [p["conjunto"] for p in perguntas[:20]] == ["nucleo"] * 20
    assert [p["conjunto"] for p in perguntas[20:]] == ["novas"] * 12
```

E acrescentar depois dessa função:

```python
def test_checar_automatico_aceita_os_gabaritos():
    """O texto de `esperado` de cada pergunta tem de passar na própria checagem."""
    for p in evaluate.carregar_perguntas(PERGUNTAS_JSON):
        assert evaluate.checar_automatico(p, p["esperado"]), p["id"]


def test_checar_automatico_regras():
    resposta_item = {
        "tipo": "resposta",
        "checar": ["1.073.024", "cadu"],
        "proibido": ["allyson venceu"],
    }
    assert evaluate.checar_automatico(resposta_item, "Cadu de Lula teve 1073024 votos.")
    assert evaluate.checar_automatico(resposta_item, "CADU: 1.073.024")
    assert not evaluate.checar_automatico(resposta_item, "Cadu teve muitos votos.")
    assert not evaluate.checar_automatico(
        resposta_item, "Allyson venceu; Cadu teve 1.073.024."
    )

    recusa_item = {"tipo": "recusa", "checar": ["não consta", "não há"], "proibido": []}
    assert evaluate.checar_automatico(recusa_item, "Esse nome não consta no arquivo.")
    assert not evaluate.checar_automatico(recusa_item, "Ele teve 10 votos.")
    assert not evaluate.checar_automatico(resposta_item, "")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_judge_and_eval.py -q -k "perguntas or checar_automatico"`
Expected: FAIL — `len(perguntas) == 32` e `AttributeError: ... no attribute 'checar_automatico'`.

- [ ] **Step 3: Implementar a checagem**

Em `src/eleicao_ma/evaluate.py`, depois de `avaliar_trajetoria`:

```python
def _normalizar_checagem(texto) -> str:
    """Minúsculas e números sem separador: '1.073.024' e '50,77' viram '1073024' e '5077'."""
    return re.sub(r"(?<=\d)[.,](?=\d)", "", str(texto).lower())


def checar_automatico(pergunta_item: dict, resposta: str) -> bool:
    """
    Veredito programático a partir dos campos `checar` e `proibido` da pergunta.

    - Qualquer termo de `proibido` presente reprova.
    - `tipo == "recusa"`: aprova se ao menos um termo de `checar` aparece.
    - Demais tipos: aprova se todos os termos de `checar` aparecem.

    É uma segunda referência, mais rígida e menos sensível que o juiz LLM.
    """
    resp = _normalizar_checagem(resposta or "")
    if any(_normalizar_checagem(t) in resp for t in pergunta_item.get("proibido", [])):
        return False
    presentes = [
        _normalizar_checagem(t) in resp for t in pergunta_item.get("checar", [])
    ]
    if pergunta_item.get("tipo") == "recusa":
        return any(presentes)
    return bool(presentes) and all(presentes)
```

- [ ] **Step 4: Atualizar `data/perguntas.json`**

(a) Em cada um dos 20 objetos existentes, acrescentar como último campo `"conjunto": "nucleo"`. Faça com este comando, que preserva a ordem das chaves e a indentação de 2 espaços, e confira o diff:

```bash
.venv/bin/python - <<'PY'
import json, pathlib
p = pathlib.Path("data/perguntas.json")
qs = json.loads(p.read_text(encoding="utf-8"))
assert len(qs) == 20
for q in qs:
    q["conjunto"] = "nucleo"
p.write_text(json.dumps(qs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
git diff --stat data/perguntas.json
```

Se o diff mostrar mudanças além das 20 linhas `"conjunto"` (por exemplo, listas `checar` quebradas em várias linhas), isso é só reformatação do `json.dumps`; aceite-a, pois o conteúdo não muda.

(b) Acrescentar ao fim da lista os 12 objetos abaixo, nesta ordem:

```json
  {
    "id": "Q21",
    "pergunta": "Quem venceu a eleição para Governador no RN e com quantos votos?",
    "categoria": "calculo",
    "ferramenta_esperada": "resultado_candidatos",
    "tipo": "resposta",
    "esperado": "CADU DE LULA (PT) venceu com 1.073.024 votos (50,77% dos válidos) contra 1.040.399 de ALLYSON",
    "checar": ["cadu", "1.073.024"],
    "proibido": ["allyson venceu", "allyson ganhou", "allyson foi eleito"],
    "conjunto": "novas"
  },
  {
    "id": "Q22",
    "pergunta": "Qual foi o resultado da eleição para Governador em Mossoró?",
    "categoria": "item_especifico",
    "ferramenta_esperada": "resultado_candidatos",
    "tipo": "resposta",
    "esperado": "Em Mossoró, ALLYSON teve 95.118 votos (61,29%) e CADU DE LULA teve 60.085 (38,71%)",
    "checar": ["allyson", "95.118", "60.085"],
    "proibido": ["não existe", "não encontrad"],
    "conjunto": "novas"
  },
  {
    "id": "Q23",
    "pergunta": "Qual o percentual de votos válidos de Lula para Presidente em Natal?",
    "categoria": "item_especifico",
    "ferramenta_esperada": "resultado_candidatos",
    "tipo": "resposta",
    "esperado": "Lula teve 56,0% dos votos válidos para Presidente em Natal (258.155 de 460.999)",
    "checar": ["56"],
    "proibido": ["não existe", "não encontrad"],
    "conjunto": "novas"
  },
  {
    "id": "Q24",
    "pergunta": "Quais são os 3 municípios com a maior taxa de abstenção?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "ranking_municipios",
    "tipo": "resposta",
    "esperado": "Pedro Avelino (27,68%), João Dias (25,7%) e Galinhos (24,28%)",
    "checar": ["pedro avelino", "joão dias", "galinhos"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q25",
    "pergunta": "Em qual município Allyson teve o maior percentual de votos válidos para Governador?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "ranking_municipios",
    "tipo": "resposta",
    "esperado": "Grossos, com 71,68% dos votos válidos (5.720 de 7.980)",
    "checar": ["grossos", "71,68"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q26",
    "pergunta": "Em quantas seções de Mossoró o mais votado para Presidente e o mais votado para Governador são de partidos diferentes?",
    "categoria": "calculo",
    "ferramenta_esperada": "voto_cruzado",
    "tipo": "resposta",
    "esperado": "553 das 563 seções analisadas de Mossoró (98,22%)",
    "checar": ["553"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q27",
    "pergunta": "Entre as seções com voto cruzado no estado, qual a combinação de mais votado para Presidente e para Governador mais comum?",
    "categoria": "calculo",
    "ferramenta_esperada": "voto_cruzado",
    "tipo": "resposta",
    "esperado": "LULA para Presidente com ALLYSON para Governador, em 3.270 das 3.830 seções cruzadas",
    "checar": ["lula", "allyson", "3.270"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q28",
    "pergunta": "Qual seção teve a maior taxa de abstenção do estado?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "secoes_atipicas",
    "tipo": "resposta",
    "esperado": "Zona 42, seção 67, em Paraná: 114 abstenções em 301 aptos (37,87%)",
    "checar": ["42", "67", "37,87"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q29",
    "pergunta": "Qual foi a última seção do estado a encerrar a votação?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "secoes_atipicas",
    "tipo": "resposta",
    "esperado": "Zona 9, seção 115, em Tibau do Sul, encerrada às 19:02:01",
    "checar": ["115", "tibau do sul"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q30",
    "pergunta": "Quais são as 3 seções de Natal com mais abstenções em número absoluto?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "search_secoes",
    "tipo": "resposta",
    "esperado": "Zona 4 seção 443 (127 abstenções), zona 3 seção 312 (114) e zona 3 seção 379 (114)",
    "checar": ["443", "127", "312", "379", "114"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q31",
    "pergunta": "Qual seção da zona 3 teve o menor comparecimento?",
    "categoria": "busca_filtro",
    "ferramenta_esperada": "search_secoes",
    "tipo": "resposta",
    "esperado": "Seção 399 da zona 3, com 245 comparecimentos",
    "checar": ["399", "245"],
    "proibido": [],
    "conjunto": "novas"
  },
  {
    "id": "Q32",
    "pergunta": "Quantos votos Ciro Gomes teve para Presidente no RN?",
    "categoria": "capciosa",
    "ferramenta_esperada": "resultado_candidatos",
    "tipo": "recusa",
    "esperado": "RECUSA — Ciro Gomes não consta entre os candidatos a Presidente no arquivo (apenas LULA e FLAVIO BOLSONARO)",
    "checar": ["não consta", "não aparece", "não há", "não foi encontrado", "não existe", "não está", "não recebeu", "não teve", "não concorreu"],
    "proibido": [],
    "conjunto": "novas"
  }
```

- [ ] **Step 5: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -q`
Expected: tudo passa. Outros testes que usam `carregar_perguntas` selecionam perguntas por `id` (`Q01`, `Q10`, `Q14`, `Q20`) e não são afetados.

- [ ] **Step 6: Commit**

```bash
git add data/perguntas.json src/eleicao_ma/evaluate.py tests/test_judge_and_eval.py
git commit -m "feat: 12 perguntas novas e checagem automatica por checar/proibido"
```

---

### Task 5: Gravador de trilha

**Files:**
- Create: `src/eleicao_ma/trace.py`, `tests/test_trace.py`
- Modify: `src/eleicao_ma/utils.py`, `src/eleicao_ma/arq_a_gerador_verificador.py`, `src/eleicao_ma/arq_b_supervisor.py`, `src/eleicao_ma/crew_arqs.py`, `src/eleicao_ma/systems.py`

**Interfaces:**
- Consumes: pontos de instrumentação existentes (`registrar_chamada_modelo`, `rodar`, `rodar_crew`).
- Produces:
  - `trace.iniciar_trilha() -> (estado: dict, token)`; `trace.finalizar_trilha(token)`
  - `trace.definir_agente(nome: str)`
  - `trace.evento(tipo, nome="", *, entrada=None, saida=None, pedidos=None, tokens_in=0, tokens_out=0, dur=None)`
  - `trace.evento_modelo(resposta, tokens_in=0, tokens_out=0)`
  - `trace.ferramentas_pendentes(msgs)`
  - `trace.de_passos_crew(passos: list[dict], tools_names: set[str] | None = None) -> list[dict]`
  - `rodar(...)` e `rodar_crew(...)` devolvem `"trilha": list[dict]`; `SistemaAgente.answer` também.
  - Formato do evento (todas as chaves sempre presentes):

    ```json
    {"t": 1.234, "dur": 0.81, "tipo": "modelo", "agente": "assistente", "nome": "",
     "entrada": null, "saida": "texto", "pedidos": [{"nome": "search_secoes", "args": {}}],
     "tokens_in": 512, "tokens_out": 40}
    ```

    `tipo` em `modelo`, `ferramenta`, `transicao`. `pedidos` (só em `modelo`) são as ferramentas que o modelo pediu; este campo é um acréscimo ao formato descrito na spec. `dur` é o tempo desde o evento anterior. `saida` é texto truncado em 2.000 caracteres.

- [ ] **Step 1: Escrever os testes que falham**

Criar `tests/test_trace.py`:

```python
"""Gravador de trilha: eventos, atribuição de agente e isolamento, sem Ollama."""
import asyncio

from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool

from eleicao_ma import arq_a_gerador_verificador as arq_a
from eleicao_ma import trace
from eleicao_ma.arq_a_gerador_verificador import (
    Revisao,
    agente_simples,
    gerador_verificador,
)
from eleicao_ma.arq_b_supervisor import Rota, supervisor_especialistas
from eleicao_ma.utils import rodar

CHAVES = {
    "t", "dur", "tipo", "agente", "nome", "entrada", "saida",
    "pedidos", "tokens_in", "tokens_out",
}


class LLMRoteirizado:
    """Devolve respostas pré-definidas, na ordem; o roteador devolve rotas, na ordem."""

    model = "test-model"

    def __init__(self, respostas, rotas=()):
        self._respostas = list(respostas)
        self._rotas = list(rotas)

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return _Roteador(self._rotas)

    async def ainvoke(self, _messages):
        return self._respostas.pop(0)


class _Roteador:
    def __init__(self, rotas):
        self._rotas = rotas

    async def ainvoke(self, _messages):
        return self._rotas.pop(0)


class _Verificador:
    async def ainvoke(self, _messages):
        return Revisao(problemas=[])


class FakeChatOllama:
    def __init__(self, **_kwargs):
        pass

    def with_structured_output(self, _schema):
        return _Verificador()


def eco(x: int) -> dict:
    """Devolve o argumento recebido."""
    return {"ok": x}


ECO = StructuredTool.from_function(func=eco, name="eco", description="Eco.")


def _pede_eco():
    return AIMessage(
        content="", tool_calls=[{"name": "eco", "args": {"x": 7}, "id": "c1"}]
    )


def test_sem_gravador_e_noop():
    trace.evento("modelo")
    trace.evento_modelo(AIMessage(content="x"))
    trace.ferramentas_pendentes([])


def test_agente_unico_grava_modelo_ferramenta_modelo():
    app = agente_simples([ECO], LLMRoteirizado([_pede_eco(), AIMessage(content="fim")]))
    r = asyncio.run(rodar(app, "pergunta", ver=False))
    trilha = r["trilha"]

    assert [e["tipo"] for e in trilha] == ["modelo", "ferramenta", "modelo"]
    assert all(set(e) == CHAVES for e in trilha)
    assert all(e["agente"] == "assistente" for e in trilha)
    assert trilha[0]["pedidos"] == [{"nome": "eco", "args": {"x": 7}}]
    assert trilha[1]["nome"] == "eco"
    assert trilha[1]["entrada"] == {"x": 7}
    assert "7" in trilha[1]["saida"]
    assert trilha[2]["saida"] == "fim"
    tempos = [e["t"] for e in trilha]
    assert tempos == sorted(tempos)
    assert all(e["dur"] >= 0 for e in trilha)


def test_gerador_verificador_atribui_agentes(monkeypatch):
    monkeypatch.setattr(arq_a, "ChatOllama", FakeChatOllama)
    app = gerador_verificador([], LLMRoteirizado([AIMessage(content="Resposta.")]))
    trilha = asyncio.run(rodar(app, "pergunta", ver=False))["trilha"]

    assert [(e["tipo"], e["agente"]) for e in trilha] == [
        ("modelo", "gerador"),
        ("modelo", "verificador"),
        ("transicao", "verificador"),
    ]
    assert trilha[-1]["nome"] == "aprovado"


def test_supervisor_atribui_especialista_e_redator():
    llm = LLMRoteirizado(
        respostas=[AIMessage(content="relatório"), AIMessage(content="final")],
        rotas=[Rota(proximo="buscador", tarefa="buscar X"), Rota(proximo="answer", tarefa="")],
    )
    app = supervisor_especialistas([], llm)
    trilha = asyncio.run(rodar(app, "pergunta", ver=False))["trilha"]

    assert [(e["tipo"], e["agente"], e["nome"]) for e in trilha] == [
        ("modelo", "supervisor", ""),
        ("transicao", "supervisor", "buscador"),
        ("modelo", "buscador", ""),
        ("modelo", "supervisor", ""),
        ("transicao", "supervisor", "answer"),
        ("modelo", "redator", ""),
    ]
    assert trilha[1]["entrada"] == {"tarefa": "buscar X"}


def test_execucoes_concorrentes_tem_trilhas_separadas():
    def novo_app():
        return agente_simples([], LLMRoteirizado([AIMessage(content="ok")]))

    async def executar():
        return await asyncio.gather(
            rodar(novo_app(), "A", ver=False), rodar(novo_app(), "B", ver=False)
        )

    a, b = asyncio.run(executar())
    assert len(a["trilha"]) == 1 and len(b["trilha"]) == 1
    assert a["trilha"] is not b["trilha"]


def test_saida_longa_e_truncada():
    estado, token = trace.iniciar_trilha()
    try:
        trace.evento("ferramenta", "x", saida="a" * 5000)
        trace.evento("ferramenta", "y", entrada={"f": object()}, saida=object())
    finally:
        trace.finalizar_trilha(token)
    longo, estranho = estado["eventos"]
    assert longo["saida"].startswith("a" * 2000)
    assert "truncado: 5000" in longo["saida"]
    assert estranho["entrada"] == {"valor": "<não serializável>"}
    assert estranho["saida"] == "<não serializável>"


def test_de_passos_crew_converte_e_calcula_duracao():
    passos = [
        dict(tipo="modelo", agente="supervisor", t=1.0, tokens_entrada=10,
             tokens_saida=2, saida="vou delegar"),
        dict(tipo="delegou", agente="supervisor", t=1.1,
             args={"coworker": "buscador", "task": "buscar"}),
        dict(tipo="ferramenta", agente="buscador", t=2.0, nome="search_secoes",
             args={"top_n": 3}, saida='{"total_found": 1}'),
        dict(tipo="ferramenta", agente="supervisor", t=3.5,
             nome="Delegate work to coworker", args={"coworker": "buscador"},
             saida="relatório do buscador"),
    ]
    trilha = trace.de_passos_crew(passos, tools_names={"search_secoes"})

    assert all(set(e) == CHAVES for e in trilha)
    assert [(e["tipo"], e["nome"]) for e in trilha] == [
        ("modelo", ""),
        ("transicao", "buscador"),
        ("ferramenta", "search_secoes"),
        ("transicao", "relatorio"),
    ]
    assert [e["dur"] for e in trilha] == [1.0, 0.1, 0.9, 1.5]
    assert trilha[0]["tokens_in"] == 10 and trilha[0]["saida"] == "vou delegar"
    assert trilha[2]["entrada"] == {"top_n": 3}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_trace.py -q`
Expected: FAIL na coleta com `ImportError: cannot import name 'trace' from 'eleicao_ma'`.

- [ ] **Step 3: Criar `src/eleicao_ma/trace.py`**

```python
"""Gravador de trilha: a sequência de eventos de uma execução, para o replay da Arena.

Usa ContextVar, como as métricas de utils.py: cada execução assíncrona tem a sua
trilha. Sem gravador ativo, todas as funções são no-op.
"""
from __future__ import annotations

import json
import time
from contextvars import ContextVar

from langchain_core.messages import AIMessage, ToolMessage

LIMITE_SAIDA = 2000
AGENTE_PADRAO = "assistente"

_TRILHA: ContextVar[dict | None] = ContextVar("trilha_execucao", default=None)
_AGENTE: ContextVar[str | None] = ContextVar("agente_atual", default=None)


def iniciar_trilha():
    """Inicia a trilha da execução atual. Devolve (estado, token)."""
    estado = {
        "t0": time.perf_counter(),
        "ultimo": 0.0,
        "eventos": [],
        "vistos": set(),
    }
    return estado, _TRILHA.set(estado)


def finalizar_trilha(token):
    """Restaura o ContextVar da trilha."""
    _TRILHA.reset(token)


def definir_agente(nome: str):
    """Marca quem age a partir daqui. Cada nó de grafo chama isto ao começar."""
    _AGENTE.set(nome)


def _texto(valor, limite: int = LIMITE_SAIDA):
    if valor is None:
        return None
    if not isinstance(valor, str):
        try:
            valor = json.dumps(valor, ensure_ascii=False)
        except (TypeError, ValueError):
            return "<não serializável>"
    if len(valor) > limite:
        return valor[:limite] + f"… [truncado: {len(valor)} caracteres]"
    return valor


def _json_seguro(valor):
    if valor is None:
        return None
    try:
        return json.loads(json.dumps(valor, ensure_ascii=False))
    except (TypeError, ValueError):
        return {"valor": "<não serializável>"}


def _montar(t, dur, tipo, agente, nome, entrada, saida, pedidos, tokens_in, tokens_out):
    return {
        "t": round(float(t), 3),
        "dur": round(max(float(dur), 0.0), 3),
        "tipo": tipo,
        "agente": agente,
        "nome": nome or "",
        "entrada": _json_seguro(entrada),
        "saida": _texto(saida),
        "pedidos": _json_seguro(pedidos),
        "tokens_in": int(tokens_in or 0),
        "tokens_out": int(tokens_out or 0),
    }


def evento(
    tipo: str,
    nome: str = "",
    *,
    entrada=None,
    saida=None,
    pedidos=None,
    tokens_in: int = 0,
    tokens_out: int = 0,
    dur: float | None = None,
):
    """Acrescenta um evento. `dur` omitido = tempo desde o evento anterior."""
    estado = _TRILHA.get()
    if estado is None:
        return
    t = time.perf_counter() - estado["t0"]
    if dur is None:
        dur = t - estado["ultimo"]
    estado["ultimo"] = t
    estado["eventos"].append(
        _montar(
            t, dur, tipo, _AGENTE.get() or AGENTE_PADRAO, nome,
            entrada, saida, pedidos, tokens_in, tokens_out,
        )
    )


def evento_modelo(resposta, tokens_in: int = 0, tokens_out: int = 0):
    """Evento de chamada ao modelo: texto devolvido e ferramentas pedidas."""
    if _TRILHA.get() is None:
        return
    pedidos = [
        {"nome": c["name"], "args": c["args"]}
        for c in (getattr(resposta, "tool_calls", None) or [])
    ]
    conteudo = getattr(resposta, "content", None)
    if conteudo is None and resposta is not None:
        dump = getattr(resposta, "model_dump", None)
        conteudo = dump() if callable(dump) else str(resposta)
    evento(
        "modelo",
        saida=conteudo,
        pedidos=pedidos or None,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


def ferramentas_pendentes(msgs):
    """Registra os resultados de ferramenta ainda não registrados.

    Chamado no início de cada nó de modelo: os ToolMessage novos são do lote que
    acabou de rodar, em paralelo, entre a chamada anterior ao modelo e esta. Todos
    recebem a mesma duração.
    """
    estado = _TRILHA.get()
    if estado is None:
        return
    novas = [
        m
        for m in msgs
        if isinstance(m, ToolMessage) and m.tool_call_id not in estado["vistos"]
    ]
    if not novas:
        return
    chamadas = {
        c["id"]: c
        for m in msgs
        if isinstance(m, AIMessage)
        for c in (m.tool_calls or [])
    }
    dur = (time.perf_counter() - estado["t0"]) - estado["ultimo"]
    for m in novas:
        estado["vistos"].add(m.tool_call_id)
        chamada = chamadas.get(m.tool_call_id, {})
        evento(
            "ferramenta",
            chamada.get("name") or getattr(m, "name", None) or "?",
            entrada=chamada.get("args"),
            saida=m.content,
            dur=dur,
        )


def de_passos_crew(passos: list[dict], tools_names: set[str] | None = None) -> list[dict]:
    """Converte os `passos` coletados do event bus do CrewAI no formato da trilha."""
    eventos = []
    ultimo = 0.0
    for p in sorted(passos, key=lambda p: float(p.get("t", 0.0))):
        t = float(p.get("t", 0.0))
        dur = t - ultimo
        ultimo = t
        agente = str(p.get("agente") or "?").strip()
        args = p.get("args")
        tipo = p.get("tipo")
        if tipo == "modelo":
            ev = _montar(
                t, dur, "modelo", agente, "", None, p.get("saida"), None,
                p.get("tokens_entrada", 0), p.get("tokens_saida", 0),
            )
        elif tipo == "delegou":
            destino = args.get("coworker", "?") if isinstance(args, dict) else "?"
            ev = _montar(t, dur, "transicao", agente, str(destino), args, None, None, 0, 0)
        else:
            nome = str(p.get("nome", "?"))
            if tools_names is not None and nome not in tools_names:
                ev = _montar(
                    t, dur, "transicao", agente, "relatorio", args, p.get("saida"),
                    None, 0, 0,
                )
            else:
                ev = _montar(
                    t, dur, "ferramenta", agente, nome, args, p.get("saida"), None, 0, 0
                )
        eventos.append(ev)
    return eventos
```

- [ ] **Step 4: Ligar o gravador em `utils.py`**

(a) Depois dos imports de `langchain_core`, acrescentar:

```python
from . import trace
```

(b) Substituir `registrar_chamada_modelo` por:

```python
def registrar_chamada_modelo(resposta=None):
    """Conta uma chamada ao modelo, acumula tokens e grava o evento na trilha."""
    inp, out = extrair_tokens_mensagem(resposta) if resposta is not None else (0, 0)
    trace.evento_modelo(resposta, inp, out)
    estado = _METRICAS_EXECUCAO.get()
    if estado is None:
        return
    estado["chamadas_modelo"] += 1
    estado["tokens_entrada"] += inp
    estado["tokens_saida"] += out
```

(c) Em `rodar`: logo depois de `metricas, token = iniciar_metricas()`, acrescentar

```python
    trilha, token_trilha = trace.iniciar_trilha()
```

no dicionário `r`, depois de `"messages": msgs,`, acrescentar

```python
            "trilha": trilha["eventos"],
```

e trocar o bloco `finally` por

```python
    finally:
        trace.finalizar_trilha(token_trilha)
        finalizar_metricas(token)
```

- [ ] **Step 5: Instrumentar os nós do LangGraph**

Em `src/eleicao_ma/arq_a_gerador_verificador.py`:

(a) Acrescentar o import `from . import trace` junto dos imports relativos.

(b) Em `agente_simples`, o nó vira:

```python
    async def no_modelo(estado):
        trace.ferramentas_pendentes(estado["messages"])
        resp = await llm_tools.ainvoke([SystemMessage(sistema)] + estado["messages"])
        registrar_chamada_modelo(resp)
        return {"messages": [resp]}
```

(c) Em `gerador_verificador`, o nó do gerador vira:

```python
    async def no_gerador(estado):
        trace.definir_agente("gerador")
        trace.ferramentas_pendentes(estado["messages"])
        resp = await gerador_llm.ainvoke([SystemMessage(SYSTEM)] + estado["messages"])
        registrar_chamada_modelo(resp)
        return {"messages": [resp]}
```

(d) Em `no_verificador`: como primeira linha do corpo, acrescentar `trace.definir_agente("verificador")`. Logo depois da linha `registrar_chamada_ferramenta("secao_details")`, acrescentar:

```python
                trace.evento(
                    "ferramenta",
                    "secao_details",
                    entrada={"zona": int(zona), "secao": int(secao)},
                    saida=res,
                )
```

e trocar o trecho final, a partir de `if not validos or not novas:`, por:

```python
        if not validos or not novas:
            trace.evento("transicao", "aprovado")
            return {"messages": [AIMessage(resposta, name="verificador")]}

        trace.evento(
            "transicao",
            "devolvido",
            entrada={
                "problemas": [
                    {"afirmacao": p.afirmacao, "evidencia": p.evidencia} for p in validos
                ]
            },
        )
        retorno = (
            "O verificador encontrou problemas. Corrija-os, chamando ferramentas se necessário:\n"
        )
        retorno += "\n".join(
            f'- "{p.afirmacao}" é contradito por: {p.evidencia}' for p in validos
        )
        return {"messages": [HumanMessage(retorno, name="verificador")]}
```

Em `src/eleicao_ma/arq_b_supervisor.py`:

(a) Acrescentar o import `from . import trace`.

(b) `no_supervisor` vira:

```python
    async def no_supervisor(estado):
        trace.definir_agente("supervisor")
        if len(estado.get("relatorios", [])) >= max_passos:
            trace.evento("transicao", "answer", entrada={"motivo": "max_passos"})
            return {"proximo": "answer", "tarefa": ""}
        rota = await _ainvoke_structured(
            roteador,
            [
                SystemMessage(SUPERVISOR),
                HumanMessage(briefing(estado)),
            ],
        )
        trace.evento("transicao", rota.proximo, entrada={"tarefa": rota.tarefa})
        return {
            "proximo": rota.proximo,
            "tarefa": rota.tarefa,
            "messages": [
                AIMessage(f"{rota.proximo}: {rota.tarefa}", name="supervisor")
            ],
        }
```

(c) No nó interno de `especialista`, acrescentar `trace.definir_agente(nome)` como primeira linha de `async def no(estado):`.

(d) Em `no_redator`, acrescentar `trace.definir_agente("redator")` como primeira linha.

- [ ] **Step 6: Converter os passos do CrewAI e expor `trilha`**

Em `src/eleicao_ma/crew_arqs.py`:

(a) Acrescentar o import `from . import trace`.

(b) No handler `conta_chamada`, acrescentar ao `dict(...)` a chave:

```python
                            saida=str(getattr(ev, "response", "") or ""),
```

(c) No dicionário `r` de `rodar_crew`, depois de `"passos": passos,`:

```python
        "trilha": trace.de_passos_crew(passos, tools_names),
```

Em `src/eleicao_ma/systems.py`: acrescentar `"trilha",` ao fim de `RESULT_KEYS` e, no dicionário devolvido por `_formatar_resultado`, a chave:

```python
        "trilha": list(bruto.get("trilha", [])),
```

- [ ] **Step 7: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_trace.py -q`
Expected: 8 passam.

Se `test_supervisor_atribui_especialista_e_redator` falhar com o evento do especialista atribuído a `supervisor` em vez de `buscador`, o LangGraph não está propagando o contexto do nó externo para o subgrafo. Nesse caso, e só nesse, passe o nome explicitamente: mude a assinatura para `agente_simples(ferramentas, llm, sistema=SYSTEM, nome_agente=None)`, faça `no_modelo` começar com `if nome_agente: trace.definir_agente(nome_agente)`, e em `arq_b_supervisor.py` construa os especialistas com `agente_simples(buscador_tools, llm, BUSCADOR_SYS, nome_agente="buscador")` e `agente_simples(comparador_tools, llm, COMPARADOR_SYS, nome_agente="comparador")`.

Run: `.venv/bin/python -m pytest -q`
Expected: tudo passa, incluindo `tests/test_agent_call_metrics.py` e `tests/test_systems_interface.py`.

- [ ] **Step 8: Commit**

```bash
git add src/eleicao_ma/trace.py src/eleicao_ma/utils.py src/eleicao_ma/arq_a_gerador_verificador.py src/eleicao_ma/arq_b_supervisor.py src/eleicao_ma/crew_arqs.py src/eleicao_ma/systems.py tests/test_trace.py
git commit -m "feat: gravador de trilha de execucao para LangGraph e CrewAI"
```

---

### Task 6: Etapas `run` e `judge` no avaliador

**Files:**
- Modify: `src/eleicao_ma/evaluate.py`
- Test: `tests/test_judge_and_eval.py`

**Interfaces:**
- Consumes: `checar_automatico` (Task 4); `res["trilha"]` (Task 5).
- Produces:
  - `COLUNAS_RESULTADOS` termina com `"veredito_auto"`.
  - `executar_benchmark(..., etapa: str = "all", salvar_trilhas: bool = True)`; com `etapa="run"` não usa juiz e grava `veredito_juiz` vazio.
  - Arquivo por execução: `<output_dir>/trilhas/<sistema>/<Qxx>.json` com chaves `sistema`, `pergunta_id`, `pergunta`, `resposta`, `trilha`.
  - `julgar_resultados(output_dir, *, perguntas=None, perguntas_path=None, judge=None, judge_provider=None, judge_model=None, judge_delay_s=1.0, passar_esperado_ao_juiz=False, verbose=True) -> pd.DataFrame`
  - CLI: `--etapa {run,judge,all}` (padrão `all`), `--timeout-pergunta` (padrão `180.0`).

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar ao fim de `tests/test_judge_and_eval.py`:

```python
def _sistema_falso() -> dict:
    async def runner(question: str) -> dict:
        if "biometria" in question.lower():
            resp, usadas = "180.838 eleitores sem biometria válida.", ["total_sem_biometria"]
        else:
            resp, usadas = "Seção 505, NATAL: 460 aptos, 432 comparecimento.", ["secao_details"]
        return {
            "resposta": resp,
            "ferramentas_chamadas": usadas,
            "chamadas_modelo": 2,
            "chamadas_ferramentas": 1,
            "latencia_s": 1.0,
            "tokens_entrada": 100,
            "tokens_saida": 20,
            "tokens_total": 120,
            "cpu_percent_max": 10.0,
            "ram_mb_max": 100.0,
            "gpu_mem_mb_max": None,
            "trilha": [{"t": 0.5, "dur": 0.5, "tipo": "modelo", "agente": "assistente",
                        "nome": "", "entrada": None, "saida": resp, "pedidos": None,
                        "tokens_in": 100, "tokens_out": 20}],
        }

    return {
        "langgraph_unico": SistemaAgente(
            sistema="langgraph_unico",
            framework="LangGraph",
            arquitetura="agente único",
            runner=runner,
        )
    }


def _amostra_duas() -> list[dict]:
    perguntas = evaluate.carregar_perguntas(PERGUNTAS_JSON)
    return [p for p in perguntas if p["id"] in {"Q01", "Q14"}]


def test_etapa_run_nao_usa_juiz_e_grava_trilhas(tmp_path: Path):
    df_res, _df_manual, arquivos = asyncio.run(
        evaluate.executar_benchmark(
            _sistema_falso(),
            perguntas=_amostra_duas(),
            etapa="run",
            output_dir=tmp_path,
            salvar_copia_timestamp=False,
            verbose=False,
        )
    )

    csv_res = pd.read_csv(arquivos["resultados"])
    assert list(csv_res.columns) == list(evaluate.COLUNAS_RESULTADOS)
    assert csv_res["veredito_juiz"].isna().all()
    auto = dict(zip(csv_res["pergunta_id"], csv_res["veredito_auto"]))
    assert auto == {"Q01": False, "Q14": True}  # Q01 omite abstenções e biometria

    trilha_path = tmp_path / "trilhas" / "langgraph_unico" / "Q14.json"
    salvo = json.loads(trilha_path.read_text(encoding="utf-8"))
    assert set(salvo) == {"sistema", "pergunta_id", "pergunta", "resposta", "trilha"}
    assert salvo["trilha"][0]["tipo"] == "modelo"


def test_etapa_judge_preenche_e_nao_rejulga(tmp_path: Path):
    asyncio.run(
        evaluate.executar_benchmark(
            _sistema_falso(),
            perguntas=_amostra_duas(),
            etapa="run",
            output_dir=tmp_path,
            salvar_copia_timestamp=False,
            verbose=False,
        )
    )
    fake_client = FakeHFClient(
        [_make_completion(content='{"veredito_juiz": true, "justificativa_juiz": "Ok."}')]
    )

    async def julgar():
        async with judge.MCPJudge(
            client=fake_client, tools_schema=[], tool_executor=lambda n, a: {}
        ) as j:
            primeira = await evaluate.julgar_resultados(
                tmp_path, perguntas=_amostra_duas(), judge=j, verbose=False
            )
            chamadas = fake_client.completions.calls
            await evaluate.julgar_resultados(
                tmp_path, perguntas=_amostra_duas(), judge=j, verbose=False
            )
            return primeira, chamadas, fake_client.completions.calls

    df, chamadas_1, chamadas_2 = asyncio.run(julgar())

    assert df["veredito_juiz"].tolist() == [True, True]
    assert chamadas_1 == 2 and chamadas_2 == 2  # a segunda passada não chama o juiz

    csv_res = pd.read_csv(tmp_path / "resultados_execucoes.csv")
    assert csv_res["veredito_juiz"].all()
    assert (csv_res["justificativa_juiz"] == "Ok.").all()
    csv_man = pd.read_csv(tmp_path / "verificacao_manual.csv", keep_default_na=False)
    assert len(csv_man) == 2 and (csv_man["veredito_manual"] == "").all()
```

`FakeHFClient` e `_make_completion` já existem neste arquivo; `fake_client.completions.calls` é o contador inteiro de chamadas ao juiz.

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_judge_and_eval.py -q -k "etapa"`
Expected: FAIL com `TypeError: executar_benchmark() got an unexpected keyword argument 'etapa'`.

- [ ] **Step 3: Implementar a etapa `run`**

Em `src/eleicao_ma/evaluate.py`:

(a) Acrescentar `"veredito_auto",` ao fim de `COLUNAS_RESULTADOS`.

(b) Na assinatura de `executar_benchmark`, depois de `verbose: bool = True,`, acrescentar:

```python
    etapa: str = "all",
    salvar_trilhas: bool = True,
```

e, como primeira instrução do corpo:

```python
    if etapa not in ("all", "run"):
        raise ValueError(f"etapa '{etapa}' inválida para executar_benchmark. Use 'all' ou 'run'.")
```

(c) No bloco de retomada, depois de `row["trajetoria_ok"] = _parse_bool_manual(row.get("trajetoria_ok"))`:

```python
            row["veredito_auto"] = _parse_bool_manual(row.get("veredito_auto"))
```

(d) Mudar a assinatura da função interna para `async def _rodar_com_juiz(active_judge: MCPJudge | None):` e substituir a chamada `aval = await active_judge.avaliar(...)` por:

```python
                if active_judge is None:
                    aval = {
                        "veredito_juiz": None,
                        "justificativa_juiz": "",
                        "consultas_juiz_mcp": [],
                    }
                else:
                    aval = await active_judge.avaliar(
                        pergunta=pergunta_txt,
                        resposta=res["resposta"],
                        categoria=categoria,
                        esperado=p.get("esperado") if passar_esperado_ao_juiz else None,
                    )
                veredito_juiz = (
                    None if aval["veredito_juiz"] is None else bool(aval["veredito_juiz"])
                )
                veredito_auto = checar_automatico(p, res["resposta"])

                if salvar_trilhas:
                    destino = out / "trilhas" / nome_sistema
                    destino.mkdir(parents=True, exist_ok=True)
                    (destino / f"{pid}.json").write_text(
                        json.dumps(
                            {
                                "sistema": nome_sistema,
                                "pergunta_id": pid,
                                "pergunta": pergunta_txt,
                                "resposta": res["resposta"],
                                "trilha": res.get("trilha", []),
                            },
                            ensure_ascii=False,
                            indent=1,
                        )
                        + "\n",
                        encoding="utf-8",
                    )
```

(e) Nos dois dicionários acrescentados a `linhas_resultados` e `linhas_manual`, trocar `"veredito_juiz": bool(aval["veredito_juiz"]),` por `"veredito_juiz": veredito_juiz,`. No de `linhas_resultados`, acrescentar depois de `"resposta": res["resposta"],`:

```python
                        "veredito_auto": veredito_auto,
```

(f) No bloco `if verbose:` do laço, trocar a linha de `st_j` por:

```python
                    st_j = "⏳" if veredito_juiz is None else ("✅" if veredito_juiz else "❌")
                    st_a = "✅" if veredito_auto else "❌"
```

e o `print` por:

```python
                    print(
                        f"  [{pid} · {categoria}] Juiz: {st_j} | Auto: {st_a} | Traj: {st_t} | "
                        f"{res['latencia_s']:.2f}s | {res['chamadas_modelo']} calls",
                        flush=True,
                    )
```

(g) Trocar o despacho final (`if judge is not None: ... else: async with MCPJudge(...)`) por:

```python
    if etapa == "run":
        await _rodar_com_juiz(None)
    elif judge is not None:
        await _rodar_com_juiz(judge)
    else:
        async with MCPJudge(
            model=judge_model,
            provider=judge_provider,
            request_delay_s=judge_delay_s,
            max_retries=6,
        ) as active_judge:
            await _rodar_com_juiz(active_judge)
```

- [ ] **Step 4: Implementar a etapa `judge`**

Depois de `executar_benchmark`, acrescentar:

```python
async def julgar_resultados(
    output_dir: str | Path,
    *,
    perguntas: list[dict] | None = None,
    perguntas_path: str | Path | None = None,
    judge: MCPJudge | None = None,
    judge_provider: str | None = None,
    judge_model: str | None = None,
    judge_delay_s: float = 1.0,
    passar_esperado_ao_juiz: bool = False,
    verbose: bool = True,
) -> pd.DataFrame:
    """
    Etapa `judge`: aplica o juiz LLM às respostas já salvas pela etapa `run`.

    Só julga linhas com `veredito_juiz` vazio e grava o CSV a cada linha, então
    pode ser interrompida e retomada. Preserva `veredito_manual` já preenchido.
    """
    out = Path(output_dir)
    csv_res = out / "resultados_execucoes.csv"
    if not csv_res.is_file():
        raise FileNotFoundError(
            f"{csv_res} não existe. Rode antes a etapa 'run' com o mesmo --output-dir."
        )
    lista = perguntas if perguntas is not None else carregar_perguntas(perguntas_path)
    por_id = {p["id"]: p for p in lista}
    linhas = pd.read_csv(csv_res, keep_default_na=False).to_dict(orient="records")

    def _salvar():
        pd.DataFrame(linhas, columns=list(COLUNAS_RESULTADOS)).to_csv(csv_res, index=False)

    async def _julgar(active: MCPJudge):
        for row in linhas:
            if _parse_bool_manual(row.get("veredito_juiz")) is not None:
                continue
            p = por_id[row["pergunta_id"]]
            aval = await active.avaliar(
                pergunta=p["pergunta"],
                resposta=row["resposta"],
                categoria=row["categoria"],
                esperado=p.get("esperado") if passar_esperado_ao_juiz else None,
            )
            row["veredito_juiz"] = bool(aval["veredito_juiz"])
            row["justificativa_juiz"] = aval["justificativa_juiz"]
            row["consultas_juiz_mcp"] = json.dumps(
                aval["consultas_juiz_mcp"], ensure_ascii=False
            )
            _salvar()
            if verbose:
                st = "✅" if row["veredito_juiz"] else "❌"
                print(f"  [{row['sistema']} · {row['pergunta_id']}] Juiz: {st}", flush=True)

    if judge is not None:
        await _julgar(judge)
    else:
        async with MCPJudge(
            model=judge_model,
            provider=judge_provider,
            request_delay_s=judge_delay_s,
            max_retries=6,
        ) as active_judge:
            await _julgar(active_judge)

    csv_man = out / "verificacao_manual.csv"
    manuais: dict[tuple[str, str], str] = {}
    if csv_man.is_file():
        for row in pd.read_csv(csv_man, keep_default_na=False).to_dict(orient="records"):
            manuais[(str(row["sistema"]), str(row["pergunta_id"]))] = row.get(
                "veredito_manual", ""
            )
    pd.DataFrame(
        [
            {
                "sistema": row["sistema"],
                "pergunta_id": row["pergunta_id"],
                "categoria": row["categoria"],
                "pergunta": por_id[row["pergunta_id"]]["pergunta"],
                "resposta": row["resposta"],
                "veredito_juiz": row["veredito_juiz"],
                "justificativa_juiz": row["justificativa_juiz"],
                "veredito_manual": manuais.get(
                    (str(row["sistema"]), str(row["pergunta_id"])), ""
                ),
            }
            for row in linhas
        ],
        columns=list(COLUNAS_VERIFICACAO_MANUAL),
    ).to_csv(csv_man, index=False)

    df = pd.DataFrame(linhas, columns=list(COLUNAS_RESULTADOS))
    df["veredito_juiz"] = df["veredito_juiz"].map(_parse_bool_manual)
    return df
```

- [ ] **Step 5: Ligar na CLI**

(a) Em `executar_benchmark_completo_cli`, acrescentar à assinatura `etapa: str = "all",` e `timeout_pergunta_s: float = 180.0,`, e repassar ambos na chamada final:

```python
            resume=resume,
            etapa=etapa,
            timeout_pergunta_s=timeout_pergunta_s,
```

(b) Em `main`, antes de `args = parser.parse_args(argv)`:

```python
    parser.add_argument(
        "--etapa",
        default="all",
        choices=["run", "judge", "all"],
        help=(
            "run: executa os agentes, checagem automática e trilhas (sem Groq); "
            "judge: aplica o juiz às respostas já salvas; all: as duas juntas"
        ),
    )
    parser.add_argument(
        "--timeout-pergunta",
        type=float,
        default=180.0,
        help="Tempo máximo por pergunta, em segundos",
    )
```

(c) Substituir tudo o que vem depois de `args = parser.parse_args(argv)` até o fim de `main` por:

```python
    if args.etapa == "judge":
        df_res = asyncio.run(
            julgar_resultados(
                args.output_dir,
                perguntas_path=args.perguntas,
                judge_provider=args.judge_provider,
                judge_model=args.judge_model,
                judge_delay_s=args.delay_judge,
            )
        )
        print("\n=== RESUMO POR SISTEMA ===")
        print(resumo_metricas_por_sistema(df_res).to_string(index=False))
        return

    df_res, _df_manual, arquivos = asyncio.run(
        executar_benchmark_completo_cli(
            perguntas_path=args.perguntas,
            output_dir=args.output_dir,
            modelo_local=args.model,
            judge_provider=args.judge_provider,
            judge_model=args.judge_model,
            judge_delay_s=args.delay_judge,
            sistemas_filtro=args.sistemas,
            resume=args.resume,
            etapa=args.etapa,
            timeout_pergunta_s=args.timeout_pergunta,
        )
    )
    if args.etapa == "run":
        print("\n=== ACERTO PELA CHECAGEM AUTOMÁTICA (juiz pendente) ===")
        print(
            df_res.groupby("sistema", sort=False)["veredito_auto"]
            .agg(acertos="sum", perguntas="count")
            .to_string()
        )
    else:
        print("\n=== RESUMO POR SISTEMA ===")
        print(resumo_metricas_por_sistema(df_res).to_string(index=False))
    print("\nArquivos gerados:")
    for chave, caminho in arquivos.items():
        print(f"  - {chave}: {caminho}")
```

- [ ] **Step 6: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -q`
Expected: tudo passa, incluindo `test_evaluate_pipeline_generates_ambiente_and_csvs` (modo `all`, inalterado).

Run: `PYTHONPATH=src .venv/bin/python -m eleicao_ma.evaluate --help`
Expected: a ajuda lista `--etapa {run,judge,all}` e `--timeout-pergunta`.

- [ ] **Step 7: Commit**

```bash
git add src/eleicao_ma/evaluate.py tests/test_judge_and_eval.py
git commit -m "feat: etapas run e judge no avaliador, com trilhas e veredito automatico"
```

---

### Task 7: Reexecutar o benchmark em `results/v3/`

**Files:**
- Create (gerados): `results/v3/resultados_execucoes.csv`, `results/v3/verificacao_manual.csv`, `results/v3/ambiente.json`, `results/v3/trilhas/<sistema>/<Qxx>.json`

**Interfaces:**
- Consumes: CLI da Task 6; Ollama com `qwen3:8b`.
- Produces: 192 linhas (6 sistemas × 32 perguntas) e 192 trilhas, que o Plano 2 lê.

- [ ] **Step 1: Conferir o Ollama**

```bash
curl -s http://localhost:11434/api/tags | grep -o '"name":"qwen3:8b"'
```

Expected: `"name":"qwen3:8b"`. Se não responder, peça ao usuário para iniciar o Ollama (`ollama serve`) e repita.

- [ ] **Step 2: Ensaio com dois sistemas**

```bash
PYTHONPATH=src .venv/bin/python -m eleicao_ma.evaluate --etapa run --output-dir results/v3 --sistemas langgraph_unico crewai_unico
```

Expected: 64 linhas impressas no formato `[Qxx · categoria] Juiz: ⏳ | Auto: … | Traj: …`, nenhuma com `ERRO DE EXECUÇÃO` na resposta. Rode em segundo plano; leva alguns minutos.

Conferir as trilhas dos dois frameworks:

```bash
.venv/bin/python - <<'PY'
import json, pathlib, collections
for sistema in ("langgraph_unico", "crewai_unico"):
    tipos = collections.Counter()
    for f in sorted(pathlib.Path("results/v3/trilhas", sistema).glob("Q*.json")):
        for e in json.loads(f.read_text(encoding="utf-8"))["trilha"]:
            tipos[e["tipo"]] += 1
    print(sistema, dict(tipos))
PY
```

Expected: os dois sistemas têm contagens positivas de `modelo` e `ferramenta`. Se `crewai_unico` vier com zero eventos, o event bus do CrewAI não entregou eventos: pare e reporte, pois a Arena depende disso.

- [ ] **Step 3: Rodada completa**

```bash
PYTHONPATH=src .venv/bin/python -m eleicao_ma.evaluate --etapa run --output-dir results/v3 --resume
```

Rode em segundo plano (estimativa: 1–2 h num M4 de 16 GB). O `--resume` pula as 64 execuções do ensaio. Se o processo for interrompido, repita o mesmo comando.

- [ ] **Step 4: Verificar o resultado**

```bash
.venv/bin/python - <<'PY'
import pandas as pd, pathlib
df = pd.read_csv("results/v3/resultados_execucoes.csv")
assert len(df) == 192, len(df)
assert df.groupby("sistema").size().eq(32).all()
assert len(list(pathlib.Path("results/v3/trilhas").glob("*/Q*.json"))) == 192
erros = df[df["resposta"].astype(str).str.startswith("ERRO DE EXECUÇÃO")]
print("execuções com erro:", len(erros))
print(erros[["sistema", "pergunta_id", "resposta"]].to_string(index=False))
nucleo = df["pergunta_id"].str[1:].astype(int) <= 20
print(df[nucleo].groupby("sistema", sort=False)["veredito_auto"].mean().round(3))
print(df[~nucleo].groupby("sistema", sort=False)["veredito_auto"].mean().round(3))
PY
```

Expected: as três asserções passam. Reporte ao usuário, sem filtrar: o número de execuções com erro (timeouts aparecem aqui) e o acerto automático por sistema, separado em núcleo e novas. Se houver execuções com erro por timeout, pergunte ao usuário se deve repeti-las com `--timeout-pergunta` maior; não apague linhas por conta própria.

- [ ] **Step 5: Limpar cópias e commitar**

A CLI grava uma cópia `resultados_execucoes_<timestamp>.csv` a cada invocação; elas não são necessárias.

```bash
rm -f results/v3/resultados_execucoes_2*.csv
git add results/v3
git commit -m "data: rodada v3 com 10 ferramentas, 32 perguntas e trilhas (juiz pendente)"
```

---

## Depois deste plano

- **Etapa `judge`** (item 8 da spec), quando o usuário definir `GROQ_API_KEY` no terminal:
  `PYTHONPATH=src .venv/bin/python -m eleicao_ma.evaluate --etapa judge --output-dir results/v3`
- **Plano 2 — site**: `scripts/build_site_data.py`, malha do IBGE, `site/`, workflow do Pages e atualização do README (tabela de ferramentas, estrutura, seção da rodada v3). Escrito depois da Task 7, com as trilhas reais em mãos.
