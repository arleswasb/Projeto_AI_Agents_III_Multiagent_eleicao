# Dashboard interativo no GitHub Pages — design

Data: 2026-12-07 · Branch: `feat/dashboard-github-pages`

## Objetivo

Publicar em `arleswasb.github.io/Projeto_AI_Agents_III_Multiagent_eleicao` uma
página estática, didática e interativa que conta a história do projeto em três
atos: **os dados** (apuração do 2º turno no RN), **as ferramentas** (MCP) e
**os agentes** (6 sistemas respondendo a mesma pergunta lado a lado).

O projeto também ganha ferramentas novas, perguntas novas e um gravador de
trilha de execução, e é reexecutado para alimentar a página com o que os
agentes de fato fizeram.

## Decisões já tomadas

| Tema | Decisão |
|---|---|
| Peça central | Mapa da apuração + Arena dos Agentes |
| Dados da Arena | Trilhas reais, capturadas numa reexecução do benchmark |
| Ferramentas novas | Entram no servidor MCP; agentes as usam; cerca de 10 perguntas novas |
| Juiz LLM | Etapa separada, executada depois, quando houver `GROQ_API_KEY` |
| Publicação | Repositório atual, pasta `site/`, GitHub Actions → Pages |
| Stack do site | Estático, sem build: HTML + CSS + módulos ES + D3 |

## Fora de escopo

- Agente rodando ao vivo no navegador (WebGPU) ou qualquer backend.
- Alterar os resultados do PR #3 (`results/*.csv` permanecem como estão).
- Atualizar o PDF da apresentação.
- Repetir cada execução várias vezes (continua uma rodada por sistema).

## Componentes

Cada unidade tem uma responsabilidade e uma interface testável.

### 1. Ferramentas (`src/eleicao_ma/tools.py`, `mcp_server.py`)

Novas, todas devolvendo `dict` e `{"error": ...}` em entrada inválida, como as
atuais:

- `resultado_candidatos(cargo, municipio=None, zona=None)` — votos e percentual
  dos votos válidos por candidato, brancos, nulos e vencedor no recorte.
- `ranking_municipios(metrica, cargo=None, candidato=None, ordem="desc", top_n=5)`
  — `metrica` em `comparecimento_pct`, `abstencao_pct`, `sem_biometria_pct`,
  `votos_candidato_pct` (esta exige `cargo` e `candidato`).
- `voto_cruzado(municipio=None, zona=None, top_n=5)` — quantas seções do recorte
  têm vencedores de Presidente e Governador de partidos diferentes, e as de
  maior divergência.
- `secoes_atipicas(criterio, top_n=5)` — `criterio` em `unanimidade` (maior
  percentual de um candidato), `abstencao` (maior taxa) e `encerramento_tardio`
  (maior `DT_ENCERRAMENTO`).

Aprimoradas:

- `search_secoes` ganha `municipio`, `ordenar_por` (`votos`, `abstencoes`,
  `comparecimento`, `sem_biometria`) e `ordem` (`desc`/`asc`). Valores padrão
  preservam o comportamento atual.
- A descrição de `total_por_tipo` passa a dizer que devolve **só o somatório**
  e aponta `search_secoes` para ranking por seção (causa da falha na Q05).

Seções agregadas (`AGREGADA`) são sinalizadas com `aviso` nas ferramentas que
calculam percentuais sobre aptos, como já faz `compare_secoes`.

Os prompts em `prompts.py` e a divisão de ferramentas entre os especialistas do
supervisor são atualizados: `resultado_candidatos` e `ranking_municipios` vão
para o perfil de busca/agregação; `voto_cruzado` e `secoes_atipicas` também.

### 2. Perguntas (`data/perguntas.json`)

As 20 atuais ficam intactas. Entram cerca de 10 (`Q21`–`Q30`) com o mesmo
esquema e um campo novo `"conjunto": "novas"` (as antigas recebem
`"conjunto": "nucleo"`). Cobertura mínima: duas por ferramenta nova, uma para
cada parâmetro novo de `search_secoes`, e uma capciosa (candidato inexistente).
O gabarito (`esperado`, `checar`) é calculado pelas próprias ferramentas e
conferido em teste.

### 3. Gravador de trilha (`src/eleicao_ma/trace.py`)

Um `ContextVar` com a lista de eventos da execução corrente, no mesmo padrão de
`iniciar_metricas`/`finalizar_metricas` em `utils.py`. Evento:

