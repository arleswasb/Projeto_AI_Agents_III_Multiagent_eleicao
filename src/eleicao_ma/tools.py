"""As ferramentas de auditoria eleitoral do agente."""
import unicodedata

import pandas as pd

from .data import _clean_opt, _num, _parse_int, load_bu

bu = load_bu()

TIPOS = ("Nulo", "Branco", "Nominal")
CARGOS = ("Governador", "Presidente")


def _validar_tipo_voto(tipo_voto):
    tipo_voto = _clean_opt(tipo_voto)
    if tipo_voto is not None and tipo_voto not in TIPOS:
        return None, {
            "error": (
                f"tipo_voto '{tipo_voto}' inválido. "
                "Use 'Nulo', 'Branco' ou 'Nominal'."
            )
        }
    return tipo_voto, None


def _validar_cargo(cargo):
    cargo = _clean_opt(cargo)
    if cargo is not None and cargo not in CARGOS:
        return None, {
            "error": f"cargo '{cargo}' inválido. Use 'Governador' ou 'Presidente'."
        }
    return cargo, None


METRICAS_MUNICIPIO = (
    "comparecimento_pct",
    "abstencao_pct",
    "sem_biometria_pct",
    "votos_candidato_pct",
)
CRITERIOS_ATIPICAS = ("unanimidade", "abstencao", "encerramento_tardio")
ORDENS = ("desc", "asc")
ORDENACOES = {
    "votos": "QT_VOTOS_N",
    "abstencoes": "ABSTENCOES",
    "comparecimento": "COMPARECIMENTO",
    "sem_biometria": "SEM_BIOMETRIA",
}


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


def total_por_tipo(tipo_voto=None, cargo=None):
    """Devolve só o somatório de votos de um tipo (um número), opcionalmente por cargo.

    Não lista nem ranqueia seções: para "qual seção tem mais votos", use search_secoes.
    """
    tipo_voto, err = _validar_tipo_voto(tipo_voto)
    if err:
        return err
    cargo, err = _validar_cargo(cargo)
    if err:
        return err

    r = bu.copy()
    if tipo_voto is not None:
        r = r[r.DS_TIPO_VOTAVEL == tipo_voto]
    if cargo is not None:
        r = r[r.DS_CARGO_PERGUNTA == cargo]

    if r.empty:
        return {"error": "nenhum voto encontrado com esses filtros"}

    return {
        "total_votos": int(r["QT_VOTOS_N"].sum()),
        "tipo_voto": tipo_voto,
        "cargo": cargo,
        "linhas": len(r),
    }


def total_sem_biometria(zona=None, municipio=None, **kwargs):
    """Total de eleitores sem biometria válida, opcionalmente por zona ou município."""
    zona = _clean_opt(zona)
    municipio = _clean_opt(municipio)

    r = bu.copy()
    if zona is not None:
        z, err = _parse_int(zona, "zona")
        if err:
            return err
        if z <= 0:
            return {
                "error": (
                    f"zona {z} não existe. "
                    "Omita o parâmetro zona para consultar todas as zonas."
                )
            }
        r = r[r["ZONA_N"] == z]
    if municipio is not None:
        r = r[r.NM_MUNICIPIO.str.upper() == str(municipio).strip().upper()]

    if r.empty:
        return {"error": "nenhuma seção encontrada com esses filtros"}

    # biometria é por seção — deduplica para não contar uma vez por linha de voto
    por_secao = r.drop_duplicates(subset=["ZONA_N", "SECAO_N"])
    biom = pd.to_numeric(
        por_secao["QT_ELEI_BIOM_SEM_HABILITACAO"], errors="coerce"
    ).fillna(0)
    aptos_s = pd.to_numeric(por_secao["QT_APTOS"], errors="coerce").fillna(0)

    total = int(biom.sum())
    aptos = int(aptos_s.sum())

    return {
        "total_sem_biometria": total,
        "total_aptos": aptos,
        "percentual": round(100 * total / aptos, 2) if aptos else None,
        "secoes": len(por_secao),
        "filtros": {"zona": zona, "municipio": municipio},
    }


def secao_details(zona=None, secao=None):
    """Todos os dados de uma seção."""
    z, err = _parse_int(zona, "zona")
    if err:
        return err
    s, err = _parse_int(secao, "secao")
    if err:
        return err

    r = bu[(bu["ZONA_N"] == z) & (bu["SECAO_N"] == s)]
    if r.empty:
        return {"error": f"seção {z}/{s} não encontrada"}

    primeira = r.iloc[0]
    votos = (
        r.groupby(["DS_CARGO_PERGUNTA", "DS_TIPO_VOTAVEL"], as_index=False)["QT_VOTOS_N"]
        .sum()
        .assign(QT_VOTOS=lambda d: d["QT_VOTOS_N"].astype(int))
        .drop(columns="QT_VOTOS_N")
        .to_dict(orient="records")
    )

    return {
        "zona": int(z),
        "secao": int(s),
        "municipio": primeira["NM_MUNICIPIO"],
        "aptos": int(_num(primeira["QT_APTOS"])),
        "comparecimento": int(_num(primeira["QT_COMPARECIMENTO"])),
        "abstencoes": int(_num(primeira["QT_ABSTENCOES"])),
        "sem_biometria": int(_num(primeira["QT_ELEI_BIOM_SEM_HABILITACAO"])),
        "votos": votos,
    }


