"""Gera os JSONs estáticos que a página em site/ consome.

Uso (a partir da raiz do repositório):

    PYTHONPATH=src python scripts/build_site_data.py [--results results/v3]

Lê o CSV BUWeb (pelas mesmas funções de eleicao_ma.tools que os agentes usam),
a malha municipal em site/geo/ e os resultados/trilhas do benchmark, e escreve
site/data/. Não acessa a rede.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pandas as pd

from eleicao_ma import tools
from eleicao_ma.systems import SYSTEM_SPECS

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DATA = SITE / "data"
GEO_DIR = SITE / "geo"

# Nome no TSE (normalizado) → nome no IBGE (normalizado), quando diferem.
EXCECOES_NOME = {"BOA SAUDE": "JANUARIO CICCO"}

# Ordem fixa dos candidatos em todos os arquivos: [polo 0, polo 1].
# Polo 0 é o candidato do PT em cada cargo; a página dá a cada polo uma cor fixa.
PARTIDO_POLO_0 = "PT"
PASSO_MINUTOS = 2

EXEMPLOS_FERRAMENTAS = [
    ("search_secoes", "Lista e ranqueia seções por votos, abstenções, comparecimento ou biometria.",
     {"municipio": "Natal", "ordenar_por": "abstencoes", "top_n": 3}),
    ("secao_details", "Todos os dados de uma seção: aptos, comparecimento, abstenções, biometria e votos.",
     {"zona": 3, "secao": 505}),
    ("compare_secoes", "Compara duas seções lado a lado.",
     {"zona_a": 3, "secao_a": 505, "zona_b": 3, "secao_b": 504, "tipo_voto": "Nulo"}),
    ("soma_secoes", "Soma os votos de duas seções.",
     {"zona_a": 3, "secao_a": 505, "zona_b": 3, "secao_b": 504, "tipo_voto": "Nulo"}),
    ("total_por_tipo", "Só o somatório de votos de um tipo; não lista seções.",
     {"tipo_voto": "Nulo", "cargo": "Presidente"}),
    ("total_sem_biometria", "Eleitores sem biometria válida, no total, por zona ou município.",
     {"municipio": "MOSSORÓ"}),
    ("resultado_candidatos", "Votos e percentual por candidato, e o vencedor, no estado, município ou zona.",
     {"cargo": "Governador", "municipio": "Mossoró"}),
    ("ranking_municipios", "Ranqueia municípios por comparecimento, abstenção, biometria ou votação de um candidato.",
     {"metrica": "abstencao_pct", "top_n": 3}),
    ("voto_cruzado", "Seções em que os mais votados para Presidente e Governador são de partidos diferentes.",
     {"municipio": "Mossoró", "top_n": 2}),
    ("secoes_atipicas", "Seções fora do padrão: quase unanimidade, abstenção extrema, encerramento tardio.",
     {"criterio": "abstencao", "top_n": 3}),
]
FERRAMENTAS_NOVAS = {"resultado_candidatos", "ranking_municipios", "voto_cruzado", "secoes_atipicas"}


def _escrever(caminho: Path, obj) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def candidatos_por_cargo() -> dict[str, list[dict]]:
    """Por cargo, os dois candidatos na ordem [polo 0, polo 1]."""
    saida = {}
    for cargo in tools.CARGOS:
        cands = tools.resultado_candidatos(cargo=cargo)["candidatos"]
        cands = sorted(cands, key=lambda c: c["partido"] != PARTIDO_POLO_0)
        if len(cands) != 2 or cands[0]["partido"] != PARTIDO_POLO_0:
            raise ValueError(f"Esperava dois candidatos para {cargo}, um do {PARTIDO_POLO_0}: {cands}")
        saida[cargo] = cands
    return saida


def tabela_secoes(cands: dict[str, list[dict]]) -> pd.DataFrame:
    """Uma linha por seção com votos dos quatro candidatos, brancos/nulos e horários."""
    s = tools.SECOES.copy()
    chave = ["ZONA_N", "SECAO_N"]
    bu = tools.bu
    for prefixo, cargo in (("G", "Governador"), ("P", "Presidente")):
        do_cargo = bu[bu.DS_CARGO_PERGUNTA == cargo]
        for i, cand in enumerate(cands[cargo]):
            votos = (
                do_cargo[do_cargo.NM_VOTAVEL == cand["candidato"]]
                .groupby(chave)["QT_VOTOS_N"].sum().rename(f"{prefixo}{i}")
            )
            s = s.join(votos, on=chave)
        for tipo, sufixo in (("Branco", "B"), ("Nulo", "N")):
            votos = (
                do_cargo[do_cargo.DS_TIPO_VOTAVEL == tipo]
                .groupby(chave)["QT_VOTOS_N"].sum().rename(f"{prefixo}{sufixo}")
            )
            s = s.join(votos, on=chave)
    colunas_votos = ["G0", "G1", "GB", "GN", "P0", "P1", "PB", "PN"]
    s[colunas_votos] = s[colunas_votos].fillna(0).astype(int)

    extras = bu.drop_duplicates(subset=chave).set_index(chave)[["DT_BU_RECEBIDO", "CD_MUNICIPIO"]]
    s = s.join(extras, on=chave)
    s["RECEBIDO"] = pd.to_datetime(s["DT_BU_RECEBIDO"])

    pres = tools.VENCEDORES.xs("Presidente", level="DS_CARGO_PERGUNTA")
    gov = tools.VENCEDORES.xs("Governador", level="DS_CARGO_PERGUNTA")
    idx = pd.MultiIndex.from_frame(s[chave])
    p, g = pres.reindex(idx), gov.reindex(idx)
    valida = (p["MARGEM_PP"].values > 0) & (g["MARGEM_PP"].values > 0)
    s["ANALISADA"] = valida
    s["CRUZADA"] = valida & (p["SG_PARTIDO"].values != g["SG_PARTIDO"].values)
    return s


def carregar_malha() -> tuple[dict, dict[str, str]]:
    """Devolve (geojson bruto do IBGE, {nome normalizado: código IBGE})."""
    malha = json.loads((GEO_DIR / "rn_municipios_ibge.geojson").read_text(encoding="utf-8"))
    nomes = json.loads((GEO_DIR / "rn_municipios_nomes.json").read_text(encoding="utf-8"))
    return malha, {tools._norm(n["nome"]): str(n["id"]) for n in nomes}


def codigo_ibge(nome_norm: str, por_nome: dict[str, str]) -> str:
    alvo = EXCECOES_NOME.get(nome_norm, nome_norm)
    if alvo not in por_nome:
        raise KeyError(f"Município '{nome_norm}' sem correspondência na malha do IBGE")
    return por_nome[alvo]


def gerar_municipios(s: pd.DataFrame, por_nome: dict[str, str]) -> list[dict]:
    somas = ["APTOS", "COMPARECIMENTO", "ABSTENCOES", "SEM_BIOMETRIA",
             "G0", "G1", "GB", "GN", "P0", "P1", "PB", "PN", "CRUZADA", "ANALISADA"]
    g = s.groupby(["NM_MUNICIPIO", "MUNICIPIO_NORM"])
    m = g[somas].sum().join(g.size().rename("SECOES")).join(g["ZONA_N"].nunique().rename("ZONAS"))
    saida = []
    for (nome, norm), l in m.iterrows():
        saida.append({
            "ibge": codigo_ibge(norm, por_nome),
            "nome": nome,
            "secoes": int(l.SECOES), "zonas": int(l.ZONAS),
            "aptos": int(l.APTOS), "comp": int(l.COMPARECIMENTO),
            "abst": int(l.ABSTENCOES), "semBio": int(l.SEM_BIOMETRIA),
            "gov": [int(l.G0), int(l.G1), int(l.GB), int(l.GN)],
            "pres": [int(l.P0), int(l.P1), int(l.PB), int(l.PN)],
            "cruzadas": int(l.CRUZADA), "analisadas": int(l.ANALISADA),
        })
    return sorted(saida, key=lambda d: d["nome"])


def gerar_apuracao(s: pd.DataFrame, por_nome: dict[str, str]) -> dict:
    """Série acumulada por município, só nos passos em que algo chegou."""
    s = s.assign(
        PASSO=s["RECEBIDO"].dt.floor(f"{PASSO_MINUTOS}min"),
        IBGE=s["MUNICIPIO_NORM"].map(lambda n: codigo_ibge(n, por_nome)),
    )
    passos = sorted(s["PASSO"].unique())
    indice = {p: i for i, p in enumerate(passos)}
    s["I"] = s["PASSO"].map(indice)
    cols = ["G0", "G1", "P0", "P1"]

    por_passo = s.groupby("I")[cols].sum().join(s.groupby("I").size().rename("N"))
    estado = por_passo.reindex(range(len(passos)), fill_value=0).cumsum()

    municipios = {}
    for ibge, grupo in s.groupby("IBGE"):
        acum = (
            grupo.groupby("I")[cols].sum().join(grupo.groupby("I").size().rename("N")).cumsum()
        )
        municipios[ibge] = [[int(i), *map(int, linha)] for i, linha in zip(acum.index, acum.values)]
    return {
        "passoMinutos": PASSO_MINUTOS,
        "passos": [pd.Timestamp(p).strftime("%H:%M") for p in passos],
        "colunas": ["i", "g0", "g1", "p0", "p1", "secoes"],
        "estado": [list(map(int, linha)) for linha in estado.values],
        "municipios": municipios,
    }


def gerar_secoes(s: pd.DataFrame, por_nome: dict[str, str]) -> None:
    destino = DATA / "secoes"
    if destino.exists():
        shutil.rmtree(destino)
    colunas = ["zona", "secao", "aptos", "comp", "abst", "semBio",
               "g0", "g1", "p0", "p1", "cruzada", "agregada", "encerramento", "recebido"]
    for norm, grupo in s.groupby("MUNICIPIO_NORM"):
        linhas = [
            [int(l.ZONA_N), int(l.SECAO_N), int(l.APTOS), int(l.COMPARECIMENTO),
             int(l.ABSTENCOES), int(l.SEM_BIOMETRIA), int(l.G0), int(l.G1), int(l.P0), int(l.P1),
             int(bool(l.CRUZADA)), int(bool(l.AGREGADA)),
             str(l.DT_ENCERRAMENTO)[11:16], l.RECEBIDO.strftime("%H:%M")]
            for l in grupo.sort_values(["ZONA_N", "SECAO_N"]).itertuples()
        ]
        _escrever(destino / f"{codigo_ibge(norm, por_nome)}.json", {"colunas": colunas, "linhas": linhas})


def gerar_geojson(malha: dict, municipios: list[dict]) -> dict:
    nome_por_ibge = {m["ibge"]: m["nome"] for m in municipios}

    def arredondar(coords):
        if isinstance(coords[0], (int, float)):
            return [round(coords[0], 4), round(coords[1], 4)]
        return [arredondar(c) for c in coords]

    feicoes = []
    for f in malha["features"]:
        ibge = str(f["properties"]["codarea"])
        if ibge not in nome_por_ibge:
            raise KeyError(f"Feição {ibge} da malha sem município correspondente no BU")
        feicoes.append({
            "type": "Feature",
            "properties": {"ibge": ibge, "nome": nome_por_ibge[ibge]},
            "geometry": {"type": f["geometry"]["type"],
                         "coordinates": arredondar(f["geometry"]["coordinates"])},
        })
    return {"type": "FeatureCollection", "features": feicoes}


def gerar_resumo(s: pd.DataFrame, cands: dict[str, list[dict]]) -> dict:
    cruz = tools.voto_cruzado(top_n=10)
    return {
        "secoes": int(len(s)),
        "municipios": int(s["NM_MUNICIPIO"].nunique()),
        "zonas": int(s["ZONA_N"].nunique()),
        "aptos": int(s["APTOS"].sum()),
        "comparecimento": int(s["COMPARECIMENTO"].sum()),
        "abstencoes": int(s["ABSTENCOES"].sum()),
        "semBiometria": int(s["SEM_BIOMETRIA"].sum()),
        "cargos": {
            cargo: {
                "candidatos": cands[cargo],
                **{k: tools.resultado_candidatos(cargo=cargo)[k]
                   for k in ("votos_validos", "brancos", "nulos", "vencedor", "diferenca_votos")},
            }
            for cargo in tools.CARGOS
        },
        "votoCruzado": {k: cruz[k] for k in
                        ("secoes_analisadas", "secoes_cruzadas", "percentual", "combinacoes", "secoes")},
        "atipicas": {c: tools.secoes_atipicas(criterio=c, top_n=8)["secoes"]
                     for c in tools.CRITERIOS_ATIPICAS},
    }


def gerar_ferramentas() -> list[dict]:
    return [
        {"nome": nome, "descricao": desc, "nova": nome in FERRAMENTAS_NOVAS,
         "exemplo": {"argumentos": args, "retorno": tools.FUNCTIONS[nome](**args)}}
        for nome, desc, args in EXEMPLOS_FERRAMENTAS
    ]


def _bool_ou_none(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or v == "":
        return None
    return str(v).strip().lower() == "true"


def gerar_arena(results_dir: Path) -> dict:
    """Índice da Arena + um arquivo por pergunta com as trilhas de todos os sistemas."""
    perguntas = json.loads((ROOT / "data" / "perguntas.json").read_text(encoding="utf-8"))
    csv = results_dir / "resultados_execucoes.csv"
    linhas = pd.read_csv(csv, keep_default_na=False).to_dict(orient="records") if csv.is_file() else []
    ambiente = results_dir / "ambiente.json"

    destino = DATA / "trilhas"
    if destino.exists():
        shutil.rmtree(destino)
    por_pergunta: dict[str, dict] = {p["id"]: {} for p in perguntas}
    execucoes = []
    for r in linhas:
        sistema, pid = r["sistema"], r["pergunta_id"]
        metricas = {
            "sistema": sistema, "pergunta": pid,
            "auto": _bool_ou_none(r.get("veredito_auto")),
            "juiz": _bool_ou_none(r.get("veredito_juiz")),
            "justificativa": r.get("justificativa_juiz") or None,
            "trajetoria": _bool_ou_none(r.get("trajetoria_ok")),
            "latencia": float(r["latencia_s"]),
            "tokensIn": int(float(r["tokens_entrada"])),
            "tokensOut": int(float(r["tokens_saida"])),
            "chamadasModelo": int(float(r["chamadas_modelo"])),
            "chamadasFerramentas": int(float(r["chamadas_ferramentas"])),
            "erro": str(r["resposta"]).startswith("ERRO DE EXECUÇÃO"),
        }
        execucoes.append(metricas)
        arq = results_dir / "trilhas" / sistema / f"{pid}.json"
        trilha = json.loads(arq.read_text(encoding="utf-8"))["trilha"] if arq.is_file() else []
        por_pergunta[pid][sistema] = {**metricas, "resposta": r["resposta"], "trilha": trilha}
    for pid, dados in por_pergunta.items():
        if dados:
            _escrever(destino / f"{pid}.json", dados)

    com_dados = {e["sistema"] for e in execucoes}
    return {
        "sistemas": [
            {"id": sid, "framework": fw, "arquitetura": arq, "disponivel": sid in com_dados}
            for sid, (fw, arq) in SYSTEM_SPECS.items()
        ],
        "perguntas": [
            {k: p.get(k) for k in
             ("id", "pergunta", "categoria", "ferramenta_esperada", "tipo", "esperado", "conjunto")}
            for p in perguntas
        ],
        "execucoes": execucoes,
        "ambiente": json.loads(ambiente.read_text(encoding="utf-8")) if ambiente.is_file() else None,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", default=str(ROOT / "results" / "v3"),
                        help="Diretório com resultados_execucoes.csv e trilhas/ (padrão: results/v3)")
    args = parser.parse_args(argv)

    cands = candidatos_por_cargo()
    s = tabela_secoes(cands)
    malha, por_nome = carregar_malha()
    municipios = gerar_municipios(s, por_nome)

    _escrever(DATA / "resumo.json", gerar_resumo(s, cands))
    _escrever(DATA / "municipios.json", municipios)
    _escrever(DATA / "apuracao.json", gerar_apuracao(s, por_nome))
    _escrever(DATA / "rn.geojson", gerar_geojson(malha, municipios))
    _escrever(DATA / "ferramentas.json", gerar_ferramentas())
    _escrever(DATA / "arena.json", gerar_arena(Path(args.results)))
    gerar_secoes(s, por_nome)

    total = sum(f.stat().st_size for f in DATA.rglob("*.json")) + (DATA / "rn.geojson").stat().st_size
    print(f"site/data gerado: {len(municipios)} municípios, {len(s)} seções, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
