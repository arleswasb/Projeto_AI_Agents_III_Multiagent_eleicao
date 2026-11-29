# Guia Técnico do Projeto BUWeb e Execução do Experimento

> **Resumo rápido:** **não**, o projeto **não** depende mais apenas do notebook (nem do Google Colab). Toda a implementação está modularizada em `src/eleicao_ma/` e pode ser executada integralmente via **linha de comando (CLI)**, **pytest** e **scripts Python** em máquina local — mantendo o notebook como opção interativa complementar.

---

## 1. Visão Geral do Projeto

O projeto **BUWeb** realiza auditoria automatizada de **Boletins de Urna (BUWeb)** oficiais do Tribunal Superior Eleitoral (TSE), referentes ao 2º turno das eleições do Rio Grande do Norte (`data/bweb_2t_RN_261020260742.csv`, com 63.676 registros e 8.115 seções eleitorais).

O objetivo experimental é comparar, sob o mesmo modelo local (`qwen3:8b` no Ollama) e o mesmo servidor de ferramentas MCP, **6 sistemas** compostos por **3 arquiteturas × 2 frameworks**:

| Arquitetura | LangGraph | CrewAI |
|---|---|---|
| **Agente Único** *(linha de base)* | `langgraph_unico` | `crewai_unico` |
| **Gerador + Verificador** *(validação factual)* | `langgraph_gerador_verificador` | `crewai_gerador_verificador` |
| **Supervisor + Especialistas** *(divisão de tarefas)* | `langgraph_supervisor` | `crewai_supervisor` |

A avaliação mede taxa de acerto (Juiz LLM + verificação manual), trajetória de ferramentas, latência (média, mediana e P95), tokens (entrada, saída e total), chamadas ao modelo e às ferramentas e uso de CPU, RAM e GPU — respondendo se o uso de mais de um agente se justifica para o problema.

---

## 2. Arquitetura do Sistema

```mermaid
flowchart TB
    subgraph Dados["1. Camada de Dados"]
        CSV["data/bweb_2t_RN_261020260742.csv\n(63.676 linhas · 8.115 seções)"]
        PERG["data/perguntas.json\n(20 perguntas · 6 categorias)"]
    end

    subgraph MCP["2. Servidor MCP Isolado (FastMCP 4.x · stdio)"]
        SRV["src/eleicao_ma/mcp_server.py\n6 tools · 1 resource · 1 prompt"]
        TOOLS["src/eleicao_ma/tools.py + data.py\nConsultas pandas e validação de erros"]
        CSV --> TOOLS --> SRV
    end

    subgraph Sistemas["3. Os 6 Sistemas (Interface comum answer(question))"]
        SYS["src/eleicao_ma/systems.py"]
        LG["LangGraph\n• arq_a_gerador_verificador.py\n• arq_b_supervisor.py"]
        CR["CrewAI\n• crew_arqs.py"]
        OLLAMA["Ollama local\nqwen3:8b (Q4_K_M)"]
        SYS --> LG & CR
        LG <-->|MultiServerMCPClient| SRV
        CR <-->|MCPServerAdapter| SRV
        LG & CR <--> OLLAMA
    end

    subgraph Aval["4. Avaliação, Juiz e Análise"]
        EVAL["src/eleicao_ma/evaluate.py\nCLI + métricas + checkpoints + Kappa"]
        JUDGE["src/eleicao_ma/judge.py\nJuiz Groq (MCP somente leitura)"]
        GRAF["scripts/gerar_graficos.py\n4 gráficos em docs/images/"]
        PERG --> EVAL
        EVAL --> SYS
        EVAL --> JUDGE
        JUDGE <-->|ClientSession stdio| SRV
        EVAL --> RES["results/\n• resultados_execucoes.csv\n• verificacao_manual.csv\n• ambiente.json"]
        RES --> GRAF
    end
```

---

## 3. Como Cada Módulo Funciona

