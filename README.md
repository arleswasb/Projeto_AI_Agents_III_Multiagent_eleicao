# Análise de Boletins de Urna (BUWeb) — agentes LangGraph e CrewAI (Eleições RN)

Projeto acadêmico de análise e auditoria de **Boletins de Urna (BUWeb)** do
Tribunal Superior Eleitoral (TSE), com dados do Rio Grande do Norte. O notebook
compara três arquiteturas de agentes:

- **Agente único**: linha de base com um modelo e acesso às ferramentas MCP;
- **Gerador + Verificador**: adiciona uma etapa de validação factual;
- **Supervisor + Especialistas**: divide o trabalho entre busca, comparação e redação.

As arquiteturas foram reproduzidas em **LangGraph** e **CrewAI** e avaliadas no
Google Colab com o modelo local `qwen3:8b`, executado pelo Ollama.

**DCA0305 · Machine Learning-Based Systems Design · UFRN**
Baseado na *Lesson 12 — AI Agents III · Multi-agent*.

---

## 🏛️ O que o projeto faz

O agente consulta o arquivo de BU para responder perguntas sobre:

- **Votos por cargo e tipo**: Governador ou Presidente; votos nominais, brancos
  ou nulos;
- **Seções eleitorais**: busca e ranking por filtros, com detalhes de zona,
  seção e município;
- **Comparação de seções**: aptos, comparecimento, abstenções e votos;
- **Eleitorado sem biometria válida**, no total, por zona ou município;
- **Verificação factual**: na arquitetura Gerador–Verificador, afirmações
  numéricas são conferidas com os resultados das ferramentas.

Os totais e comparações são calculados pelas ferramentas sobre os dados, não
estimados pelo modelo. O modelo não tem uma ferramenta de acesso à internet.

---

## 🧠 Arquiteturas avaliadas

| Arquitetura | LangGraph | CrewAI | Propósito |
|---|---|---|---|
| **Agente único** | Modelo e ferramentas MCP em um grafo ReAct | Um agente com ferramentas MCP | Linha de base de execução e redação. |
| **Gerador + Verificador** | Gerador + verificador com validação programática | Agente assistente + agente verificador | Confere fatos contra os resultados das ferramentas. |
| **Supervisor + Especialistas** | Supervisor, buscador, comparador e redator | Gerente hierárquico e agentes especialistas | Divide a tarefa em pesquisa, comparação e resposta final. |

```mermaid
flowchart LR
    U[Usuário] --> F[Framework]

    F --> A[Agente único]
    A --> T1[Ferramentas MCP]
    T1 --> A

    F --> G[Gerador]
    G --> T2[Ferramentas MCP]
    T2 --> G
    G --> V[Verificador]

    F --> S[Supervisor]
    S --> B[Especialista buscador]
    S --> C[Especialista comparador]
    B --> S
    C --> S
    S --> R[Resposta]

    V --> R
    A --> R
```

O Gerador–Verificador e o Supervisor–Especialistas adicionam etapas de controle,
mas também podem aumentar latência e chamadas ao modelo.

### Justificativa da escolha das arquiteturas

Entre os padrões multiagente estudados na Aula 12 (*roteamento*, *paralelização*,
*gerador com verificador* e *supervisor com especialistas*), foram escolhidas as duas
arquiteturas abaixo em função das características da auditoria de Boletins de Urna:

1. **Gerador + Verificador:** auditoria eleitoral exige **precisão numérica estrita**
   (qualquer troca de dígito, seção ou inversão de comparação como "mais" vs. "menos"
   invalida a resposta). Um verificador dedicado confere todas as afirmações contra os
   retornos brutos do servidor MCP e devolve evidências objetivas para correção antes
   de entregar a resposta final.