```json
{"t": 1.234, "dur": 0.81, "tipo": "modelo|ferramenta|transicao",
 "agente": "supervisor", "nome": "search_secoes",
 "entrada": {...}, "saida": "...", "tokens_in": 512, "tokens_out": 40}
```

- `t` é o tempo desde o início da execução; `saida` é truncada em 2.000
  caracteres com marcador de truncamento.
- LangGraph: eventos emitidos nos nós dos grafos, onde hoje se chama
  `registrar_chamada_modelo`/`registrar_chamada_ferramenta`.
- CrewAI: eventos emitidos nos mesmos pontos de instrumentação de `crew_arqs.py`.
- Sem gravador ativo as funções são no-op, então os testes atuais não mudam.
- `SistemaAgente.answer` passa a devolver também `trilha` (lista de eventos).

### 4. Avaliação em duas etapas (`src/eleicao_ma/evaluate.py`)

- `--etapa run`: executa os sistemas, grava `resultados_execucoes.csv`,
  `ambiente.json` e uma trilha por execução em
  `<output-dir>/trilhas/<sistema>/<Qxx>.json`. Aplica a **checagem automática**
  (`checar`/`proibido`) e grava `veredito_auto`. Não precisa de Groq.
- `--etapa judge`: lê as respostas salvas, chama o juiz e preenche
  `veredito_juiz`, `justificativa_juiz`, `consultas_juiz_mcp`. Pode ser
  executada dias depois.
- `--etapa all` (padrão): comportamento atual.
- Execução retomável: `run` pula pares sistema/pergunta que já têm trilha.

A nova rodada vai para `results/v3/`. O `ambiente.json` registra o hardware
real (Apple M4, 16 GB), portanto latência e picos de recursos **não são
comparáveis** aos do PR #3; a página e o README dizem isso.

### 5. Dados do site (`scripts/build_site_data.py`)

Lê o CSV BUWeb, `results/v3/` e a malha municipal, e escreve `site/data/`:

| Arquivo | Conteúdo |
|---|---|
| `resumo.json` | Totais por cargo e candidato, comparecimento, contagens |
| `municipios.json` | Por município: votos por cargo/candidato, aptos, comparecimento, biometria, voto cruzado, contagem de seções atípicas |
| `apuracao.json` | Série acumulada por município em passos de 5 min de `DT_BU_RECEBIDO` |
| `secoes/<cd_municipio>.json` | Seções do município, carregadas sob demanda |
| `rn.geojson` | Malha municipal do RN simplificada |
| `ferramentas.json` | Nome, descrição, parâmetros e um exemplo real de chamada/retorno |
| `arena.json` | Índice de perguntas e métricas por execução |
| `trilhas/<sistema>/<Qxx>.json` | Cópia das trilhas |

A malha vem da API de malhas do IBGE e é versionada no repositório (o build
não depende de rede). O CSV usa código de município do TSE; o cruzamento com o
IBGE é por nome normalizado (sem acento, maiúsculas), com tabela de exceções
explícita e teste que exige os 167 municípios casados.

As agregações reutilizam as funções de `tools.py` sempre que existirem, para
que o mapa e os agentes nunca divirjam.

### 6. Site (`site/`)

```
site/
├── index.html
├── css/estilo.css
├── js/
│   ├── main.js          # carrega dados, liga as seções
│   ├── estado.js        # estado compartilhado + eventos (seleção, tempo)
│   ├── mapa.js          # mapa, controle de tempo, painel do município
│   ├── ferramentas.js   # cartões das ferramentas
│   ├── arena.js         # raias, grafos, reprodução das trilhas
│   ├── placar.js        # acerto × custo, matriz pergunta × sistema
│   └── vendor/d3.min.js # versionado, sem CDN
└── data/                # gerado pelo script
```

Seções da página, em rolagem única:

1. **Abertura** — placar dos dois cargos e a pergunta-guia.
2. **A noite da apuração** — mapa dos 167 municípios; reproduzir/pausar e
   controle de tempo; placar acumulado. Clique abre zonas e seções do
   município. Alternância de camada: vencedor, margem, voto cruzado, seções
   atípicas, abstenção.
3. **Caixa de ferramentas** — 10 cartões; cada um mostra uma chamada e um
   retorno reais das trilhas.
