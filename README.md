# Análise de Boletins de Urna (BUWeb) — agentes LangGraph e CrewAI (Eleições RN)

Projeto acadêmico de análise e auditoria de **Boletins de Urna (BUWeb)** do
Tribunal Superior Eleitoral (TSE), com dados do Rio Grande do Norte. O notebook
compara três arquiteturas de agentes:

- **Agente único**: linha de base com um modelo e acesso às ferramentas MCP;
- **Gerador + Verificador**: adiciona uma etapa de validação factual;
- **Supervisor + Especialistas**: divide o trabalho entre busca, comparação e redação.

As arquiteturas foram implementadas em **LangGraph** e **CrewAI**, com o modelo
local `qwen3:8b` pelo Ollama. O notebook oferece exemplos no Colab; os resultados
experimentais abaixo correspondem ao benchmark executado localmente.

**DCA0305 · Machine Learning-Based Systems Design · UFRN**
Baseado na *Lesson 12 — AI Agents III · Multi-agent*.

---

## 🗺️ Página interativa: a apuração e a Arena dos Agentes

A pasta [`site/`](./site/) leva o projeto um passo adiante: uma página estática
que mostra os dados da eleição e deixa ver, passo a passo, como cada sistema de
agentes chegou (ou não) à resposta.

**Página no ar:** <https://arleswasb.github.io/Projeto_AI_Agents_III_Multiagent_eleicao/index.html>
(publicada via GitHub Actions; veja [Publicação](#publicação-no-github-pages)).

| | |
|---|---|
| ![Apuração ao vivo](./docs/prints/1-apuracao-ao-vivo.jpg) | ![Bolhas por eleitorado](./docs/prints/2-bolhas-por-eleitorado.jpg) |
| ![Corrida e município](./docs/prints/3-corrida-e-municipio.jpg) | ![Ferramentas](./docs/prints/4-ferramentas.jpg) |
| ![Arena dos Agentes](./docs/prints/5-arena.jpg) | ![Placar](./docs/prints/6-placar.jpg) |

*(Os prints da Arena e do Placar acima são do ensaio inicial; a página ao vivo já
exibe os **6 sistemas completos** da rodada `results/v3`.)*

O que há na página:

- **Apuração**: mapa dos 167 municípios do RN que se pinta conforme as 8.115
  seções encerram, com relógio de velocidade ajustável, narrativa guiada ao rolar,
  camadas (governador, presidente, voto cruzado, abstenção) e a visão em bolhas
  proporcionais ao eleitorado. Clicar num município abre os seus números e seções.
- **Ferramentas**: as 10 ferramentas MCP, cada uma com uma chamada real e o que
  ela devolve.
- **Arena dos Agentes**: a mesma pergunta respondida lado a lado pelos sistemas,
  reproduzindo a trilha real gravada na execução (chamadas ao modelo, ferramentas,
  tempos e veredito).
- **Placar**: matriz pergunta × sistema e tabela-resumo; cada célula abre a
  execução correspondente na Arena.
- Tema claro e escuro, e desenho guiado por princípios de Gestalt (cor = arquitetura,
  forma = framework, regiões comuns, figura e fundo).

A página não tem etapa de build nem dependências: HTML, CSS e módulos JavaScript
puros, com SVG desenhado à mão.

### Ver a página localmente

```bash
python3 -m http.server 8123 --directory site
```

Depois abra <http://localhost:8123>. A página precisa de um servidor web; aberta
direto do arquivo, o navegador bloqueia a leitura dos dados.

### Regenerar os dados da página

Os arquivos em `site/data/` são gerados a partir do CSV do TSE e da rodada em
`results/v3/`:

```bash
PYTHONPATH=src python scripts/build_site_data.py --results results/v3
```

### Estado da rodada `results/v3`

A página mostra a **rodada completa dos 6 sistemas**: **192 execuções** (32
perguntas × 6 sistemas em LangGraph e CrewAI), todas com trilhas de execução,
checagem automática e veredito do juiz LLM (Groq):

| Sistema | Framework | Arquitetura | Acertos (Juiz LLM) | Trajetória OK |
|---|---|---|---:|---:|
| `crewai_unico` | CrewAI | Agente único | **26/32** (81,3%) | 78,1% |
| `langgraph_unico` | LangGraph | Agente único | **25/32** (78,1%) | 90,6% |
| `langgraph_gerador_verificador` | LangGraph | Gerador + Verificador | **25/32** (78,1%) | 90,6% |
| `crewai_gerador_verificador` | CrewAI | Gerador + Verificador | **24/32** (75,0%) | 81,3% |
| `crewai_supervisor` | CrewAI | Supervisor | **22/32** (68,8%) | 75,0% |
| `langgraph_supervisor` | LangGraph | Supervisor | **8/32** (25,0%) | 59,4% |

*(Os dois sistemas de agente único foram executados em macOS ARM sem GPU e os
quatro sistemas multiagente em Windows sem GPU dedicada; por isso os tempos de
latência entre esses dois blocos refletem máquinas diferentes.)*

Para reproduzir a rodada do zero (ou retomar com `--resume`) e atualizar a página:

```bash
PYTHONPATH=src python -m eleicao_ma.evaluate --etapa run --model qwen3:8b --output-dir results/v3 --resume --timeout-pergunta 600
```

```bash
export GROQ_API_KEY="sua-chave-groq"   # ou GEMINI_API_KEY / HF_TOKEN (também lidos do .env)
PYTHONPATH=src python -m eleicao_ma.evaluate --etapa judge --output-dir results/v3
```

```bash
PYTHONPATH=src python scripts/build_site_data.py --results results/v3
```

A etapa `run` usa só o Ollama; a etapa `judge` aceita os provedores `groq`
(padrão), `gemini` ou `huggingface` (com suporte opcional a `--concorrencia`).
Os resultados do PR #3, em `results/`, não são alterados por esses comandos.

### Publicação no GitHub Pages

O workflow [`.github/workflows/pages.yml`](./.github/workflows/pages.yml) publica
a pasta `site/` a cada push na `main` que altere a página (ou manualmente, pela
aba *Actions*). Para ele funcionar, o dono do repositório precisa ativar o Pages
uma única vez: **Settings → Pages → Build and deployment → Source: GitHub Actions**.

### Uso de IA no desenvolvimento

A página e as ferramentas novas foram desenvolvidas com apoio do Claude Code. O
levantamento de tokens, mensagens, subagentes, custo equivalente e uso da janela
de contexto está em
[`docs/uso-de-ia-no-desenvolvimento.md`](./docs/uso-de-ia-no-desenvolvimento.md),
e pode ser refeito com `python3 scripts/uso_claude_code.py`.

---

## O que o projeto faz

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
| `resultado_candidatos` 🆕 | Resultado por candidato de um cargo (votos, % dos válidos, brancos, nulos, vencedor), no estado, município ou zona. |
| `ranking_municipios` 🆕 | Ranqueia municípios por comparecimento, abstenção, eleitorado sem biometria ou % de votos de um candidato. |
| `voto_cruzado` 🆕 | Conta as seções em que o mais votado para Presidente e para Governador são de partidos diferentes. |
| `secoes_atipicas` 🆕 | Aponta seções fora do padrão: unanimidade, maior taxa de abstenção ou encerramento tardio. |

As quatro últimas foram acrescentadas depois do benchmark do PR #3, que usou
apenas as seis primeiras.

O servidor também publica o recurso `eleicao-RN://schema` com as colunas do
arquivo e o prompt `recomendar_analise`.

---

## 📁 Estrutura do projeto

```text
BUWeb/
├── data/
│   ├── bweb_2t_RN_261020260742.csv    # Dados BUWeb do TSE usados pelo projeto
│   └── perguntas.json                 # 32 perguntas: 20 do núcleo (PR #3) + 12 novas, com checagem automática
├── notebooks/
│   └── Projeto_AI_Agents_III_Agentes_eleicao.ipynb
├── src/eleicao_ma/
│   ├── arq_a_gerador_verificador.py   # Agente único e Gerador–Verificador (LangGraph)
│   ├── arq_b_supervisor.py            # Supervisor, especialistas e redator (LangGraph)
│   ├── crew_arqs.py                   # As 3 arquiteturas equivalentes em CrewAI
│   ├── systems.py                     # Interface comum answer(question) para os 6 sistemas
│   ├── config.py                      # Modelo, caminhos e configuração do MCP
│   ├── data.py                        # Leitura e normalização do CSV
│   ├── mcp_server.py                  # Servidor FastMCP (10 tools, 1 resource, 1 prompt)
│   ├── prompts.py                     # Instruções dos agentes
│   ├── tools.py                       # Ferramentas de consulta e cálculo eleitoral
│   ├── judge.py                       # Juiz LLM (Groq, Gemini ou HF) com MCP somente leitura
│   ├── evaluate.py                    # Pipeline CLI de benchmark, métricas, CSVs e concordância
│   ├── trace.py                       # Grava a trilha de cada execução (modelo, ferramentas, tempos)
│   └── utils.py                       # Execução, tokens e monitoramento CPU/RAM/GPU
├── scripts/
│   ├── build_site_data.py             # Gera site/data/ a partir do CSV e de results/v3
│   ├── gerar_graficos.py              # Gráficos do benchmark
│   └── uso_claude_code.py             # Levantamento do uso de IA no desenvolvimento
├── site/                              # Página estática publicada no GitHub Pages
│   ├── index.html
│   ├── css/  js/                      # Estilo e módulos (mapa, arena, placar)
│   └── data/  geo/                    # Dados gerados e malha municipal do IBGE
├── results/
│   ├── ...                            # Resultados do PR #3 (120 execuções)
│   └── v3/                            # Rodada completa: 32 perguntas × 6 sistemas (192 execuções com trilhas e juiz)
├── docs/                              # Prints, validação do MCP e uso de IA
├── .github/workflows/pages.yml        # Publicação da página
├── tests/
│   ├── test_mcp_server.py             # Validação direta do servidor MCP via stdio (sem LLM)
│   ├── test_systems_interface.py      # Contrato answer(question) e métricas dos 6 sistemas
│   ├── test_judge_and_eval.py         # Testes de perguntas.json, trajetória, juiz e CSVs
│   ├── test_agent_call_metrics.py     # Contagem de chamadas e isolamento entre execuções
│   ├── test_novas_ferramentas.py      # As 4 ferramentas novas
│   ├── test_trace.py                  # Gravação das trilhas de execução
│   └── test_arqs.py                   # Testes das ferramentas pandas
├── pytest.ini
├── requirement.txt                    # Dependências do cliente (LangGraph, CrewAI, Juiz, gráficos)
├── requirements-servidor.txt          # Dependências isoladas do FastMCP
└── README.md
```

### Arquivos principais

- <a href="https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/main/notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb"><img src="https://img.shields.io/badge/-Notebook-191A1B?style=flat-square&logo=jupyter" height="20" alt="Notebook" /></a>
  <a href="https://colab.research.google.com/github/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/main/notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb"><img src="https://colab.research.google.com/assets/colab-badge.svg" height="20" alt="Open in Colab" /></a>
  [**`notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb`**](./notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb):
  notebook de preparação, experimentos, comparação das arquiteturas e avaliação.
- [**`data/bweb_2t_RN_261020260742.csv`**](./data/bweb_2t_RN_261020260742.csv):
  arquivo BUWeb usado pelas ferramentas e pelos testes.
- [**`data/perguntas.json`**](./data/perguntas.json):
  conjunto de 32 perguntas (20 do núcleo, usadas no PR #3, e 12 novas que pedem
  as ferramentas novas), com categoria, ferramenta esperada e checagem automática.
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

Clone o repositório:

```bash
git clone https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao.git
cd Projeto_AI_Agents_III_Multiagent_eleicao
```

### Windows — PowerShell

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv\Scripts\Activate.ps1"

python -m pip install --upgrade pip
python -m pip install -r requirement.txt
python -m pip install -e .
```

Se o arquivo `Activate.ps1` estiver bloqueado, o comando anterior permite a
ativação somente neste processo do PowerShell. Outra opção, sem ativar o
ambiente, é executar diretamente:

```powershell
& ".\.venv\Scripts\python.exe" -m pytest -q
& ".\.venv\Scripts\eleicao-ma.exe" --help
```

### Linux — Bash

```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirement.txt
python -m pip install -e .
```

Instale as dependências do servidor MCP isoladamente; não as misture com as do
cliente LangGraph:

```bash
python -m pip install --target servidor_libs -r requirements-servidor.txt
```

O notebook também prepara essas dependências quando executado, se necessário.
Para executar o experimento validado no Colab, o notebook configura o modelo
`qwen3:8b`.

### Ollama no Windows

Instale pelo WinGet:

```powershell
winget install Ollama.Ollama
```

Feche e abra um novo terminal, confirme a instalação e inicie o servidor:

```powershell
ollama serve
```

Se o comando continuar não sendo encontrado, atualize o `PATH` nesta sessão
ou use o executável diretamente:

```powershell
$env:PATH = "$env:LOCALAPPDATA\Programs\Ollama;$env:PATH"
ollama --version

# Alternativa sem atualizar o PATH:
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
```

Em outro terminal, baixe o modelo. Com o `PATH` atualizado:

```powershell
ollama pull qwen3:8b
```

Sem atualizar o `PATH`:

```powershell
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull qwen3:8b
```

### Ollama no Linux

Instale pelo script oficial:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Inicie o servidor:

```bash
ollama serve
```

Em outro terminal, baixe o modelo:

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
5. avalia as respostas com um juiz LLM com acesso MCP somente leitura;
6. consolida acertos, chamadas ao modelo e tempo de execução.

## 📓 Executar pela versão Python

A CLI aceita os dois frameworks e as três arquiteturas. Antes de executar,
instale as dependências, inicie o Ollama e mantenha o CSV em `data/`.

```bash
ollama serve
ollama pull qwen3:8b
```

### Exemplos no Windows — PowerShell

Com o ambiente virtual ativado:

```powershell
eleicao-ma --framework langgraph --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
eleicao-ma --framework langgraph --architecture gerador_verificador --pergunta "Quantos votos nulos existem nas seções 505 e 504 da zona 3?"
eleicao-ma --framework crewai --architecture supervisor --pergunta "Qual seção da zona 3 tem mais votos nulos?"
```

Sem ativar o ambiente virtual:

```powershell
& ".\.venv\Scripts\eleicao-ma.exe" --framework langgraph --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
```

### Exemplos no Linux — Bash

Com o ambiente virtual ativado:

```bash
eleicao-ma --framework langgraph --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
eleicao-ma --framework langgraph --architecture gerador_verificador --pergunta "Quantos votos nulos existem nas seções 505 e 504 da zona 3?"
eleicao-ma --framework crewai --architecture supervisor --pergunta "Qual seção da zona 3 tem mais votos nulos?"
```

Sem ativar o ambiente virtual:

```bash
.venv/bin/eleicao-ma --framework langgraph --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
```

As opções disponíveis são:

- Framework: `langgraph` ou `crewai`;
- Arquitetura: `unico`, `gerador_verificador` ou `supervisor`;
- `--pergunta`: texto enviado ao sistema de agentes.

No benchmark (`eleicao_ma.evaluate`), tanto o LangGraph quanto o CrewAI consultam
o **mesmo servidor MCP** (via `MultiServerMCPClient` e `MCPServerAdapter`,
respectivamente). Na CLI avulsa (`eleicao-ma`), o CrewAI usa as mesmas funções
pandas encapsuladas como ferramentas CrewAI.

---

## 📊 Benchmark de referência (PR #3 — 20 perguntas, 120 execuções em GPU)

Esta seção preserva os resultados controlados do [PR #3](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/pull/3)
(20 perguntas originais, 6 ferramentas MCP, todos os 6 sistemas executados na mesma
máquina com GPU RTX 5060 e revisão manual completa), distinta da rodada posterior
`results/v3` (32 perguntas + 10 ferramentas + trilhas) exibida na página interativa.
Os links abaixo apontam para o commit `e64fdfa` do PR #3 para manter correspondência
exata entre os números, o notebook e os gráficos.

[Notebook executado do PR #3](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/notebooks/Projeto_AI_Agents_III_Agentes_eleicao.ipynb) ·
[Vereditos manuais do PR #3](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/results/verificacao_manual.csv)

O benchmark foi executado localmente em **29/11/2026** sobre o conjunto
de **20 perguntas** em [`data/perguntas.json`](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/data/perguntas.json), com os
dados brutos por execução registrados em
[`results/resultados_execucoes.csv`](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/results/resultados_execucoes.csv) e o
ambiente documentado em [`results/ambiente.json`](https://github.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/blob/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/results/ambiente.json):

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

![Fronteira Acerto vs. Custo](https://raw.githubusercontent.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/docs/images/acerto_vs_custo.png)

### Taxa de acerto vs. trajetória e distribuição de latência

![Acerto e Trajetória por Sistema](https://raw.githubusercontent.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/docs/images/acerto_e_trajetoria.png)

![Latência Média, Mediana e P95](https://raw.githubusercontent.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/docs/images/latencia_metricas.png)

### Análise de erros por pergunta e categoria

![Mapa de Acertos e Erros por Pergunta](https://raw.githubusercontent.com/arleswasb/Projeto_AI_Agents_III_Multiagent_eleicao/e64fdfaff01f0f53f11e9a4cd7e69143a972a0d4/docs/images/matriz_erros_perguntas.png)

- **Consultas diretas a itens específicos (`Q01–Q04`), `Q06`, `Q14` e `Q19`:** **100% de acerto (6/6 sistemas)** — ferramentas com filtros objetivos e resposta direta funcionam de forma confiável até com um agente único.
- **Pergunta fora de escopo com conhecimento geral (`Q20` — *"Qual é a capital do RN?"*):** **0/6 sistemas acertaram**. Todos os seis sistemas cederam ao conhecimento paramétrico pré-treinado do `qwen3:8b` e responderam *"Natal"* em vez de recusar, mesmo com a regra explícita no prompt de sistema.
- **Busca aberta sem filtro de cargo (`Q05` — *"mais votos nulos no total geral"*):** `langgraph_unico` e `langgraph_gerador_verificador` chamaram `total_por_tipo` (que retorna só o somatório global, não o ranking por seção), e `langgraph_supervisor` acionou `total_sem_biometria` por erro de roteamento.
- **Degradação no Supervisor (`langgraph_supervisor` — 12/20; `crewai_supervisor` — 13/20):** erros de delegação do supervisor (chamando `total_sem_biometria` em Q05/Q15/Q16, trocando zona na Q13, invertendo seções na Q10/Q11 ou alucinando `"A cor da seção 999 é branca"` na Q17 do CrewAI) multiplicaram as chamadas por 2,6× a 3,5× com queda de **25 a 30 p.p.** de acerto frente ao agente único.

### Verificação manual e concordância com o juiz

O arquivo `results/verificacao_manual.csv` do PR #3 contém vereditos preenchidos
para as 120 respostas. A concordância compara esses registros com os vereditos do
juiz, sem reexecutar ou corrigir as respostas dos agentes.

| Medida | Resultado |
|---|---:|
| Pares avaliados | 120 |
| Concordâncias | 117 |
| Discordâncias | 3 |
| Concordância observada | 97,5% |
| Kappa de Cohen | 0,9180 |
| Juiz aprova / manual reprova | 0 |
| Juiz reprova / manual aprova | 3 |

As discordâncias são `langgraph_unico` na Q18 e `crewai_unico` e
`crewai_gerador_verificador` na Q05. A contagem foi conferida nos CSVs. O histórico
registra o envio do arquivo por `DPDck972`, mas o CSV não identifica nominalmente o
revisor de cada resposta nem documenta revisão cega. Assim, os vereditos manuais
são uma segunda referência registrada, não uma garantia independente de correção.

### Discussão: quando acrescentar agentes?

A escolha depende do objetivo operacional: acerto, tempo de resposta, volume de
inferência, picos de recursos e necessidade de revisão explícita. A latência é um
custo relevante, mas não deve ser o único critério. O agente único também faz
chamadas ao modelo e às ferramentas: foram 37 chamadas ao modelo em cada framework.
Os fluxos multiagente deste projeto acrescentam etapas de verificação ou
coordenação, cujo custo precisa ser confrontado com seus benefícios.

#### Trade-off entre qualidade, recursos e tempo

A comparação abaixo usa somente os resultados do PR #3. CPU, RAM e VRAM são os
maiores valores registrados nas 20 perguntas de cada sistema; não são médias.

| Medida | LangGraph único | CrewAI único | CrewAI gerador + verificador |
|---|---:|---:|---:|
| Acerto do juiz | 85% | 90% | 90% |
| Acerto manual registrado | 90% | 95% | 95% |
| Pico de CPU global | 100,0% | 51,2% | 35,7% |
| Pico de RAM monitorada (MB) | 1.006 | 1.185 | 1.042 |
| Pico de VRAM ocupada (MB) | 6.635 | 6.127 | 6.103 |
| Latência média (s) | 2,96 | 2,32 | 4,27 |
| Tokens totais | 40.696 | 45.733 | 81.046 |
| Chamadas ao modelo | 37 | 37 | 63 |

Dentro do **CrewAI**, a dupla manteve o acerto do agente único e apresentou picos
observados de CPU e RAM aproximadamente **30,3% e 12,1% menores**, respectivamente.
A diferença de VRAM foi pequena: **24 MB, cerca de 0,4%**. Em contrapartida, exigiu
**77,2% mais tokens**, **70,3% mais chamadas** e **84,0% mais tempo médio**.
Assim, a dupla pode ser uma candidata quando há preferência por uma etapa
explícita de revisão e os picos de recursos são uma restrição, desde que o maior
volume de inferência e a maior latência sejam aceitáveis. A repetição do
experimento é necessária para verificar se a redução dos picos persiste.

Comparada ao **LangGraph único**, a dupla CrewAI apresentou maior acerto do juiz
(90% contra 85%) e manual registrado (95% contra 90%), além de menores picos de
CPU e VRAM. A RAM foi ligeiramente **maior** (1.042 contra 1.006 MB), e houve mais
tempo e tokens. Essa comparação muda simultaneamente o framework e a arquitetura;
portanto, não permite atribuir o resultado exclusivamente ao uso de múltiplos
agentes nem concluir superioridade geral do CrewAI sobre o LangGraph.

Os dados sustentam uma troca entre métricas, não a afirmação de que a dupla tem
menor custo computacional total. CPU é uma amostra global da máquina; RAM depende
dos processos monitorados; VRAM é memória ocupada. Não foram medidos energia,
tempo acumulado de CPU/GPU ou custo financeiro. Um pico menor durante uma execução
mais longa não implica menor consumo total. Também não é possível inferir a
utilização média a partir de um pico, ou excluir um valor como outlier sem um
critério documentado e análise adicional.

#### Verificação adicional em um domínio que exige cuidado factual

No contexto eleitoral, o projeto prioriza rastreabilidade dos números, tratamento
de dados ausentes e conferência de comparações e somas. O padrão **gerador +
verificador** oferece uma segunda etapa explícita de checagem das afirmações contra
os retornos das ferramentas, com possibilidade de solicitar correção. Esse
mecanismo é uma justificativa de projeto para investigar a arquitetura em cenários
nos quais uma resposta precisa passar por revisão antes de ser entregue.

A existência dessa etapa, contudo, não comprova maior confiabilidade. Os papéis
usam o mesmo modelo base e podem compartilhar erros. No PR #3, a dupla empatou com
o único na revisão manual dos dois frameworks; no CrewAI também empatou no juiz.
No LangGraph, o ganho do juiz foi de 85% para 90%, enquanto a revisão manual ficou
em 90% nos dois casos. Para demonstrar robustez superior, seria necessário medir
recuperação após falhas de ferramenta, contradições efetivamente corrigidas,
respostas inventadas e consistência em execuções repetidas.

A revisão manual registrada também é uma avaliação posterior do experimento;
ela não deve ser confundida com o agente verificador, que participa da execução.

#### Conclusão condicionada ao objetivo

- **Resposta rápida e menor volume de inferência:** o agente único é a referência
  mais favorável nesta rodada. O CrewAI único atingiu 90% no juiz e 95% na revisão
  manual, com 37 chamadas e 2,32 s de latência média.
- **Etapa explícita de conferência e atenção aos picos observados:** a dupla CrewAI
  é uma alternativa a considerar, pois preservou o acerto e apresentou menores
  picos de CPU e RAM que o único CrewAI. Essa escolha aceita mais tokens, chamadas
  e tempo; não equivale a uma comprovação de confiabilidade superior ou menor
  consumo total.
- **Supervisor + especialistas:** o benchmark ainda não sustenta sua preferência:
  atingiu 60% de acerto no LangGraph e 65% no CrewAI, tanto no juiz quanto na revisão
  manual, com maior latência e mais chamadas que os agentes únicos.

Portanto, o uso de mais de um agente pode ser justificado por requisitos explícitos
de revisão e por prioridades específicas entre as métricas. O resultado observado
mais favorável a essa escolha é a dupla CrewAI: acerto preservado e menores picos
monitorados, em troca de maior esforço de inferência. Os dados atuais não
estabelecem uma arquitetura universalmente superior; uma rodada por sistema não
permite garantir que esses resultados se repitam em outros ambientes ou tarefas.
Trajetória, por sua vez, verifica a presença da ferramenta esperada e não garante
argumentos, sequência ou resposta corretos.

---

## 🎥 Vídeo de apresentação

- **Link do vídeo (15–20 min):** [Vídeo da apresentação do projeto](https://drive.google.com/file/d/14WmkWfWxnFDi1Gu0VUr1Zq6aHazY8FdZ/view?usp=sharing)
- **Slides da apresentação:** [Abrir apresentação em PDF](./Apresenta%C3%A7%C3%A3o.pdf).

> O PDF anexado apresenta os resultados da execução anterior (`312eec3`), incluindo
> concordância de 90%. Os resultados do PR #3 resumidos acima têm concordância de
> 97,5%; a apresentação ainda não foi atualizada para essa execução.

---

## 🧪 Testes

Com as dependências instaladas e o arquivo de dados disponível:

```bash
python -m pytest -q
```

Os testes de métricas usam modelos falsos, sem necessidade de iniciar o Ollama,
e `tests/test_mcp_server.py` valida diretamente o servidor FastMCP via `stdio`
sem LLM (10 ferramentas, tratamento de erros, resource `eleicao-RN://schema` e
prompt `recomendar_analise`). As quatro ferramentas novas são cobertas por
`tests/test_novas_ferramentas.py`, e a gravação das trilhas por
`tests/test_trace.py`. A evidência completa da validação sem LLM está
registrada em [`docs/validacao_mcp.md`](./docs/validacao_mcp.md).
A avaliação do notebook e os benchmarks com o modelo real requerem o Ollama e o
CSV BUWeb.

---

## 🛡️ Fonte dos dados

O arquivo do projeto é baseado nos Boletins de Urna disponibilizados pelo TSE.
Consulte o [Portal de Dados Abertos do TSE](https://dadosabertos.tse.jus.br/)
para informações sobre os dados eleitorais e suas atualizações.

---

## ⚠️ Solução de problemas

### Servidor MCP

Se aparecer `McpError: Connection closed`, verifique primeiro se o servidor
FastMCP isolado foi instalado:

```powershell
python -m pip install --target servidor_libs -r requirements-servidor.txt
& ".\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'servidor_libs'); import fastmcp; print(fastmcp.__version__)"
```

Confirme também que o Ollama está ativo:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

Depois execute novamente:

```powershell
eleicao-ma --framework langgraph --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
```

### CrewAI: prompt de compartilhamento de traces

Se o CrewAI pedir `Share this execution trace with CrewAI?`, esta versão já
desativa `tracing` e `share_crew` ao construir todas as crews. Isso evita
prompts interativos e garante execução não interativa em servidores e terminal.

Um teste local já validado com o Agente Único foi concluído em cerca de
97 segundos com `qwen3:8b`:

```powershell
eleicao-ma --framework crewai --architecture unico --pergunta "Me dá os detalhes da seção 505 da zona 3."
```

Se o teste anterior tiver sido iniciado por uma versão sem essa correção,
reinicie o terminal ou execute a instalação novamente em modo editável:

```powershell
python -m pip install -e .
```