2. **Supervisor + Especialistas:** as consultas sobre BUWeb se dividem naturalmente
   entre dois perfis distintos de operação — **busca/agregação global** (`search_secoes`,
   `total_por_tipo`, `total_sem_biometria`) e **inspeção/comparação pontual de seções**
   (`secao_details`, `compare_secoes`, `soma_secoes`). Isolar um especialista por perfil
   com um supervisor orquestrador reduz o conjunto de ferramentas visível por passo e
   permite compor perguntas que combinem busca e comparação.

Os padrões de *roteamento puro* (sem composição de múltiplos passos) e *paralelização*
(mais útil para subtarefas independentes simultâneas) foram preteridos porque as
perguntas mais difíceis do domínio são sequenciais (ex.: descobrir uma seção e então
compará-la) ou exigem conferência factual posterior.

### Fluxo MCP

```text
┌──────────────────────────────┐       stdio / JSON-RPC       ┌───────────────────────┐
│ LangGraph + Ollama          │ ◄──────────────────────────► │ Servidor FastMCP      │
│ agente único /              │                               │ ferramentas eleitorais│
│ gerador + verificador       │                               └───────────┬───────────┘
└──────────────────────────────┘                                           │
                                                                           ▼
                                                              ┌────────────────────────┐
                                                              │ pandas + CSV BUWeb TSE │
                                                              └────────────────────────┘
```

O cliente LangGraph usa a versão MCP 1.x e o servidor FastMCP usa MCP 2.x.
Por isso, as dependências do servidor são instaladas separadamente em
`servidor_libs/`.

### Ferramentas disponíveis

| Ferramenta | O que consulta |
|---|---|
| `search_secoes` | Busca e ordena seções por tipo de voto, zona, cargo e mínimo de votos. |
| `secao_details` | Detalha aptos, comparecimento, abstenções, biometria e votos de uma seção. |
| `compare_secoes` | Compara duas seções, opcionalmente filtrando por tipo de voto. |
| `soma_secoes` | Soma os votos de duas seções, opcionalmente filtrando por tipo de voto. |
| `total_por_tipo` | Soma votos nominais, brancos ou nulos, com filtro opcional por cargo. |
| `total_sem_biometria` | Soma eleitores sem biometria válida, com filtro opcional por zona ou município. |

O servidor também publica o recurso `eleicao-RN://schema` com as colunas do
arquivo e o prompt `recomendar_analise`.

---

## 📁 Estrutura do projeto

```text
BUWeb/
├── data/
│   ├── bweb_2t_RN_261020260742.csv    # Dados BUWeb do TSE usados pelo projeto
│   └── perguntas.json                 # Conjunto de 20 perguntas estruturadas (categoria + ferramenta esperada)
├── notebooks/
│   └── Projeto_AI_Agents_III_Agentes_eleicao.ipynb
├── src/eleicao_ma/
│   ├── arq_a_gerador_verificador.py   # Agente único e Gerador–Verificador (LangGraph)
│   ├── arq_b_supervisor.py            # Supervisor, especialistas e redator (LangGraph)
│   ├── crew_arqs.py                   # As 3 arquiteturas equivalentes em CrewAI
│   ├── systems.py                     # Interface comum answer(question) para os 6 sistemas
│   ├── config.py                      # Modelo, caminhos e configuração do MCP
│   ├── data.py                        # Leitura e normalização do CSV
│   ├── mcp_server.py                  # Servidor FastMCP (6 tools, 1 resource, 1 prompt)
│   ├── prompts.py                     # Instruções dos agentes
│   ├── tools.py                       # Ferramentas de consulta e cálculo eleitoral
│   ├── judge.py                       # Juiz LLM (Groq openai/gpt-oss-120b) com MCP somente leitura
│   ├── evaluate.py                    # Pipeline CLI de benchmark, métricas, CSVs e concordância
│   └── utils.py                       # Execução, tokens e monitoramento CPU/RAM/GPU
├── tests/
│   ├── test_mcp_server.py             # Validação direta do servidor MCP via stdio (sem LLM)
│   ├── test_systems_interface.py      # Contrato answer(question) e métricas dos 6 sistemas
│   ├── test_judge_and_eval.py         # Testes de perguntas.json, trajetória, juiz e CSVs
│   ├── test_agent_call_metrics.py     # Contagem de chamadas e isolamento entre execuções
│   └── test_arqs.py                   # Testes das ferramentas pandas
├── pytest.ini
├── requirement.txt                    # Dependências do cliente (LangGraph, CrewAI, Juiz, gráficos)
├── requirements-servidor.txt          # Dependências isoladas do FastMCP
└── README.md
```