4. **Arena dos Agentes** — seletor de pergunta; 6 raias (3 arquiteturas × 2
   frameworks). Em cada raia: grafo da arquitetura com o nó ativo aceso, log de
   eventos, contadores de tempo e tokens, resposta final e vereditos (automático
   e, quando existir, do juiz; senão "juiz pendente"). Controles: reproduzir,
   velocidade, passo a passo, "ir ao erro".
5. **Placar geral** — acerto × custo e matriz pergunta × sistema, com filtro
   núcleo/novas. Clicar numa célula abre aquela corrida na Arena.
6. **Método e limites** — uma rodada por sistema, hardware, o que cada veredito
   significa, link para o repositório.

### Princípios de Gestalt e codificação visual

| Princípio | Aplicação |
|---|---|
| Similaridade | Cor = arquitetura; forma do marcador = framework, em toda a página |
| Proximidade | Raias agrupadas por arquitetura; métricas junto ao que medem |
| Região comum | Cada execução vive dentro de um cartão/raia delimitado |
| Figura-fundo | Município ou raia em foco em destaque; o resto esmaece |
| Destino comum | Elementos da mesma corrida avançam juntos na reprodução |
| Continuidade | Trilha desenhada como linha contínua entre os nós do grafo |
| Ponto focal | Um único destaque por seção (placar, nó ativo, célula de erro) |

As cores dos candidatos formam um conjunto separado, nunca reutilizado para
arquiteturas. Acerto/erro usa ícone além de cor. Contraste AA, navegação por
teclado nos controles, `prefers-reduced-motion` desliga as animações, layout
responsivo até 375 px (a Arena empilha as raias).

### 7. Publicação (`.github/workflows/pages.yml`)

Em push na `main` que toque `site/`: publica a pasta `site/` com
`actions/upload-pages-artifact` + `actions/deploy-pages`. `site/data/` é
versionado; o workflow não roda Python. Pré-requisito manual, uma vez: o
administrador ativa Pages com origem "GitHub Actions".

## Tratamento de erros

- Ferramentas: entrada inválida ou recorte vazio → `{"error": ...}`.
- Gravador: falha ao serializar um evento registra `saida: "<não serializável>"`
  e não interrompe a execução.
- `run`: exceção num sistema grava a linha com `erro` e segue para a próxima.
- Site: falha ao carregar um JSON mostra mensagem na seção afetada; as demais
  continuam funcionando. Execução sem veredito do juiz mostra "juiz pendente".

## Testes

- `tests/test_arqs.py`: ferramentas novas e parâmetros novos, incluindo erros,
  seções agregadas e invariantes (soma dos candidatos + brancos + nulos =
  comparecimento por cargo, no agregado).
- `tests/test_mcp_server.py`: 10 ferramentas expostas via stdio.
- `tests/test_trace.py`: eventos ordenados, truncamento, no-op sem gravador,
  isolamento entre execuções concorrentes (modelos falsos).
- `tests/test_judge_and_eval.py`: etapas `run`/`judge`, retomada, checagem
  automática, gabarito das perguntas novas.
- `tests/test_site_data.py`: esquema dos JSONs, 167 municípios casados com a
  malha, totais de `resumo.json` iguais aos das ferramentas.
- Página: conferida no navegador (desktop e 375 px), console sem erros, antes
  de qualquer publicação.

## Riscos

- **Mais ferramentas podem reduzir o acerto do `qwen3:8b`** nas 20 perguntas
  do núcleo. Reportado como resultado; os números do PR #3 ficam como
  referência histórica, não como comparação direta.
- **Tempo de execução**: cerca de 180 execuções num M4 de 16 GB, estimadas em
  1–2 h; por isso a etapa `run` é retomável.
- **Instrumentação do CrewAI** pode expor menos detalhe por passo que a do
  LangGraph. A Arena mostra o que houver e não inventa eventos.
- **Cruzamento TSE × IBGE** por nome: coberto por teste e tabela de exceções.

## Ordem de implementação

1. Ferramentas novas e aprimoradas + testes.
2. Perguntas novas + gabarito.
3. Gravador de trilha + etapas `run`/`judge`.
4. Reexecução (`run`) em `results/v3/`.
5. `build_site_data.py` + malha.
6. Site: mapa → ferramentas → arena → placar.
7. Workflow do Pages, README.
8. Etapa `judge` quando a chave do Groq estiver disponível.
