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
- **Juiz LLM (Groq + MCP somente leitura, sem vazamento de gabarito):** `openai/gpt-oss-120b` em **todas as 120 execuções (60 LangGraph + 60 CrewAI)**, sem nenhum fallback, consultando autonomamente o servidor MCP em modo somente leitura.

### Tabela comparativa completa (métricas obrigatórias)

| Sistema | Framework | Arquitetura | Acerto Juiz | Acerto Manual | Trajetória OK | Lat. Média / Med. / P95 (s) | Tempo Total (s) | Tokens (In / Out / Total) | Chamadas (Mod / Tools) | Pico CPU / RAM / GPU |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `langgraph_unico` | LangGraph | Agente único | 17/20 (85%) | **18/20 (90%)** | **90%** | 2,96 / 2,68 / 6,76 | 59,2 | 38.114 / 2.582 / **40.696** | **37** / 17 | 100,0% / 1.006 MB / 6.635 MB |
| `langgraph_gerador_verificador` | LangGraph | Gerador + Verif. | **18/20 (90%)** | **18/20 (90%)** | **90%** | 12,78 / 9,86 / 27,65 | 255,6 | 63.594 / 11.697 / 75.291 | 64 / 57 | 65,3% / 990 MB / 6.658 MB |
| `langgraph_supervisor` | LangGraph | Supervisor | 12/20 (60%) | 12/20 (60%) | 70% | 10,10 / 9,78 / 17,17 | 201,9 | 77.664 / 10.265 / 87.929 | 130 / 28 | 61,7% / 982 MB / 6.591 MB |
| `crewai_unico` | CrewAI | Agente único | **18/20 (90%)** | **19/20 (95%)** | **90%** | **2,32 / 1,71 / 4,92** | **46,4** | 42.750 / 2.983 / 45.733 | **37** / 17 | 51,2% / 1.185 MB / 6.127 MB |
| `crewai_gerador_verificador` | CrewAI | Gerador + Verif. | **18/20 (90%)** | **19/20 (95%)** | **90%** | 4,27 / 3,53 / 9,47 | 85,5 | 75.361 / 5.685 / 81.046 | 63 / 23 | 35,7% / 1.042 MB / 6.103 MB |
| `crewai_supervisor` | CrewAI | Supervisor | 13/20 (65%) | 13/20 (65%) | 65% | 7,48 / 6,42 / 14,49 | 149,6 | 83.172 / 10.428 / 93.600 | 97 / 31 | 37,5% / 1.060 MB / 6.101 MB |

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
- **Degradação no Supervisor (`langgraph_supervisor` — 12/20; `crewai_supervisor` — 13/20):** erros de delegação do supervisor (chamando `total_sem_biometria` em Q05/Q15/Q16, trocando zona na Q13, invertendo seções na Q10/Q11 ou alucinando `"A cor da seção 999 é branca"` na Q17 do CrewAI) multiplicaram as chamadas por 2,6× a 3,5× com queda de **25 a 30 p.p.** de acerto frente ao agente único.

### Verificação manual e concordância com o juiz

Todas as **120 execuções** (todas avaliadas por `openai/gpt-oss-120b` + MCP) foram revisadas manualmente contra os dados oficiais do CSV em [`results/verificacao_manual.csv`](./results/verificacao_manual.csv) e medidas por `calcular_concordancia_juiz()` em [`src/eleicao_ma/evaluate.py`](./src/eleicao_ma/evaluate.py):

| Métrica de Concordância (120 execuções · `openai/gpt-oss-120b`) | Valor |
|---|---:|
| Total avaliado | **120** |
| Concordâncias | **117** |
| Discordâncias (Falsos Positivos / Falsos Negativos do Juiz) | **3** (0 FP / 3 FN) |
| **Taxa de concordância** | **97,5%** |
| **Kappa de Cohen** | **0,9180** *(concordância quase perfeita)* |

- **Zero falsos positivos:** todas as 96 aprovações do juiz LLM (`veredito_juiz == True`) foram confirmadas como corretas na auditoria manual.
- **As 3 discordâncias (falsos negativos do juiz):** `langgraph_unico` na Q18 (o agente informou corretamente que a seção `3/500` não foi encontrada, mas o juiz marcou `False` apesar de confirmar o fato na justificativa) e `crewai_unico` / `crewai_gerador_verificador` na Q05 (todos os 10 números, zonas e seções do ranking estavam exatos, mas o juiz rejeitou pela grafia `"Ceará Corá"` em vez de `"Cerro Corá"` no 10º item).

### Conclusão crítica: o uso de mais de um agente se justifica?

**Para o domínio de auditoria de Boletins de Urna (BUWeb) com 6 ferramentas MCP bem especificadas e o modelo local `qwen3:8b`, o uso de arquiteturas multiagente NÃO se justifica:**

1. **O Agente Único domina a fronteira de Pareto nos dois frameworks:** `langgraph_unico` alcançou **85% no juiz / 90% manual** em apenas **37 chamadas / 40.696 tokens / 2,96 s de latência média**, e `crewai_unico` alcançou **90% no juiz / 95% manual** — errando de fato apenas a pergunta fora de escopo `Q20` — em **37 chamadas / 45.733 tokens / 2,32 s de latência média (P95 de 4,92 s)**.
2. **Gerador + Verificador não superou o Agente Único na auditoria manual** (empatou em **90%** no LangGraph e em **95%** no CrewAI; no juiz empatou no CrewAI em 90% e ganhou apenas +1 caso de rigor na Q18 no LangGraph), multiplicando o custo operacional: **1,7× mais chamadas ao modelo**, **1,8× mais tokens** e **1,8×–4,3× mais latência** (`255,6 s` vs. `59,2 s` no LangGraph; `85,5 s` vs. `46,4 s` no CrewAI).
3. **Supervisor + Especialistas degradou significativamente o desempenho nos dois frameworks:** caiu **−25 a −30 p.p.** tanto no LangGraph (**60%** vs. **85%/90%**, com **130 chamadas** — 3,5× mais caro) quanto no CrewAI (**65%** vs. **90%/95%**, com **97 chamadas** e **3,2× mais latência**). Com um modelo local de 8B, a delegação em múltiplos saltos introduz erros de roteamento e perda de contexto maiores do que o ganho de dividir 6 ferramentas objetivas.

---

## 🎥 Vídeo de apresentação

- **Link do vídeo (15–20 min):** *(inserir link após gravação)*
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
