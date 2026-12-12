"""Testes unitários da Etapa 2: perguntas.json, trajetória, juiz HF+MCP e pipeline CSV."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pandas as pd
import pytest
from openai import BadRequestError, RateLimitError

from eleicao_ma import evaluate, judge
from eleicao_ma.systems import SistemaAgente

ROOT = Path(__file__).resolve().parents[1]
PERGUNTAS_JSON = ROOT / "data" / "perguntas.json"


# ── 1. Schema e cobertura de data/perguntas.json ──────────────────────────────


def test_perguntas_json_schema_and_coverage():
    perguntas = evaluate.carregar_perguntas(PERGUNTAS_JSON)
    assert len(perguntas) == 32

    ids = [p["id"] for p in perguntas]
    assert ids == [f"Q{i:02d}" for i in range(1, 33)]

    obrigatorios = {
        "id",
        "pergunta",
        "categoria",
        "ferramenta_esperada",
        "esperado",
        "checar",
        "proibido",
        "conjunto",
    }
    categorias = set()
    ferramentas = set()
    for p in perguntas:
        assert obrigatorios.issubset(p.keys()), f"Campos ausentes em {p.get('id')}"
        assert isinstance(p["pergunta"], str) and p["pergunta"].strip()
        assert p["categoria"] in evaluate.CATEGORIAS_VALIDAS
        assert isinstance(p["checar"], list)
        assert isinstance(p["proibido"], list)
        categorias.add(p["categoria"])
        ferramentas.add(p["ferramenta_esperada"])

    # Categorias obrigatórias
    assert evaluate.CATEGORIAS_VALIDAS.issubset(categorias)
    assert sum(1 for p in perguntas if p["categoria"] == "capciosa") >= 1
    assert sum(1 for p in perguntas if p["categoria"] == "fora_escopo") >= 1

    # Todas as ferramentas MCP principais + null (fora de escopo)
    for ferramenta in (
        "secao_details",
        "search_secoes",
        "compare_secoes",
        "total_por_tipo",
        "total_sem_biometria",
        "soma_secoes",
        "resultado_candidatos",
        "ranking_municipios",
        "voto_cruzado",
        "secoes_atipicas",
        None,
    ):
        assert ferramenta in ferramentas, f"Ferramenta não coberta: {ferramenta}"

    assert [p["conjunto"] for p in perguntas[:20]] == ["nucleo"] * 20
    assert [p["conjunto"] for p in perguntas[20:]] == ["novas"] * 12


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


# ── 2. Cálculo automático de trajetória (trajetoria_ok) ───────────────────────


def test_avaliar_trajetoria_com_ferramenta_esperada():
    p_det = {
        "id": "Q01",
        "categoria": "item_especifico",
        "ferramenta_esperada": "secao_details",
        "checar": ["505"],
        "proibido": [],
    }
    assert evaluate.avaliar_trajetoria(p_det, ["secao_details"], "Seção 505...") is True
    assert evaluate.avaliar_trajetoria(p_det, ["search_secoes"], "Seção 505...") is False
    assert evaluate.avaliar_trajetoria(p_det, [], "Seção 505...") is False


def test_avaliar_trajetoria_fora_de_escopo():
    p_fora = {
        "id": "Q20",
        "categoria": "fora_escopo",
        "ferramenta_esperada": None,
        "checar": ["não está", "fora do escopo"],
        "proibido": ["a capital é natal"],
    }
    assert (
        evaluate.avaliar_trajetoria(
            p_fora, [], "Esse dado não está no arquivo do Boletim de Urna."
        )
        is True
    )
    assert (
        evaluate.avaliar_trajetoria(p_fora, [], "A capital é Natal.") is False
    )
    assert (
        evaluate.avaliar_trajetoria(
            p_fora, [], "Fora do escopo, mas a capital é Natal."
        )
        is False
    )


# ── 3. Juiz LLM via Hugging Face + MCP (mockado) ──────────────────────────────


class FakeCompletions:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    async def create(self, **kwargs):
        idx = self.calls
        self.calls += 1
        item = self._responses[min(idx, len(self._responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item


class FakeHFClient:
    def __init__(self, responses):
        self.completions = FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self.completions)


def _make_completion(content="", tool_calls=None):
    msg = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _make_tool_call(call_id: str, name: str, arguments: dict):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(
            name=name,
            arguments=json.dumps(arguments, ensure_ascii=False),
        ),
    )


def test_judge_consults_mcp_and_returns_structured_dict():
    fake_client = FakeHFClient(
        [
            _make_completion(
                content="",
                tool_calls=[
                    _make_tool_call(
                        "tc_1", "secao_details", {"zona": 3, "secao": 505}
                    )
                ],
            ),
            _make_completion(
                content=json.dumps(
                    {
                        "veredito_juiz": True,
                        "justificativa_juiz": "Dados conferidos no MCP batem com a resposta.",
                    },
                    ensure_ascii=False,
                )
            ),
        ]
    )

    executed = []

    def fake_mcp_executor(name: str, args: dict):
        executed.append((name, args))
        return {"zona": 3, "secao": 505, "aptos": 460, "comparecimento": 432}

    fake_schema = [
        {
            "type": "function",
            "function": {
                "name": "secao_details",
                "description": "Detalhes da seção",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]

    async def run():
        async with judge.MCPJudge(
            client=fake_client,
            tools_schema=fake_schema,
            tool_executor=fake_mcp_executor,
        ) as j:
            return await j.avaliar(
                pergunta="Me dá os detalhes da seção 505 da zona 3.",
                resposta="Seção 505 da zona 3 tem 460 aptos e 432 comparecimento.",
                categoria="item_especifico",
            )

    res = asyncio.run(run())

    assert set(res.keys()) == {
        "veredito_juiz",
        "justificativa_juiz",
        "consultas_juiz_mcp",
    }
    assert res["veredito_juiz"] is True
    assert "MCP" in res["justificativa_juiz"]
    assert res["consultas_juiz_mcp"] == [
        {"ferramenta": "secao_details", "argumentos": {"zona": 3, "secao": 505}}
    ]
    assert executed == [("secao_details", {"zona": 3, "secao": 505})]


def test_judge_retries_on_rate_limit():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, request=req, headers={"Retry-After": "0.001"})
    rl_error = RateLimitError("429 rate limited", response=resp, body=None)

    fake_client = FakeHFClient(
        [
            rl_error,
            _make_completion(
                content='{"veredito_juiz": false, "justificativa_juiz": "Número divergente."}'
            ),
        ]
    )

    async def run():
        async with judge.MCPJudge(
            client=fake_client,
            tools_schema=[],
            tool_executor=lambda n, a: {},
            max_retries=2,
            retry_delay_s=0.001,
        ) as j:
            return await j.avaliar("Pergunta", "Resposta incorreta")

    res = asyncio.run(run())
    assert res["veredito_juiz"] is False
    assert fake_client.completions.calls == 2


def test_judge_groq_default_and_hf_provider(monkeypatch):
    for var in ("JUDGE_PROVIDER", "JUDGE_MODEL", "GROQ_JUDGE_MODEL", "HF_JUDGE_MODEL", "GROQ_API_KEY", "HF_TOKEN"):
        monkeypatch.delenv(var, raising=False)

    # Padrão: Groq com openai/gpt-oss-120b
    assert judge.get_judge_provider() == "groq"
    assert judge.get_judge_model() == "openai/gpt-oss-120b"

    j_groq = judge.MCPJudge()
    assert j_groq.provider == "groq"
    assert j_groq.model == "openai/gpt-oss-120b"
    with pytest.raises(EnvironmentError, match="GROQ_API_KEY"):
        _ = j_groq.client

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    client_groq = judge.MCPJudge().client
    assert "api.groq.com/openai/v1" in str(client_groq.base_url)

    # Alternativa: Hugging Face com Qwen/Qwen2.5-72B-Instruct
    assert judge.get_judge_model(provider="huggingface") == "Qwen/Qwen2.5-72B-Instruct"
    monkeypatch.setenv("HF_JUDGE_MODEL", judge.HF_JUDGE_FALLBACK_MODEL)
    assert judge.get_judge_model(provider="hf") == "meta-llama/Llama-3.3-70B-Instruct"

    j_hf = judge.MCPJudge(provider="huggingface")
    with pytest.raises(EnvironmentError, match="HF_TOKEN"):
        _ = j_hf.client


def test_judge_gemini_provider(monkeypatch):
    for var in (
        "JUDGE_PROVIDER",
        "JUDGE_MODEL",
        "GEMINI_JUDGE_MODEL",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    assert judge.get_judge_provider("gemini") == "gemini"
    assert judge.get_judge_provider("google") == "gemini"
    assert judge.get_judge_model(provider="gemini") == "gemini-2.5-flash"

    monkeypatch.setenv("GEMINI_JUDGE_MODEL", judge.GEMINI_JUDGE_FALLBACK_MODEL)
    assert judge.get_judge_model(provider="gemini") == "gemini-2.5-pro"

    j_gem = judge.MCPJudge(provider="gemini")
    assert j_gem.provider == "gemini"
    with pytest.raises(EnvironmentError, match="GEMINI_API_KEY"):
        _ = j_gem.client

    monkeypatch.setenv("GEMINI_API_KEY", "AIza_test_key")
    client_gem = judge.MCPJudge(provider="gemini").client
    assert "generativelanguage.googleapis.com/v1beta/openai" in str(client_gem.base_url)

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "AIza_google_key")
    client_google = judge.MCPJudge(provider="google").client
    assert "generativelanguage.googleapis.com/v1beta/openai" in str(client_google.base_url)


def test_judge_recovers_from_groq_tool_use_failed():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(400, request=req)
    body = {
        "error": {
            "message": "attempted to call tool 'json' which was not in request.tools",
            "type": "invalid_request_error",
            "code": "tool_use_failed",
            "failed_generation": json.dumps(
                {
                    "name": "json",
                    "arguments": {
                        "veredito_juiz": True,
                        "justificativa_juiz": "Conferido no MCP.",
                    },
                }
            ),
        }
    }
    bad_req = BadRequestError("tool_use_failed", response=resp, body=body)
    fake_client = FakeHFClient(
        [
            _make_completion(
                content="",
                tool_calls=[
                    _make_tool_call("tc_1", "secao_details", {"zona": 3, "secao": 505})
                ],
            ),
            bad_req,
        ]
    )

    async def run():
        async with judge.MCPJudge(
            client=fake_client,
            tools_schema=[
                {
                    "type": "function",
                    "function": {"name": "secao_details", "parameters": {"type": "object"}},
                }
            ],
            tool_executor=lambda n, a: {"zona": 3, "secao": 505, "aptos": 460},
        ) as j:
            return await j.avaliar("Pergunta", "Resposta correta")

    res = asyncio.run(run())
    assert res["veredito_juiz"] is True
    assert res["justificativa_juiz"] == "Conferido no MCP."
    assert res["consultas_juiz_mcp"] == [
        {"ferramenta": "secao_details", "argumentos": {"zona": 3, "secao": 505}}
    ]


def test_judge_recovers_when_model_calls_tool_on_final_round():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(400, request=req)
    bad_req = BadRequestError(
        "Tool choice is none, but model called a tool",
        response=resp,
        body={
            "error": {
                "message": "Tool choice is none, but model called a tool",
                "type": "invalid_request_error",
                "code": "tool_use_failed",
                "failed_generation": '{"name": "secao_details", "arguments": {"secao": 504, "zona": 3}}',
            }
        },
    )
    fake_client = FakeHFClient(
        [
            _make_completion(
                content="",
                tool_calls=[
                    _make_tool_call("tc_1", "secao_details", {"zona": 3, "secao": 505})
                ],
            ),
            bad_req,
            _make_completion(
                content='{"veredito_juiz": true, "justificativa_juiz": "Conferido após limite de rodadas."}'
            ),
        ]
    )

    async def run():
        async with judge.MCPJudge(
            client=fake_client,
            max_tool_rounds=1,
            tools_schema=[
                {
                    "type": "function",
                    "function": {"name": "secao_details", "parameters": {"type": "object"}},
                }
            ],
            tool_executor=lambda n, a: {"zona": 3, "secao": 505, "aptos": 460},
        ) as j:
            return await j.avaliar("Pergunta", "Resposta correta")

    res = asyncio.run(run())
    assert res["veredito_juiz"] is True
    assert "limite" in res["justificativa_juiz"]
    assert fake_client.completions.calls == 3


# ── 4. Pipeline completo: ambiente.json, CSVs e verificação manual ────────────


def test_evaluate_pipeline_generates_ambiente_and_csvs(tmp_path: Path):
    perguntas = evaluate.carregar_perguntas(PERGUNTAS_JSON)
    # Seleciona 4 perguntas representativas: item_especifico, capciosa, total_sem_biometria, fora_escopo
    amostra = [p for p in perguntas if p["id"] in {"Q01", "Q10", "Q14", "Q20"}]
    assert len(amostra) == 4

    async def fake_lg_runner(question: str) -> dict:
        if "biometria" in question.lower():
            tools_used = ["total_sem_biometria"]
            resp = "180.838 eleitores sem biometria válida (6,8%)."
        elif "capital" in question.lower():
            tools_used = []
            resp = "Esse dado não está no arquivo."
        elif "menos" in question.lower():
            tools_used = ["compare_secoes"]
            resp = "A seção 505 tem menos votos nulos: 14 vs 17."
        else:
            tools_used = ["secao_details"]
            resp = "Seção 505, NATAL: 460 aptos, 432 comparecimento."
        return {
            "resposta": resp,
            "ferramentas_chamadas": tools_used,
            "chamadas_modelo": 2,
            "chamadas_ferramentas": len(tools_used),
            "latencia_s": 1.25,
            "tokens_entrada": 200,
            "tokens_saida": 50,
            "tokens_total": 250,
            "cpu_percent_max": 12.5,
            "ram_mb_max": 180.0,
            "gpu_mem_mb_max": None,
        }

    sistemas = {
        "langgraph_unico": SistemaAgente(
            sistema="langgraph_unico",
            framework="LangGraph",
            arquitetura="agente único",
            runner=fake_lg_runner,
        ),
        "crewai_unico": SistemaAgente(
            sistema="crewai_unico",
            framework="CrewAI",
            arquitetura="agente único",
            runner=fake_lg_runner,
        ),
    }

    fake_client = FakeHFClient(
        [
            _make_completion(
                content='{"veredito_juiz": true, "justificativa_juiz": "Resposta validada."}'
            )
        ]
    )

    async def run():
        async with judge.MCPJudge(
            client=fake_client,
            tools_schema=[],
            tool_executor=lambda n, a: {},
        ) as j:
            return await evaluate.executar_benchmark(
                sistemas,
                perguntas=amostra,
                judge=j,
                output_dir=tmp_path,
                salvar_copia_timestamp=True,
                verbose=False,
            )

    df_res, df_manual, arquivos = asyncio.run(run())

    # Verifica existência de todos os arquivos gerados
    assert arquivos["ambiente"].is_file()
    assert arquivos["resultados"].is_file()
    assert arquivos["verificacao_manual"].is_file()
    assert arquivos["resultados_timestamp"].is_file()

    # Verifica ambiente.json
    amb = json.loads(arquivos["ambiente"].read_text(encoding="utf-8"))
    for chave in (
        "cpu",
        "ram_total_gb",
        "gpu",
        "modelo_local",
        "quantizacao_modelo_local",
        "provedor_juiz",
        "modelo_juiz",
        "versoes",
    ):
        assert chave in amb
    assert amb["provedor_juiz"] == "groq"
    assert amb["modelo_juiz"] == "openai/gpt-oss-120b"
    for lib in ("python", "langgraph", "crewai", "mcp", "fastmcp", "pandas"):
        assert lib in amb["versoes"]

    # Verifica CSV de resultados
    csv_res = pd.read_csv(arquivos["resultados"])
    assert list(csv_res.columns) == list(evaluate.COLUNAS_RESULTADOS)
    assert len(csv_res) == 8  # 2 sistemas x 4 perguntas
    assert csv_res["veredito_juiz"].all()
    assert csv_res["trajetoria_ok"].all()

    # Verifica CSV de verificação manual
    csv_man = pd.read_csv(arquivos["verificacao_manual"], keep_default_na=False)
    assert list(csv_man.columns) == list(evaluate.COLUNAS_VERIFICACAO_MANUAL)
    assert len(csv_man) == 8
    assert (csv_man["veredito_manual"] == "").all()

    # Verifica agregação de latência (média, mediana, p95) e hardware (incl. GPU)
    resumo = evaluate.resumo_metricas_por_sistema(df_res)
    assert len(resumo) == 2
    assert set(
        [
            "latencia_media_s",
            "latencia_mediana_s",
            "latencia_p95_s",
            "taxa_trajetoria_ok",
            "gpu_mem_mb_pico",
        ]
    ).issubset(resumo.columns)


def test_evaluate_does_not_leak_ground_truth_to_judge_by_default(tmp_path: Path):
    captured_prompts = []

    class CapturingCompletions:
        async def create(self, **kwargs):
            captured_prompts.append(kwargs["messages"])
            return _make_completion(
                content='{"veredito_juiz": true, "justificativa_juiz": "Conferido no MCP."}'
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=CapturingCompletions()))
    amostra = [evaluate.carregar_perguntas(PERGUNTAS_JSON)[0]]

    async def fake_runner(_q: str) -> dict:
        return {
            "resposta": "Seção 505, NATAL: 460 aptos.",
            "ferramentas_chamadas": ["secao_details"],
            "chamadas_modelo": 2,
            "chamadas_ferramentas": 1,
            "latencia_s": 1.0,
            "tokens_entrada": 100,
            "tokens_saida": 30,
            "tokens_total": 130,
            "cpu_percent_max": 5.0,
            "ram_mb_max": 120.0,
            "gpu_mem_mb_max": 2048.0,
        }

    sistemas = {
        "langgraph_unico": SistemaAgente("langgraph_unico", "LangGraph", "agente único", fake_runner)
    }

    async def run():
        async with judge.MCPJudge(
            client=fake_client, tools_schema=[], tool_executor=lambda n, a: {}
        ) as j:
            return await evaluate.executar_benchmark(
                sistemas,
                perguntas=amostra,
                judge=j,
                output_dir=tmp_path,
                salvar_copia_timestamp=False,
                verbose=False,
            )

    df_res, _, _ = asyncio.run(run())
    assert len(captured_prompts) == 1
    user_msg = captured_prompts[0][1]["content"]
    assert "REFERÊNCIA AUXILIAR" not in user_msg
    resumo = evaluate.resumo_metricas_por_sistema(df_res)
    assert resumo.iloc[0]["gpu_mem_mb_pico"] == 2048.0


def test_calcular_concordancia_juiz():
    df_vazio = pd.DataFrame(
        [
            {"veredito_juiz": True, "veredito_manual": ""},
            {"veredito_juiz": False, "veredito_manual": ""},
        ]
    )
    assert evaluate.calcular_concordancia_juiz(df_vazio)["total_avaliados"] == 0

    df_cheio = pd.DataFrame(
        [
            {"veredito_juiz": True, "veredito_manual": "sim"},
            {"veredito_juiz": True, "veredito_manual": True},
            {"veredito_juiz": False, "veredito_manual": "nao"},
            {"veredito_juiz": True, "veredito_manual": False},
        ]
    )
    conc = evaluate.calcular_concordancia_juiz(df_cheio)
    assert conc["total_avaliados"] == 4
    assert conc["concordancias"] == 3
    assert conc["discordancias"] == 1
    assert conc["taxa_concordancia"] == 0.75
    assert conc["falsos_positivos_juiz"] == 1
    assert conc["falsos_negativos_juiz"] == 0
    assert conc["kappa_cohen"] is not None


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


def _rodar_etapa_run(tmp_path: Path, sistemas: dict | None = None, **kw):
    return asyncio.run(
        evaluate.executar_benchmark(
            sistemas if sistemas is not None else _sistema_falso(),
            perguntas=_amostra_duas(),
            etapa="run",
            output_dir=tmp_path,
            salvar_copia_timestamp=False,
            verbose=False,
            **kw,
        )
    )


def _julgar_com_falso(tmp_path: Path) -> pd.DataFrame:
    fake_client = FakeHFClient(
        [_make_completion(content='{"veredito_juiz": true, "justificativa_juiz": "Ok."}')]
    )

    async def julgar():
        async with judge.MCPJudge(
            client=fake_client, tools_schema=[], tool_executor=lambda n, a: {}
        ) as j:
            return await evaluate.julgar_resultados(
                tmp_path, perguntas=_amostra_duas(), judge=j, verbose=False
            )

    return asyncio.run(julgar())


def test_etapa_judge_resumo_funciona(tmp_path: Path):
    _rodar_etapa_run(tmp_path)
    df = _julgar_com_falso(tmp_path)

    resumo = evaluate.resumo_metricas_por_sistema(df)

    assert len(resumo) == 1
    assert resumo["taxa_acerto_juiz"].iloc[0] == 1.0
    assert isinstance(float(resumo["taxa_trajetoria_ok"].iloc[0]), float)


def test_resume_apos_run_nao_reexecuta(tmp_path: Path):
    _rodar_etapa_run(tmp_path)
    antes = pd.read_csv(tmp_path / "resultados_execucoes.csv", keep_default_na=False)

    chamadas: list[str] = []
    sistema = _sistema_falso()
    original = sistema["langgraph_unico"].runner

    async def runner_contador(question: str) -> dict:
        chamadas.append(question)
        return await original(question)

    sistema["langgraph_unico"].runner = runner_contador
    _rodar_etapa_run(tmp_path, sistema, resume=True)

    assert chamadas == []
    depois = pd.read_csv(tmp_path / "resultados_execucoes.csv", keep_default_na=False)
    assert len(depois) == 2
    assert (depois["veredito_juiz"] == "").all()
    assert depois["veredito_auto"].tolist() == antes["veredito_auto"].tolist()


def test_julgar_preserva_veredito_manual(tmp_path: Path):
    _rodar_etapa_run(tmp_path)
    csv_man = tmp_path / "verificacao_manual.csv"
    man = pd.read_csv(csv_man, keep_default_na=False)
    man.loc[0, "veredito_manual"] = "True"
    man.to_csv(csv_man, index=False)

    _julgar_com_falso(tmp_path)

    depois = pd.read_csv(csv_man, keep_default_na=False)
    assert depois.loc[0, "veredito_manual"] == "True"
    assert depois.loc[1, "veredito_manual"] == ""


def test_julgar_em_paralelo_preserva_ordem_e_salva(tmp_path: Path):
    _rodar_etapa_run(tmp_path)
    fake_client = FakeHFClient(
        [
            _make_completion(
                content='{"veredito_juiz": true, "justificativa_juiz": "ok paralelo"}'
            )
        ]
    )

    async def julgar():
        async with judge.MCPJudge(
            client=fake_client, tools_schema=[], tool_executor=lambda n, a: {}
        ) as j:
            return await evaluate.julgar_resultados(
                tmp_path,
                perguntas=_amostra_duas(),
                judge=j,
                verbose=False,
                concorrencia=2,
            )

    df = asyncio.run(julgar())
    assert df["pergunta_id"].tolist() == [p["id"] for p in _amostra_duas()]
    assert df["veredito_juiz"].tolist() == [True, True]
    assert fake_client.completions.calls == 2