### 3.1. Dados e Configuração
- **`src/eleicao_ma/config.py`**: centraliza caminhos (`DATA_PATH`, `SERVER_PY`, `SERVER_LIBS`), modelo local (`BU_MODEL=qwen3:8b`), URL do Ollama (`OLLAMA_URL=http://localhost:11434`), carrega automaticamente `BUWeb/.env` via `python-dotenv` e monta a configuração `stdio` do servidor MCP (`get_servidor_config()`).
- **`src/eleicao_ma/data.py`**: carrega o CSV oficial do TSE (com fallback de encoding `utf-8-sig`/`latin1`/`cp1252`), normaliza colunas numéricas (`ZONA_N`, `SECAO_N`, `QT_VOTOS_N`, `AGREGADA`) e fornece validadores de entrada (`_parse_int`, `_clean_opt`).
- **`data/perguntas.json`**: 20 perguntas estruturadas (`Q01`–`Q20`) cobrindo todas as categorias exigidas:
  - `item_especifico` (4): Q01–Q04
  - `busca_filtro` (4): Q05–Q08
  - `comparacao` (3): Q09, Q11, Q12
  - `calculo` (4): Q13–Q16
  - `capciosa` (2): Q10 (inversão de critério *MENOS* votos), Q18 (uma seção válida e outra inexistente)
  - `fora_escopo` (3): Q17 (seção 999 inexistente + atributo "cor"), Q19 (pesquisa eleitoral), Q20 (capital do RN)

### 3.2. Servidor MCP Unificado (`mcp_server.py` + `tools.py`)
O servidor roda em um subprocesso separado via `stdio` (JSON-RPC) usando dependências isoladas em `servidor_libs/` (`fastmcp==4.1.4`, que usa `mcp 2.x`), evitando conflito com o cliente LangGraph/CrewAI no `.venv` (que usa `mcp 1.x`).

Expõe em **modo somente leitura**:
- **6 ferramentas (tools):**
  1. `search_secoes(tipo_voto, zona, cargo, min_votos, top_n)` — busca, agrupa e ordena seções por votos.
  2. `secao_details(zona, secao)` — detalha município, aptos, comparecimento, abstenções, biometria e votos por cargo/tipo.
  3. `compare_secoes(zona_a, secao_a, zona_b, secao_b, tipo_voto)` — compara duas seções lado a lado e aponta vencedores.
  4. `soma_secoes(zona_a, secao_a, zona_b, secao_b, tipo_voto)` — soma os votos de duas seções.
  5. `total_por_tipo(tipo_voto, cargo)` — totaliza votos nominais, brancos ou nulos no arquivo.
  6. `total_sem_biometria(zona, municipio)` — totaliza eleitores sem biometria válida com deduplicação por seção.
- **1 recurso (resource):** `eleicao-RN://schema` — retorna todas as colunas do BU.
- **1 prompt:** `recomendar_analise(cargo, tipo_voto, top_n)` — gera instrução estruturada de análise de ranking.
- **Recuperação de erros:** entradas inválidas (ex.: `tipo_voto='invalido'`, `cargo='Senador'`, `top_n=0`, `zona='abc'`, seção inexistente) nunca derrubam o servidor; retornam `{"error": "<mensagem clara e acionável>"}` para que o agente corrija a chamada no loop.

### 3.3. Os 6 Sistemas e a Interface Comum (`systems.py`)
Todos os 6 sistemas são encapsulados pela classe `SistemaAgente`, expondo a mesma assinatura assíncrona:

```python
resultado = await sistema.answer(question)
```

Cada chamada devolve exatamente o mesmo dicionário padronizado (`RESULT_KEYS`):
`sistema`, `framework`, `arquitetura`, `resposta`, `ferramentas_chamadas`, `chamadas_modelo`, `chamadas_ferramentas`, `latencia_s`, `tokens_entrada`, `tokens_saida`, `tokens_total`, `cpu_percent_max`, `ram_mb_max` e `gpu_mem_mb_max`.

- **LangGraph (`arq_a_gerador_verificador.py` e `arq_b_supervisor.py`):**
  - *Agente Único (`agente_simples`)*: grafo ReAct `START → modelo ⇄ ferramentas → END`.
  - *Gerador + Verificador (`gerador_verificador`)*: após o gerador responder, um nó verificador faz checagem proativa (seções citadas via `secao_details`, operação pedida, contabilizando as chamadas extras) + revisão estruturada com `ChatOllama(reasoning=True)` contra o histórico de ferramentas; devolve ao gerador até `max_revisoes=2` quando há contradição com evidência.
  - *Supervisor + Especialistas (`supervisor_especialistas`)*: nó `supervisor` com saída estruturada (`Rota`) delega para `buscador` (`search_secoes`, `total_por_tipo`, `total_sem_biometria`) ou `comparador` (`secao_details`, `compare_secoes`, `soma_secoes`) até `max_passos=4`, e finaliza no nó `redator`.
