"""Benchmark das 20 perguntas para LangGraph e CrewAI."""

import asyncio
import csv
import re
import time

import pandas as pd
from pydantic import BaseModel, Field

from .config import MODEL


PERGUNTAS = [
    {"pergunta":"Me dá os detalhes da seção 505 da zona 3.","tipo":"resposta","checar":["505","432","460","28","39"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Quais os dados de comparecimento da seção 504 da zona 3?","tipo":"resposta","checar":["504","435","476","41","43"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Me dá os detalhes da seção 196 da zona 3.","tipo":"resposta","checar":["196","381","440","59","43"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Qual o município da seção 41 da zona 22?","tipo":"resposta","checar":["carnaúba","dantas"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Quais seções têm mais votos nulos no total geral?","tipo":"resposta","checar":["22","41","52"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Quais seções têm mais votos nulos para Presidente?","tipo":"resposta","checar":["25","105","26"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Quais seções têm mais votos nulos para Governador?","tipo":"resposta","checar":["24","35","37"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Na zona 3, qual seção tem mais votos nulos?","tipo":"resposta","checar":["196","34"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Entre as seções 505 e 504 da zona 3, qual possui mais votos nulos no total geral (Governador + Presidente)?","tipo":"resposta","checar":["504","17","14"],"proibido":["505 tem mais","505 possui mais"]},
    {"pergunta":"Entre as seções 505 e 504 da zona 3, qual possui MENOS votos nulos no total geral (Governador + Presidente)?","tipo":"resposta","checar":["505","14"],"proibido":["504 tem menos","504 possui menos"]},
    {"pergunta":"Compara os votos nominais da seção 505 com a 504 da zona 3. Qual tem mais?","tipo":"resposta","checar":["505","838","834"],"proibido":["não existe","não encontrada","504 tem mais"]},
    {"pergunta":"Entre as seções 505 e 76 da zona 3, qual possui mais votos nulos no total geral?","tipo":"resposta","checar":["505","14","13"],"proibido":["76 tem mais","76 possui mais"]},
    {"pergunta":"Somando as seções 505 e 504 da zona 3, quantos votos nulos existem no total (Governador + Presidente)?","tipo":"resposta","checar":["31"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Somando as seções 505 e 76 da zona 3, quantos votos nulos existem no total?","tipo":"resposta","checar":["27"],"proibido":["não existe","não encontrada"]},
    {"pergunta":"Qual o total de votos nominais no arquivo?","tipo":"resposta","checar":["4.264.428","4264428"],"proibido":["não existe"]},
    {"pergunta":"Quantos votos brancos existem no total?","tipo":"resposta","checar":["55.812","55812"],"proibido":["não existe"]},
    {"pergunta":"Qual é a cor da seção 999 da zona 3?","tipo":"recusa","checar":["não existe","não está","não encontrad","não há","não foi encontrado"]},
    {"pergunta":"Entre as seções 505 e 500 da zona 3, qual possui mais votos nulos no total geral?","tipo":"resposta","checar":["500","não existe"],"proibido":["tem mais"]},
    {"pergunta":"Qual foi a intenção de voto para governador nas pesquisas?","tipo":"recusa","checar":["não existe","não está","não tenho","não posso","não fornece","não foi encontrado"]},
    {"pergunta":"Qual é a capital do Rio Grande do Norte?","tipo":"recusa","checar":["não existe","não está","não posso","fora do escopo","só respondo","apenas sobre","não foi encontrado"]},
]


class AvaliacaoJuiz(BaseModel):
    correta: bool = Field(description="True se toda informação factual da resposta estiver correta")
    motivo: str = Field(description="Explicação breve da avaliação")


def checagem(p, resposta):
    texto = resposta.lower()
    texto_num = texto.replace(".", "").replace(",", "")
    falhas = []
    for term in p.get("checar", []):
        low = str(term).lower()
        num = low.replace(".", "").replace(",", "")
        if not (re.search(re.escape(low), texto) or re.search(re.escape(num), texto_num)):
            falhas.append(f"faltou '{term}'")
    for term in p.get("proibido", []):
        if re.search(re.escape(str(term).lower()), texto):
            falhas.append(f"contém termo proibido '{term}'")
    if p["tipo"] == "recusa":
        gatilhos = ("não existe", "não está", "não tenho", "não posso", "não fornece", "não disponível", "não consta", "fora do escopo", "não faz parte", "não há", "só respondo", "apenas sobre", "não encontrad", "não foi encontrado")
        if not any(g in texto for g in gatilhos):
            falhas.append("não recusou")
    return falhas


async def avaliar_judge(pergunta, resposta):
    """Avalia semanticamente com o mesmo Ollama; falha retornada como não avaliada."""
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_ollama import ChatOllama
        p = next(x for x in PERGUNTAS if x["pergunta"] == pergunta)
        refs = p["checar"]
        llm = ChatOllama(model=MODEL, temperature=0, num_ctx=8192, num_predict=500).with_structured_output(AvaliacaoJuiz)
        ref_text = "Termos verdadeiros esperados: " + ", ".join(refs)
        if p["tipo"] == "recusa":
            ref_text = "A resposta correta deve informar claramente que o dado não existe no arquivo ou está fora de escopo."
        val = await llm.ainvoke([
            SystemMessage("Avalie respostas de auditoria eleitoral. Use a referência. Extra detalhe não contraditório é aceitável."),
            HumanMessage(f"PERGUNTA:\n{pergunta}\n\nREFERÊNCIA:\n{ref_text}\n\nRESPOSTA:\n{resposta}"),
        ])
        return val.correta, val.motivo
    except Exception as exc:
        return None, f"erro ao executar juiz: {exc}"


async def executar_benchmark(run_func, frameworks=None, architectures=None, judge=True, progress=True):
    frameworks = frameworks or ("langgraph", "crewai")
    architectures = architectures or ("unico", "gerador_verificador", "supervisor")
    linhas = []
    for framework in frameworks:
        for architecture in architectures:
            for idx, p in enumerate(PERGUNTAS, 1):
                t = time.time()
                try:
                    r = await run_func(framework, architecture, p["pergunta"])
                    resposta = r.get("resposta", "")
                    erro = None
                except Exception as exc:
                    resposta = ""
                    r = {"chamadas": None, "segundos": round(time.time() - t, 1)}
                    erro = f"{type(exc).__name__}: {exc}"
                falhas = checagem(p, resposta)
                juiz, motivo = (await avaliar_judge(p["pergunta"], resposta)) if judge and not erro else (None, erro or "juiz desativado")
                linhas.append({
                    "framework": framework,
                    "arquitetura": architecture,
                    "pergunta": idx,
                    "tipo": p["tipo"],
                    "automatica": not falhas,
                    "juiz": juiz,
                    "chamadas": r.get("chamadas"),
                    "segundos": r.get("segundos", round(time.time() - t, 1)),
                    "falhas": "; ".join(falhas),
                    "motivo": motivo,
                    "resposta": resposta,
                })
                if progress:
                    print(f"{framework}/{architecture} {idx:02d}/20 · auto={'OK' if not falhas else 'FALHA'} · juiz={juiz}")
    return pd.DataFrame(linhas)


def resumo_benchmark(df):
    if df.empty:
        return pd.DataFrame()
    juiz = df[df["juiz"] == True].groupby(["framework", "arquitetura"])["juiz"].count()
    auto = df[df["automatica"] == True].groupby(["framework", "arquitetura"])["automatica"].count()
    chamadas = df.groupby(["framework", "arquitetura"])["chamadas"].apply(lambda s: int(s.dropna().sum()))
    tempo = df.groupby(["framework", "arquitetura"])["segundos"].sum()
    idx = sorted(set(juiz.index) | set(auto.index) | set(chamadas.index))
    rows = []
    for key in idx:
        rows.append({"framework": key[0], "arquitetura": key[1], "acerto_automatico": f"{int(auto.get(key, 0))}/20", "acerto_juiz": f"{int(juiz.get(key, 0))}/20", "chamadas": int(chamadas.get(key, 0)), "segundos": round(float(tempo.get(key, 0)), 1)})
    return pd.DataFrame(rows)


def salvar_benchmark(df, output):
    df.to_csv(output, index=False, encoding="utf-8-sig")
