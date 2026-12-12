"""Implementação das arquiteturas com CrewAI."""

import json

from .config import MODEL, OLLAMA_URL
from . import tools as election_tools


def _json(value):
    return json.dumps(value, ensure_ascii=False)


def crewai_available():
    try:
        import crewai  # noqa: F401
        return True
    except ImportError:
        return False


def build_crewai_tools():
    """Cria ferramentas CrewAI que delegam às funções pandas do projeto."""
    from crewai.tools import tool

    @tool("search_secoes")
    def search_secoes(tipo_voto: str | None = None, zona: int | None = None,
                      cargo: str | None = None, min_votos: int | None = None,
                      top_n: int = 5) -> str:
        """Busca seções por tipo de voto, zona, cargo e mínimo de votos."""
        return _json(election_tools.search_secoes(tipo_voto, zona, cargo, min_votos, top_n))

    @tool("secao_details")
    def secao_details(zona: int, secao: int) -> str:
        """Obtém todos os dados de uma seção específica."""
        return _json(election_tools.secao_details(zona, secao))

    @tool("compare_secoes")
    def compare_secoes(zona_a: int, secao_a: int, zona_b: int,
                       secao_b: int, tipo_voto: str | None = None) -> str:
        """Compara duas seções eleitorais."""
        return _json(election_tools.compare_secoes(zona_a, secao_a, zona_b, secao_b, tipo_voto))

    @tool("total_por_tipo")
    def total_por_tipo(tipo_voto: str | None = None, cargo: str | None = None) -> str:
        """Calcula o total de votos por tipo e cargo."""
        return _json(election_tools.total_por_tipo(tipo_voto, cargo))

    @tool("total_sem_biometria")
    def total_sem_biometria(zona: int | None = None, municipio: str | None = None) -> str:
        """Calcula eleitores sem biometria válida, com filtros opcionais."""
        return _json(election_tools.total_sem_biometria(zona, municipio))

    return {
        "search_secoes": search_secoes,
        "secao_details": secao_details,
        "compare_secoes": compare_secoes,
        "total_por_tipo": total_por_tipo,
        "total_sem_biometria": total_sem_biometria,
    }


def build_crewai_llm():
    from crewai import LLM
    return LLM(
        model=f"ollama_chat/{MODEL}",
        base_url=OLLAMA_URL,
        temperature=0,
        context_window_size=8192,
        max_tokens=900,
    )


def crew_agente_unico(pergunta: str):
    from crewai import Agent, Task, Crew

    llm = build_crewai_llm()
    tools = list(build_crewai_tools().values())
    agent = Agent(
        role="Assistente de auditoria eleitoral RN",
        goal="Responder perguntas sobre BUWeb usando exclusivamente os dados oficiais",
        backstory="Você usa ferramentas estruturadas e nunca inventa números, zonas ou seções.",
        tools=tools,
        llm=llm,
        max_iter=6,
    )
    task = Task(
        description=pergunta,
        expected_output="Resposta factual em português, citando zona e seção quando aplicável.",
        agent=agent,
    )
    return Crew(agents=[agent], tasks=[task], verbose=False, tracing=False, share_crew=False)


def crew_gerador_verificador(pergunta: str):
    from crewai import Agent, Task, Crew

    llm = build_crewai_llm()
    tools = build_crewai_tools()
    gerador = Agent(
        role="Gerador eleitoral",
        goal="Responder corretamente usando as ferramentas de dados",
        backstory="Especialista em consultas BUWeb; nunca inventa dados.",
        tools=list(tools.values()),
        llm=llm,
        max_iter=6,
    )
    verificador = Agent(
        role="Verificador factual",
        goal="Conferir zona, seção e números da resposta",
        backstory="Só aprova afirmações sustentadas pelos resultados das ferramentas.",
        tools=[tools["secao_details"], tools["compare_secoes"], tools["total_por_tipo"]],
        llm=llm,
        max_iter=6,
    )
    responder = Task(
        description=pergunta,
        expected_output="Resposta inicial factual em português.",
        agent=gerador,
    )
    revisar = Task(
        description=(
            f"Revisar a resposta para: {pergunta}. Confira os fatos com as ferramentas. "
            "Corrija inconsistências e devolva somente a resposta final verificada."
        ),
        expected_output="Resposta final verificada em português.",
        agent=verificador,
        context=[responder],
    )
    return Crew(agents=[gerador, verificador], tasks=[responder, revisar], verbose=False, tracing=False, share_crew=False)


def crew_supervisor(pergunta: str):
    from crewai import Agent, Task, Crew, Process

    llm = build_crewai_llm()
    tools = build_crewai_tools()
    buscador = Agent(
        role="buscador",
        goal="Encontrar rankings, seções e totais no BU",
        backstory="Especialista em busca e agregação eleitoral.",
        tools=[tools["search_secoes"], tools["secao_details"], tools["total_por_tipo"]],
        llm=llm,
        max_iter=6,
    )
    comparador = Agent(
        role="comparador",
        goal="Comparar seções e conferir números exatos",
        backstory="Especialista em comparação direta de seções.",
        tools=[tools["compare_secoes"], tools["secao_details"]],
        llm=llm,
        max_iter=6,
    )
    supervisor = Agent(
        role="supervisor",
        goal="Delegar a tarefa ao especialista correto e entregar uma resposta factual",
        backstory="Coordena buscador e comparador. Nunca inventa dados.",
        llm=llm,
        allow_delegation=True,
        max_iter=8,
    )
    task = Task(
        description=pergunta,
        expected_output="Resposta final em português baseada exclusivamente nos relatórios dos especialistas.",
    )
    return Crew(
        agents=[buscador, comparador],
        tasks=[task],
        process=Process.hierarchical,
        manager_agent=supervisor,
        verbose=False,
        tracing=False,
        share_crew=False,
    )