- **CrewAI (`crew_arqs.py`):**
  - Reproduz as 3 arquiteturas (`crew_unico`, `crew_gerador_verificador`, `crew_supervisor` com `Process.hierarchical`) conectadas ao mesmo `mcp_server.py` via `MCPServerAdapter`.
  - Coleta eventos de chamadas/ferramentas pelo `crewai_event_bus`, calcula tokens por delta exato por instância única de `LLM` (`_snapshot_llms_tokens` / `_delta_llms_tokens`) e desativa telemetria/prompt interativo de tracing (`CREWAI_TRACING_ENABLED=false`).

### 3.4. Juiz LLM, Métricas e Pipeline de Avaliação (`judge.py`, `evaluate.py`, `utils.py`)
- **Juiz (`MCPJudge`):** usa API compatível com OpenAI (padrão **Groq** com `openai/gpt-oss-120b`, configurável via `--judge-model` ou `JUDGE_PROVIDER=huggingface`), conectado em modo somente leitura ao `mcp_server.py`. Por padrão não recebe o gabarito `esperado`, sendo obrigado a consultar o MCP de forma independente e registrar `veredito_juiz`, `justificativa_juiz` e `consultas_juiz_mcp`.
- **Trajetória (`avaliar_trajetoria`):** verifica automaticamente se a `ferramenta_esperada` foi chamada (ou se houve recusa válida sem violar termos proibidos em perguntas `fora_escopo`).
- **Monitoramento de hardware (`ResourceMonitor` em `utils.py`):** thread em segundo plano amostrada a cada 100 ms coletando pico de CPU (%), RAM total do processo cliente + filhos MCP + processos `ollama` (MB) e VRAM da GPU via `nvidia-smi` (MB).
- **Checkpoints e retomada (`--resume`):** `evaluate.py` salva `results/resultados_execucoes.csv` e `results/verificacao_manual.csv` a cada pergunta concluída; se ocorrer limite de cota ou interrupção, basta rodar novamente com `--resume`.
- **Concordância (`calcular_concordancia_juiz`):** compara `veredito_juiz` com `veredito_manual`, reportando concordâncias, falsos positivos, falsos negativos, taxa de concordância e **Kappa de Cohen**.

---

## 4. Como Executar o Experimento Localmente (Passo a Passo)

### Pré-requisitos
- Linux, macOS ou Windows com **Python 3.10+** (validado em Python 3.12.3).
- **Ollama** instalado e em execução (recomendado GPU NVIDIA com ≥ 8 GB VRAM; funciona também em CPU, porém mais lento).
- Chave de API do **Groq** (`GROQ_API_KEY`) para o Juiz LLM.

### Passo 1 — Clonar e criar os ambientes Python

```bash
git clone https://github.com/DPDck972/BUWeb.git
cd BUWeb

# Ambiente virtual do cliente (LangGraph, CrewAI, Juiz, gráficos e testes)
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirement.txt

# Dependências isoladas do servidor FastMCP (NÃO instalar no .venv)
python -m pip install --target servidor_libs -r requirements-servidor.txt
```

### Passo 2 — Iniciar o Ollama e baixar o modelo local

Em um terminal separado (ou em segundo plano):

```bash
ollama serve
```

Baixe o modelo usado no experimento:

```bash
ollama pull qwen3:8b
```

### Passo 3 — Configurar a chave do Juiz (`GROQ_API_KEY`)

Crie o arquivo `BUWeb/.env` (já ignorado pelo `.gitignore`):

```bash
echo "GROQ_API_KEY=sua-chave-groq-aqui" > .env
```

*(Alternativamente, exporte diretamente no shell: `export GROQ_API_KEY="sua-chave-groq-aqui"`.)*

### Passo 4 — Validar o servidor MCP sem LLM e rodar a suíte de testes

```bash
.venv/bin/pytest -v
```

Isso executa os **30 testes automatizados**, incluindo a validação real do servidor `mcp_server.py` via `stdio` sem LLM (`tests/test_mcp_server.py`), contrato `answer(question)`, métricas de tokens/chamadas, trajetória e concordância. A evidência registrada está em `docs/validacao_mcp.md`.

### Passo 5 — Executar o benchmark completo via CLI (sem notebook)

Para rodar todos os **6 sistemas × 20 perguntas (120 execuções)**:

```bash
PYTHONPATH=src .venv/bin/python -m eleicao_ma.evaluate \
  --output-dir results \
  --delay-judge 2.0
```

#### Opções úteis da CLI

