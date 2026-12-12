"""Executa as arquiteturas em LangGraph ou CrewAI a partir da linha de comando."""

import argparse
import asyncio
import sys
import time
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama

from .arq_a_gerador_verificador import agente_simples, gerador_verificador
from .arq_b_supervisor import supervisor_especialistas
from .config import DATA_PATH, MAX_STEPS, MODEL, SERVER_LIBS, SERVER_PY
from .utils import rodar as rodar_langgraph


def langgraph_config():
    servidor = {
        "eleicao": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [SERVER_PY],
            "env": {
                "PYTHONPATH": SERVER_LIBS,
                "BU_DATA_PATH": str(DATA_PATH),
                "FASTMCP_LOG_LEVEL": "ERROR",
                "FASTMCP_SHOW_SERVER_BANNER": "false",
            },
        }
    }
    return servidor


async def run_langgraph(architecture, pergunta, verbose=True):
    tools = await MultiServerMCPClient(langgraph_config()).get_tools()
    llm = ChatOllama(model=MODEL, temperature=0, num_ctx=8192, num_predict=900)

    if architecture == "unico":
        app = agente_simples(tools, llm)
    elif architecture == "gerador_verificador":
        app = gerador_verificador(tools, llm)
    elif architecture == "supervisor":
        app = supervisor_especialistas(tools, llm, max_passos=MAX_STEPS)
    else:
        raise ValueError("Arquitetura LangGraph inválida")

    return await rodar_langgraph(app, pergunta, ver=verbose)


async def run_crewai(architecture, pergunta):
    from .crewai_agents import (
        crew_agente_unico,
        crew_gerador_verificador,
        crew_supervisor,
    )

    factories = {
        "unico": crew_agente_unico,
        "gerador_verificador": crew_gerador_verificador,
        "supervisor": crew_supervisor,
    }
    if architecture not in factories:
        raise ValueError("Arquitetura CrewAI inválida")

    started = time.time()
    crew = factories[architecture](pergunta)
    output = await asyncio.to_thread(crew.kickoff)
    return {
        "resposta": getattr(output, "raw", str(output)),
        "chamadas": None,
        "segundos": round(time.time() - started, 1),
        "framework": "CrewAI",
    }


async def run(framework, architecture, pergunta):
    if framework == "langgraph":
        result = await run_langgraph(architecture, pergunta)
        result["framework"] = "LangGraph"
        return result
    if framework == "crewai":
        return await run_crewai(architecture, pergunta)
    raise ValueError("Framework deve ser langgraph ou crewai")


def main():
    parser = argparse.ArgumentParser(description="Executa os agentes eleitorais.")
    parser.add_argument("--framework", choices=("langgraph", "crewai", "todos"), default="langgraph")
    parser.add_argument("--architecture", choices=("unico", "gerador_verificador", "supervisor", "todos"), default="unico")
    parser.add_argument("--pergunta")
    parser.add_argument("--benchmark", action="store_true", help="Executa as 20 perguntas nos frameworks e arquiteturas selecionados")
    parser.add_argument("--output", default="resultados-benchmark.csv", help="CSV gerado pelo benchmark")
    parser.add_argument("--sem-juiz", action="store_true", help="Desativa o juiz semântico adicional")
    args = parser.parse_args()

    if args.benchmark:
        from .benchmark import executar_benchmark, resumo_benchmark, salvar_benchmark
        frameworks = ("langgraph", "crewai") if args.framework == "todos" else (args.framework,)
        architectures = ("unico", "gerador_verificador", "supervisor") if args.architecture == "todos" else (args.architecture,)

        async def executar():
            return await executar_benchmark(run, frameworks, architectures, judge=not args.sem_juiz)

        df = asyncio.run(executar())
        salvar_benchmark(df, args.output)
        print("\n=== Tabela comparativa ===")
        print(resumo_benchmark(df).to_string(index=False))
        print(f"\nDetalhes: {args.output}")
        return

    if not args.pergunta:
        parser.error("--pergunta é obrigatório fora do modo --benchmark")

    framework = args.framework if args.framework != "todos" else "langgraph"
    architecture = args.architecture if args.architecture != "todos" else "unico"
    result = asyncio.run(run(framework, architecture, args.pergunta))
    print(f"\nFramework: {result['framework']}")
    print(f"Resposta:\n{result['resposta']}")
    if result.get("chamadas") is not None:
        print(f"Chamadas: {result['chamadas']}")
    print(f"Tempo: {result['segundos']} s")


if __name__ == "__main__":
    main()
