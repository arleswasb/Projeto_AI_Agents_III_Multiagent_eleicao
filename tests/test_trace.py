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
