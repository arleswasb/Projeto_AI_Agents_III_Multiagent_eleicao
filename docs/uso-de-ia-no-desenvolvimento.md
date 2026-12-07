# Uso de IA no desenvolvimento

Registro de quanto o assistente de programação (Claude Code) consumiu para desenvolver a
branch `feat/dashboard-github-pages`: ferramentas novas, gravador de trilhas, etapas do
avaliador e a página em `site/`. O objetivo é que cada grupo mantenha um registro parecido
do próprio trabalho e o apresente junto com os resultados.

## Como reproduzir

Os números abaixo saem de um script, não de estimativa:

```bash
python scripts/uso_claude_code.py
```

O Claude Code grava cada sessão em `~/.claude/projects/<pasta-do-projeto>/<id>.jsonl` e os
subagentes em `<id>/subagents/`. Cada resposta do modelo traz um campo `usage` com quatro
tipos de token. O script conta cada resposta uma vez só (a mesma resposta aparece em várias
linhas do arquivo) e soma sessão principal e subagentes. Use `--todas` para somar todas as
sessões do projeto.

## Levantamento desta branch (7 de dezembro de 2026)

Retrato tirado perto do fim da sessão; rodar o script de novo dá o valor atualizado.

Sessões: 1 · de 2026-12-07T14:12:35.617Z a 2026-12-07T16:54:18.251Z (UTC) · intervalo de 2:41:42

| Tokens | Sessão principal | Subagentes | Total |
|---|---:|---:|---:|
| Entrada nova | 322 | 174 | 496 |
| Saída | 248.235 | 85.066 | 333.301 |
| Escrita em cache | 687.689 | 720.918 | 1.408.607 |
| Leitura de cache | 29.725.306 | 5.331.800 | 35.057.106 |
| **Total** | 30.661.552 | 6.137.958 | 36.799.510 |

- Mensagens digitadas pela pessoa: 16
- Respostas de modelo: 216 (129 na sessão principal, 87 em subagentes)
- Subagentes: 14
- Respostas por modelo: claude-fable-5-2 129, claude-sonnet-5-5 63, claude-haiku-5-5 24
- Chamadas de ferramenta: 266

| Ferramenta | Chamadas |
|---|---:|
| Bash | 132 |
| mcp__ccd_turn__update_plan | 29 |
| Read | 23 |
| mcp__Claude_Browser__browser_batch | 15 |
| Agent | 14 |
| SubagentHandback | 14 |
| Write | 13 |
| mcp__ccd_turn__wrap_up | 12 |
| AskUserQuestion | 5 |
| Skill | 4 |
| mcp__Claude_Browser__preview_start | 2 |
| mcp__Claude_Browser__preview_list | 1 |

## Como ler estes números

- **Leitura de cache é 95% do total.** A cada chamada, a conversa inteira é relida, mas a
  preço bem menor que entrada nova. O total bruto exagera o custo; o que mais pesa é saída
  e escrita em cache.
- **Subagentes custam à parte.** Os 14 subagentes (6 implementadores, 6 revisores, 1 de
  correção e 1 de re-revisão) usaram modelos menores e somam cerca de um sexto dos tokens.
- **Custo em dinheiro não está calculado.** Depende da tabela de preços de cada modelo na
  data do uso: multiplique cada linha da tabela de tokens pelo preço correspondente.
- **O intervalo é tempo de relógio**, incluindo esperas (por exemplo, o ensaio do benchmark
  rodando), não tempo de trabalho do modelo.

## O que foi entregue com esse uso

- 13 commits, 307 arquivos alterados e 10.672 linhas inseridas (a maior parte são dados
  gerados e trilhas de execução).
- Cerca de 1.530 linhas de página (HTML, CSS, JavaScript) e 526 no gerador de dados e no
  gravador de trilhas, além de quatro ferramentas novas, 12 perguntas novas e os testes.
- 76 testes passando.

## O modelo local, para comparação

O ensaio do benchmark com `qwen3:8b` (64 execuções dos dois sistemas de agente único)
consumiu 237.432 tokens de entrada e 8.984 de saída, em 130 chamadas ao modelo e 60 a
ferramentas, somando 11,4 minutos de inferência. Esses números estão em
`results/v3/resultados_execucoes.csv`, uma linha por execução.

## Sugestão de registro para os grupos

Para cada entrega, anote: data, o que foi pedido ao assistente, tokens por tipo, número de
mensagens e de subagentes, modelos usados, e o que foi aceito, corrigido ou descartado do
que o assistente produziu.
