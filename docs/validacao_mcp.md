# Evidência de Validação do Servidor MCP (sem LLM)

Validação executada localmente em **29/11/2026** sobre o servidor FastMCP
[`src/eleicao_ma/mcp_server.py`](../src/eleicao_ma/mcp_server.py) via protocolo
MCP `stdio` (sem Ollama / sem LLM), utilizando o CSV oficial
[`data/bweb_2t_RN_261020260742.csv`](../data/bweb_2t_RN_261020260742.csv).

## 1. Descoberta de capacidades (MCP `stdio`)

- **Ferramentas (6 ≥ 4 exigidas):**
  - `total_por_tipo` (cálculo/agregação)
  - `total_sem_biometria` (cálculo/agregação deduplicada por seção)
  - `secao_details` (consulta a item específico)
  - `compare_secoes` (comparação e cálculo de vencedores)
  - `search_secoes` (busca com filtros e ordenação Top-N)
  - `soma_secoes` (cálculo de soma entre seções)
- **Resource (1 ≥ 1 exigido):** `eleicao-rn://schema`
- **Prompt (1 ≥ 1 exigido):** `recomendar_analise`

## 2. Chamadas diretas via `ClientSession` (casos válidos e recuperação de erros)

```text
TOOLS: ['total_por_tipo', 'total_sem_biometria', 'secao_details', 'compare_secoes', 'search_secoes', 'soma_secoes']
RESOURCES: ['eleicao-rn://schema']
PROMPTS: ['recomendar_analise']

CALL secao_details({'zona': 3, 'secao': 505}) -> isError=False
{"zona":3,"secao":505,"municipio":"NATAL","aptos":460,"comparecimento":432,"abstencoes":28,"sem_biometria":39,...}

CALL compare_secoes({'zona_a': 3, 'secao_a': 505, 'zona_b': 3, 'secao_b': 504, 'tipo_voto': 'Nulo'}) -> isError=False
{"resposta":"3/504 tem mais votos: 17 vs 14",...}

CALL soma_secoes({'zona_a': 3, 'secao_a': 505, 'zona_b': 3, 'secao_b': 504, 'tipo_voto': 'Nulo'}) -> isError=False
{"total":31,"detalhe":[{"chave":"3/505","votos":14},{"chave":"3/504","votos":17}],"tipo_voto":"Nulo","resposta":"Total: 31 (14 + 17)"}

CALL total_por_tipo({'tipo_voto': 'Branco'}) -> isError=False
{"total_votos":55812,"tipo_voto":"Branco","cargo":null,"linhas":15038}

CALL total_sem_biometria({}) -> isError=False
{"total_sem_biometria":180838,"total_aptos":2659148,"percentual":6.8,"secoes":8115,"filtros":{"zona":null,"municipio":null}}

CALL search_secoes({'tipo_voto': 'Nulo', 'cargo': 'Presidente', 'top_n': 2}) -> isError=False
{"total_found":8083,"resumo":"8083 seções atendem ao filtro. Abaixo, as 2 com mais votos.",...}

CALL total_por_tipo (erro)({'tipo_voto': 'Invalido'}) -> isError=False
{"error":"tipo_voto 'Invalido' inválido. Use 'Nulo', 'Branco' ou 'Nominal'."}

CALL secao_details (inexistente)({'zona': 3, 'secao': 500}) -> isError=False
{"error":"seção 3/500 não encontrada"}

RESOURCE eleicao-rn://schema -> DT_GERACAO, HH_GERACAO, ANO_ELEICAO, CD_TIPO_ELEICAO, NM_TIPO_ELEICAO, ...
PROMPT recomendar_analise -> Analise as seções com mais votos Nulo para Presidente. Use a ferramenta search_secoes com cargo='Presidente', tipo_voto='Nulo' e top_n=3. ...
```

## 3. Execução da suíte automatizada (`pytest -v`)

Comando: `.venv/bin/pytest -v tests`

```text
platform linux -- Python 3.12.3, pytest-9.2.0, pluggy-1.7.0
collected 29 items

tests/test_agent_call_metrics.py::test_gerador_verificador_conta_chamadas PASSED
tests/test_agent_call_metrics.py::test_execucoes_concorrentes_mantem_contadores_separados PASSED
tests/test_agent_call_metrics.py::test_supervisor_e_redator_contam_chamadas PASSED
tests/test_arqs.py::test_tools_import PASSED
tests/test_arqs.py::test_total_por_tipo PASSED
tests/test_arqs.py::test_search_secoes PASSED
tests/test_arqs.py::test_total_sem_biometria PASSED
tests/test_arqs.py::test_tipo_invalido PASSED
tests/test_judge_and_eval.py::test_perguntas_json_schema_and_coverage PASSED
tests/test_judge_and_eval.py::test_avaliar_trajetoria_com_ferramenta_esperada PASSED
tests/test_judge_and_eval.py::test_avaliar_trajetoria_fora_de_escopo PASSED
tests/test_judge_and_eval.py::test_judge_consults_mcp_and_returns_structured_dict PASSED
tests/test_judge_and_eval.py::test_judge_retries_on_rate_limit PASSED
tests/test_judge_and_eval.py::test_judge_groq_default_and_hf_provider PASSED
tests/test_judge_and_eval.py::test_judge_recovers_from_groq_tool_use_failed PASSED
tests/test_judge_and_eval.py::test_evaluate_pipeline_generates_ambiente_and_csvs PASSED
tests/test_judge_and_eval.py::test_evaluate_does_not_leak_ground_truth_to_judge_by_default PASSED
tests/test_judge_and_eval.py::test_calcular_concordancia_juiz PASSED
tests/test_mcp_server.py::test_mcp_server_tools_valid_cases PASSED
tests/test_mcp_server.py::test_mcp_server_invalid_params_return_actionable_errors PASSED
tests/test_mcp_server.py::test_mcp_server_empty_optional_strings_treated_as_omitted PASSED
tests/test_mcp_server.py::test_mcp_server_resource_schema_and_prompt PASSED
tests/test_mcp_server.py::test_tools_direct_edge_cases PASSED
tests/test_systems_interface.py::test_config_default_model_aligned PASSED
tests/test_systems_interface.py::test_all_three_langgraph_systems_common_interface PASSED
tests/test_systems_interface.py::test_all_three_crewai_systems_common_interface PASSED
tests/test_systems_interface.py::test_resource_monitor_gpu_fallback PASSED
tests/test_systems_interface.py::test_supervisor_has_only_two_specialists PASSED
tests/test_systems_interface.py::test_gerador_verificador_propagates_base_url_and_avoids_false_positive_on_missing_section PASSED

29 passed in 6.36s
```