| Flag | O que faz | Exemplo |
|---|---|---|
| `--sistemas ...` | Executa apenas um subconjunto dos 6 sistemas | `--sistemas langgraph_unico crewai_unico` |
| `--resume` | Retoma de `results/resultados_execucoes.csv`, pulando execuções já salvas | `--resume` |
| `--judge-model` | Define o modelo do juiz (útil em fallback de cota TPD no Groq) | `--judge-model openai/gpt-oss-20b` |
| `--judge-provider` | Troca entre `groq` (padrão) e `huggingface` | `--judge-provider groq` |
| `--delay-judge` | Pausa em segundos entre chamadas ao juiz (evita HTTP 429) | `--delay-judge 2.5` |
| `--model` | Troca o modelo local no Ollama | `--model qwen3:8b` |
| `--output-dir` | Diretório de saída dos CSVs e `ambiente.json` | `--output-dir results` |

**Saídas geradas em `results/`:**
- `results/ambiente.json` — hardware (CPU, RAM, GPU), modelo local, quantização, juiz e versões das bibliotecas;
- `results/resultados_execucoes.csv` — 1 linha por execução com todas as 21 colunas de métricas;
- `results/verificacao_manual.csv` — tabela pronta para auditoria humana dos vereditos.

### Passo 6 — Gerar os gráficos comparativos

```bash
PYTHONPATH=src .venv/bin/python scripts/gerar_graficos.py
```

Gera 4 gráficos em `docs/images/` (e cópias em `results/`):
- `acerto_vs_custo.png` — Fronteira Acerto vs. Custo (chamadas ao modelo e tokens, tamanho = tempo total);
- `acerto_e_trajetoria.png` — Taxa de acerto (Juiz LLM e Verificação Manual) vs. Taxa de trajetória;
- `latencia_metricas.png` — Latência por pergunta: média, mediana e P95;
- `matriz_erros_perguntas.png` — Mapa de calor 20 perguntas × 6 sistemas.

### Passo 7 — Preencher a verificação manual e calcular a concordância

1. Abra `results/verificacao_manual.csv` e preencha a coluna `veredito_manual` com `True` ou `False` (aceita também `sim`/`nao`, `1`/`0`).
2. Calcule a concordância e o Kappa de Cohen diretamente via terminal:

```bash
PYTHONPATH=src .venv/bin/python -c '
import json, pandas as pd
from eleicao_ma.evaluate import calcular_concordancia_juiz

df = pd.read_csv("results/verificacao_manual.csv", keep_default_na=False)
print(json.dumps(calcular_concordancia_juiz(df), indent=2, ensure_ascii=False))
'
```

3. Reexecute `scripts/gerar_graficos.py` para atualizar automaticamente a barra de **Verificação Manual** em `acerto_e_trajetoria.png`.

---

## 5. Alternativa: Execução via Notebook (Jupyter / VS Code / Colab)

O notebook [`notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb`](../notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb) continua funcional e chama exatamente os mesmos módulos de `src/eleicao_ma/`:

- **Localmente:** abra o notebook no VS Code ou Jupyter Lab selecionando o kernel `.venv`, com o `ollama serve` ativo e `.env` configurado, e rode as células em ordem.
- **Google Colab:** use o botão *Open in Colab* no `README.md`, cadastre `GROQ_API_KEY` nos Secrets do Colab e execute a partir da Célula 7 (ela clona o repositório, instala `.venv`/`servidor_libs`, sobe o Ollama e baixa `qwen3:8b`).

---

## 6. Solução Rápida de Problemas (Troubleshooting)

- **Erro 429 `tokens per day (TPD)` no Groq:** o plano gratuito do Groq limita `openai/gpt-oss-120b` a 200.000 tokens/dia (~60 execuções completas com chamadas MCP). Como o pipeline salva checkpoint a cada pergunta, basta retomar com `--resume --judge-model openai/gpt-oss-20b` (ou `qwen/qwen3.8-27b`, ou trocar a chave no `.env`).
- **Erro de importação no servidor MCP (`fastmcp`):** nunca instale `fastmcp` no `.venv`; use sempre `pip install --target servidor_libs -r requirements-servidor.txt`.
- **CrewAI pedindo `Share this execution trace? (20s timeout)`:** já é suprimido automaticamente por `crew_arqs.py` e `evaluate.py` via `CREWAI_TRACING_ENABLED=false`; caso importe `crewai` em script próprio, defina essa variável antes do import.
- **Ollama não encontrado no `PATH`:** garanta que `~/.local/bin` (ou o diretório onde o binário `ollama` foi instalado) esteja no `PATH` e que `ollama serve` esteja respondendo em `http://127.0.0.1:11434/api/version`.