def compare_secoes(zona_a=None, secao_a=None, zona_b=None, secao_b=None, tipo_voto=None):
    """Compara duas seções lado a lado, agregando por cargo."""
    tipo_voto, err = _validar_tipo_voto(tipo_voto)
    if err:
        return err

    pares = [
        ("zona_a", zona_a),
        ("secao_a", secao_a),
        ("zona_b", zona_b),
        ("secao_b", secao_b),
    ]
    ids = []
    for nome, valor in pares:
        v, err = _parse_int(valor, nome)
        if err:
            return err
        ids.append(v)

    secoes = []
    for i in range(0, 4, 2):
        z, s = ids[i], ids[i + 1]
        r_full = bu[(bu["ZONA_N"] == z) & (bu["SECAO_N"] == s)]
        if r_full.empty:
            return {"error": f"seção {z}/{s} não encontrada"}

        r = r_full if tipo_voto is None else r_full[r_full.DS_TIPO_VOTAVEL == tipo_voto]
        primeira = r_full.iloc[0]
        votos_cargo = r.groupby("DS_CARGO_PERGUNTA")["QT_VOTOS_N"].sum().to_dict()

        secoes.append(
            {
                "chave": f"{z}/{s}",
                "NR_ZONA": int(primeira["ZONA_N"]),
                "NR_SECAO": int(primeira["SECAO_N"]),
                "NM_MUNICIPIO": primeira["NM_MUNICIPIO"],
                "QT_APTOS": int(_num(primeira["QT_APTOS"])),
                "QT_COMPARECIMENTO": int(_num(primeira["QT_COMPARECIMENTO"])),
                "QT_ABSTENCOES": int(_num(primeira["QT_ABSTENCOES"])),
                "votos_por_cargo": {k: int(v) for k, v in votos_cargo.items()},
                "total_votos": int(r["QT_VOTOS_N"].sum()),
                "AGREGADA": bool(primeira["AGREGADA"]),
                "DS_SECOES_AGREGADAS": primeira["DS_SECOES_AGREGADAS"],
            }
        )

    a, b = secoes[0], secoes[1]
    best = {
        "mais_aptos": [a["chave"] if a["QT_APTOS"] >= b["QT_APTOS"] else b["chave"]],
        "mais_comparecimento": [
            a["chave"] if a["QT_COMPARECIMENTO"] >= b["QT_COMPARECIMENTO"] else b["chave"]
        ],
        "mais_abstencoes": [
            a["chave"] if a["QT_ABSTENCOES"] >= b["QT_ABSTENCOES"] else b["chave"]
        ],
        "mais_votos": [
            a["chave"] if a["total_votos"] >= b["total_votos"] else b["chave"]
        ],
    }

    vencedor = best["mais_votos"][0]
    resposta = (
        f"{a['chave']} tem mais votos: {a['total_votos']} vs {b['total_votos']}"
        if vencedor == a["chave"]
        else f"{b['chave']} tem mais votos: {b['total_votos']} vs {a['total_votos']}"
    )

    resultado = {
        "resposta": resposta,
        "secoes": secoes,
        "best": best,
        "tipo_voto_aplicado": tipo_voto,
    }

    agregadas = [s["chave"] for s in secoes if s["AGREGADA"]]
    if agregadas:
        resultado["aviso"] = (
            f"As seções {', '.join(agregadas)} são CONSOLIDADAS. "
            "QT_APTOS, QT_COMPARECIMENTO e QT_ABSTENCOES não são "
            "comparáveis entre elas e uma seção individual."
        )

    return resultado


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


def soma_secoes(zona_a=None, secao_a=None, zona_b=None, secao_b=None, tipo_voto=None):
    """Soma os votos de duas seções, opcionalmente filtrado por tipo de voto."""
    tipo_voto, err = _validar_tipo_voto(tipo_voto)
    if err:
        return err

    ids = []
    for nome, valor in (
        ("zona_a", zona_a),
        ("secao_a", secao_a),
        ("zona_b", zona_b),
        ("secao_b", secao_b),
    ):
        v, err = _parse_int(valor, nome)
        if err:
            return err
        ids.append(v)

    total = 0
    detalhe = []
    for i in range(0, 4, 2):
        z, s = ids[i], ids[i + 1]
        r_full = bu[(bu["ZONA_N"] == z) & (bu["SECAO_N"] == s)]
        if r_full.empty:
            return {"error": f"seção {z}/{s} não encontrada"}
        r = r_full if tipo_voto is None else r_full[r_full.DS_TIPO_VOTAVEL == tipo_voto]
        subtotal = int(r["QT_VOTOS_N"].sum())
        total += subtotal
        detalhe.append({"chave": f"{z}/{s}", "votos": subtotal})

    return {
        "total": total,
        "detalhe": detalhe,
        "tipo_voto": tipo_voto,
        "resposta": f"Total: {total} ({' + '.join(str(d['votos']) for d in detalhe)})",
    }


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


FUNCTIONS = {
    "search_secoes": search_secoes,
    "secao_details": secao_details,
    "compare_secoes": compare_secoes,
    "total_por_tipo": total_por_tipo,
    "total_sem_biometria": total_sem_biometria,
    "soma_secoes": soma_secoes,
    "resultado_candidatos": resultado_candidatos,
    "ranking_municipios": ranking_municipios,
    "voto_cruzado": voto_cruzado,
    "secoes_atipicas": secoes_atipicas,
}

__all__ = [
    "FUNCTIONS",
    "search_secoes",
    "secao_details",
    "compare_secoes",
    "total_por_tipo",
    "total_sem_biometria",
    "soma_secoes",
    "resultado_candidatos",
    "ranking_municipios",
    "voto_cruzado",
    "secoes_atipicas",
]