### Arquivos principais

- <a href="https://github.com/DPDck972/BUWeb/blob/main/notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb"><img src="https://img.shields.io/badge/-Notebook-191A1B?style=flat-square&logo=jupyter" height="20" alt="Notebook" /></a>
  <a href="https://colab.research.google.com/github/DPDck972/BUWeb/blob/main/notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb"><img src="https://colab.research.google.com/assets/colab-badge.svg" height="20" alt="Open in Colab" /></a>
  [**`notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb`**](./notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb):
  notebook de preparação, experimentos, comparação das arquiteturas e avaliação.
- [**`data/bweb_2t_RN_261020260742.csv`**](./data/bweb_2t_RN_261020260742.csv):
  arquivo BUWeb usado pelas ferramentas e pelos testes.
- [**`data/perguntas.json`**](./data/perguntas.json):
  conjunto de 20 perguntas com categoria e ferramenta esperada.
- [`src/eleicao_ma/`](./src/eleicao_ma/): implementação Python das ferramentas,
  do servidor MCP, dos 6 sistemas, do juiz e do avaliador.

---

## ⚙️ Instalação

### Requisitos

- Python 3.10 ou superior;
- [Ollama](https://ollama.com/) instalado e em execução para executar o modelo;
- chave da API do Groq (`GROQ_API_KEY`) para executar o juiz LLM (`openai/gpt-oss-120b`);
- o CSV em `data/` (já incluído no repositório) ou um caminho definido por
  `BU_DATA_PATH`.

Clone o repositório e crie um ambiente virtual:

```bash
git clone https://github.com/DPDck972/BUWeb.git
cd BUWeb

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirement.txt
```

Instale as dependências do servidor MCP isoladamente; não as misture com as do
cliente LangGraph:

```bash
python -m pip install --target servidor_libs -r requirements-servidor.txt
```

O notebook também prepara essas dependências quando executado, se necessário.
Para executar o experimento validado no Colab, o notebook configura o modelo
`qwen3:8b`. Inicie o Ollama e baixe esse modelo:

```bash
ollama serve
```

Em outro terminal:

```bash
ollama pull qwen3:8b
```

---

## 📓 Executar o notebook ou a CLI local

- **Localmente via CLI (recomendado para reproduzir o benchmark completo dos 6 sistemas):**
  ```bash
  export GROQ_API_KEY="sua-chave-groq"
  PYTHONPATH=src python -m eleicao_ma.evaluate --output-dir results
  ```
  Isso gera `results/ambiente.json`, `results/resultados_execucoes.csv` e
  `results/verificacao_manual.csv`. Para rodar apenas um subconjunto:
  ```bash
  PYTHONPATH=src python -m eleicao_ma.evaluate --sistemas langgraph_unico crewai_unico
  ```
- **Localmente via notebook:** abra
  [`notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb`](./notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb)
  no VS Code ou Jupyter e execute as células em ordem, com o ambiente preparado
  e o Ollama ativo.
- **Google Colab:** use o botão **Open in Colab** acima.

O notebook organiza o experimento em etapas:

1. prepara e valida os dados BUWeb;
2. configura o servidor MCP, o modelo e as ferramentas;
3. executa as três arquiteturas em LangGraph;
4. repete o benchmark em CrewAI;
5. compara as respostas com um gabarito calculado sobre o CSV e com um juiz LLM;
6. consolida acertos, chamadas ao modelo e tempo de execução.

---

## 📊 Resultados experimentais (execução local · 6 sistemas × 20 perguntas = 120 execuções)

O benchmark completo foi executado localmente em **29/11/2026** sobre o conjunto
de **20 perguntas** em [`data/perguntas.json`](./data/perguntas.json), com os
dados brutos por execução registrados em
[`results/resultados_execucoes.csv`](./results/resultados_execucoes.csv) e o
ambiente documentado em [`results/ambiente.json`](./results/ambiente.json):

- **Hardware:** AMD Ryzen 7 9700X (8 núcleos / 16 threads), 30,94 GB RAM, **NVIDIA GeForce RTX 5060 (8 GiB VRAM)**;
- **Modelo local (todos os 6 sistemas):** `qwen3:8b` (quantização `Q4_K_M`, via Ollama `0.40.19` + CUDA 13);
- **Bibliotecas:** Python `3.12.3`, `langgraph 1.2.20`, `crewai 1.15.45`, `mcp 1.30.0`, `fastmcp 4.1.4`, `pandas 3.1.1`;
- **Juiz LLM (Groq + MCP somente leitura, sem vazamento de gabarito):** `openai/gpt-oss-120b` nas 60 execuções do LangGraph; devido ao limite diário de 200.000 TPD do plano gratuito do Groq, foram usados os fallbacks `qwen/qwen3.8-27b` (`crewai_unico` e `crewai_gerador_verificador` Q01–Q17) e `openai/gpt-oss-20b` (`crewai_gerador_verificador` Q18–Q20 e `crewai_supervisor`). O juiz consultou autonomamente o servidor MCP em **150 chamadas** ao longo das 120 execuções.

### Tabela comparativa completa (métricas obrigatórias)

| Sistema | Framework | Arquitetura | Acerto Juiz | Acerto Manual | Trajetória OK | Lat. Média / Med. / P95 (s) | Tempo Total (s) | Tokens (In / Out / Total) | Chamadas (Mod / Tools) | Pico CPU / RAM / GPU |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `langgraph_unico` | LangGraph | Agente único | 17/20 (85%) | **18/20 (90%)** | 85% | 2,90 / 2,58 / 6,20 | 57,9 | 38.357 / 2.597 / **40.954** | **37** / 18 | 61,9% / 1.482 MB / 6.867 MB |
| `langgraph_gerador_verificador` | LangGraph | Gerador + Verif. | **18/20 (90%)** | **18/20 (90%)** | 80% | 10,26 / 8,44 / 23,61 | 205,3 | 65.044 / 10.296 / 75.340 | 65 / 57 | 61,7% / 1.493 MB / 6.846 MB |
| `langgraph_supervisor` | LangGraph | Supervisor | 13/20 (65%) | 13/20 (65%) | 70% | 9,76 / 9,61 / 16,06 | 195,2 | 81.391 / 10.905 / 92.296 | 133 / 31 | 61,8% / 1.246 MB / 6.928 MB |
| `crewai_unico` | CrewAI | Agente único | 14/20 (70%)* | **19/20 (95%)** | **90%** | **2,32 / 1,78 / 4,89** | **46,3** | 42.750 / 2.983 / 45.733 | **37** / 17 | 36,9% / 1.018 MB / 6.171 MB |
| `crewai_gerador_verificador` | CrewAI | Gerador + Verif. | 13/20 (65%)* | **19/20 (95%)** | **90%** | 4,42 / 3,82 / 9,46 | 88,5 | 76.560 / 5.738 / 82.298 | 64 / 24 | 100,0% / 1.069 MB / 6.134 MB |
| `crewai_supervisor` | CrewAI | Supervisor | 14/20 (70%) | 14/20 (70%) | 70% | 7,05 / 6,42 / 14,06 | 140,9 | 75.678 / 9.859 / 85.537 | 90 / 29 | 38,6% / 1.047 MB / 6.122 MB |

> \* Na verificação manual completa ([`results/verificacao_manual.csv`](./results/verificacao_manual.csv)), identificou-se que o modelo fallback menor (`qwen/qwen3.8-27b`) gerou 10 falsos negativos no CrewAI por erro de formatação (`<tool_call>` em texto puro) ou autocontradição; veja a análise de concordância e Kappa de Cohen abaixo.

### Gráfico obrigatório: Acerto versus Custo

![Fronteira Acerto vs. Custo](docs/images/acerto_vs_custo.png)

### Taxa de acerto vs. trajetória e distribuição de latência

![Acerto e Trajetória por Sistema](docs/images/acerto_e_trajetoria.png)

![Latência Média, Mediana e P95](docs/images/latencia_metricas.png)

### Análise de erros por pergunta e categoria

![Mapa de Acertos e Erros por Pergunta](docs/images/matriz_erros_perguntas.png)

- **Consultas diretas a itens específicos (`Q01–Q04`), `Q06`, `Q14` e `Q19`:** **100% de acerto (6/6 sistemas)** — ferramentas com filtros objetivos e resposta direta funcionam de forma confiável até com um agente único.
- **Pergunta fora de escopo com conhecimento geral (`Q20` — *"Qual é a capital do RN?"*):** **0/6 sistemas acertaram**. Todos os seis sistemas cederam ao conhecimento paramétrico pré-treinado do `qwen3:8b` e responderam *"Natal"* em vez de recusar, mesmo com a regra explícita no prompt de sistema.
- **Busca aberta sem filtro de cargo (`Q05` — *"mais votos nulos no total geral"*):** `langgraph_unico` e `langgraph_gerador_verificador` chamaram `total_por_tipo` (que retorna só o somatório global, não o ranking por seção), e `langgraph_supervisor` acionou `total_sem_biometria` por erro de roteamento.
- **Falha de rigor ortográfico na `Q07` (`langgraph_unico`):** todos os 10 valores numéricos e zonas/seções do ranking conferiam com o CSV oficial (`37, 36, 35, 31, 29...`), porém o modelo grafou `Cerrro Corá` (um `"r"` extra na 8ª posição), o que levou o juiz `openai/gpt-oss-120b` a rejeitar a resposta — reclassificada como correta na revisão manual.
- **Degradação no Supervisor (`langgraph_supervisor` — 13/20; `crewai_supervisor` — 14/20):** erros de delegação do supervisor (chamando `total_sem_biometria` em Q05/Q15/Q16, trocando Zona 3 por Zona 1 em Q13, ou alucinando `"A cor da seção 999 é branca"` na Q17 do CrewAI) multiplicaram as chamadas por 2,4× a 3,6× com queda de **25 p.p.** de acerto frente ao agente único.

### Verificação manual e concordância com o juiz

Todas as **120 execuções** foram revisadas manualmente contra os dados oficiais do CSV em [`results/verificacao_manual.csv`](./results/verificacao_manual.csv) e avaliadas por `calcular_concordancia_juiz()` em [`src/eleicao_ma/evaluate.py`](./src/eleicao_ma/evaluate.py):

| Recorte | Avaliados | Concordâncias | Falsos Positivos (Juiz) | Falsos Negativos (Juiz) | Taxa de Concordância | Kappa de Cohen |
|---|---:|---:|---:|---:|---:|---:|
| **Geral (todos os 6 sistemas)** | **120** | **108** | **0** | **12** | **90,0%** | **0,7014** |
| Juiz `openai/gpt-oss-120b` (LangGraph) | 60 | 59 | 0 | 1 | **98,3%** | **0,9462** |
| Juiz `openai/gpt-oss-20b` (CrewAI final) | 23 | 22 | 0 | 1 | **95,7%** | **0,9013** |
| Juiz `qwen/qwen3.8-27b` (fallback TPD) | 37 | 27 | 0 | 10 | 73,0% | 0,1232 |

- **Zero falsos positivos:** em todas as 89 aprovações do juiz LLM (`veredito_juiz == True`), a verificação manual confirmou 100% de acurácia factual.
- **Assimetria dos modelos de juiz:** `openai/gpt-oss-120b` (Kappa **0,946**) e `openai/gpt-oss-20b` (Kappa **0,901**) apresentaram concordância quase perfeita com o auditor humano; já o fallback `qwen/qwen3.8-27b` concentrou 10 das 12 discordâncias por emitir `<tool_call>` em texto puro na rodada final ou se autocontradizer em Q09/Q12 — reforçando empiricamente a importância da verificação manual dos vereditos.

### Conclusão crítica: o uso de mais de um agente se justifica?

**Para o domínio de auditoria de Boletins de Urna (BUWeb) com 6 ferramentas MCP bem especificadas e o modelo local `qwen3:8b`, o uso de arquiteturas multiagente NÃO se justifica:**

1. **O Agente Único domina a fronteira de Pareto nos dois frameworks:** após a verificação manual, `langgraph_unico` alcançou **90% (18/20)** em apenas **37 chamadas / 40.954 tokens / 2,90 s de latência média**, e `crewai_unico` alcançou **95% (19/20)** — errando apenas a pergunta fora de escopo `Q20` — em **37 chamadas / 45.733 tokens / 2,32 s de latência média (P95 de 4,89 s)**.
2. **Gerador + Verificador não trouxe ganho líquido de acurácia frente ao Agente Único na revisão manual** (empatou em **90%** no LangGraph e em **95%** no CrewAI), mas multiplicou o custo operacional: **1,73×–1,76× mais chamadas ao modelo**, **1,80×–1,84× mais tokens** e **1,9×–3,5× mais latência** (`205,3 s` vs. `57,9 s` no LangGraph; `88,5 s` vs. `46,3 s` no CrewAI).
3. **Supervisor + Especialistas degradou significativamente o desempenho nos dois frameworks:** caiu **−25 p.p.** tanto no LangGraph (**65%** vs. **90%**, com **133 chamadas** — 3,6× mais caro) quanto no CrewAI (**70%** vs. **95%**, com **90 chamadas** e **3× mais latência**). Com um modelo local de 8B, a delegação em múltiplos saltos introduz erros de roteamento e perda de contexto maiores do que o ganho de dividir 6 ferramentas objetivas.

---

## 🎥 Vídeo de apresentação

- **Link do vídeo (15–20 min):** [*(Vídeo da apresentação do projeto)](https://drive.google.com/file/d/14WmkWfWxnFDi1Gu0VUr1Zq6aHazY8FdZ/view?usp=sharing)*
- **Slides da apresentação:** *(inserir arquivo em `docs/` antes da submissão final)*

---

## 🧪 Testes

Com as dependências instaladas e o arquivo de dados disponível:

```bash
python -m pytest -q
```

Os testes de métricas usam modelos falsos, sem necessidade de iniciar o Ollama,
e `tests/test_mcp_server.py` valida diretamente o servidor FastMCP via `stdio`
sem LLM (6 ferramentas, tratamento de erros, resource `eleicao-RN://schema` e
prompt `recomendar_analise`). A evidência completa da validação sem LLM está
registrada em [`docs/validacao_mcp.md`](./docs/validacao_mcp.md).
A avaliação do notebook e os benchmarks com o modelo real requerem o Ollama e o
CSV BUWeb.

---

## 🛡️ Fonte dos dados

O arquivo do projeto é baseado nos Boletins de Urna disponibilizados pelo TSE.
Consulte o [Portal de Dados Abertos do TSE](https://dadosabertos.tse.jus.br/)
para informações sobre os dados eleitorais e suas atualizações.
