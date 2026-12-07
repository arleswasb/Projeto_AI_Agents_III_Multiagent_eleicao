# Uso de IA no desenvolvimento

Registro de quanto o assistente de programação (Claude Code) consumiu para desenvolver a
branch `feat/dashboard-github-pages`: ferramentas novas, gravador de trilhas, etapas do
avaliador e a página em `site/`. O objetivo é que cada grupo mantenha um registro parecido
do próprio trabalho e o apresente junto com os resultados.

## Como reproduzir

Os números abaixo saem de um script, não de estimativa:

```bash
python scripts/uso_claude_code.py --grafico docs/uso-contexto.svg
```

O Claude Code grava cada sessão em `~/.claude/projects/<pasta-do-projeto>/<id>.jsonl` e os
subagentes em `<id>/subagents/`. Cada resposta do modelo traz um campo `usage` com quatro
tipos de token. O script conta cada resposta uma vez só (a mesma resposta aparece em várias
linhas do arquivo) e soma sessão principal e subagentes. Use `--todas` para somar todas as
sessões do projeto.

## Levantamento desta branch (7 de dezembro de 2026)

Retrato tirado perto do fim da sessão; rodar o script de novo dá o valor atualizado.

Sessões: 1 · de 2026-12-07T14:12:35.617Z a 2026-12-07T16:58:43.907Z (UTC) · intervalo de 2:46:08

| Tokens | Sessão principal | Subagentes | Total |
|---|---:|---:|---:|
| Entrada nova | 366 | 174 | 540 |
| Saída | 263.374 | 85.066 | 348.440 |
| Escrita em cache | 761.264 | 720.918 | 1.482.182 |
| Leitura de cache | 35.437.869 | 5.331.800 | 40.769.669 |
| **Total** | 36.462.873 | 6.137.958 | 42.600.831 |

- Mensagens digitadas pela pessoa: 20
- Respostas de modelo: 234 (147 na sessão principal, 87 em subagentes)
- Subagentes: 14
- Respostas por modelo: claude-fable-5-2 147, claude-sonnet-5-5 63, claude-haiku-5-5 24
- Chamadas de ferramenta: 286

| Ferramenta | Chamadas |
|---|---:|
| Bash | 139 |
| mcp__ccd_turn__update_plan | 34 |
| Read | 24 |
| mcp__ccd_turn__wrap_up | 16 |
| mcp__Claude_Browser__browser_batch | 15 |
| Agent | 14 |
| SubagentHandback | 14 |
| Write | 13 |
| Skill | 5 |
| AskUserQuestion | 5 |
| mcp__Claude_Browser__preview_start | 2 |
| mcp__Claude_Browser__preview_list | 1 |

Custo equivalente na API (US$):

| Modelo | Entrada | Saída | Leitura de cache | Escrita de cache | Total (US$) |
|---|---:|---:|---:|---:|---:|
| claude-fable-5-2 | 0,00 | 10,53 | 7,09 | 12,18 | 29,81 |
| claude-haiku-5-5 | 0,00 | 0,01 | 0,02 | 0,02 | 0,04 |
| claude-sonnet-5-5 | 0,00 | 0,62 | 0,38 | 1,47 | 2,48 |
| **Total** | | | | | **32,33** |

Janela de contexto da sessão principal: começou em 93.655 tokens, pico de 365.520, 1 compactação(ões).
- Compactação às 12:05: 386.803 → 42.210 tokens de histórico

## A janela de contexto ao longo da sessão

![Tokens na janela de contexto a cada resposta, com uma compactação às 12:05](uso-contexto.svg)

O gráfico sai do mesmo script, com `--grafico docs/uso-contexto.svg`. Cada ponto é uma
resposta do modelo; a altura é tudo o que ele leu naquela chamada.

- **A sessão já começa em 94 mil tokens.** Instruções do sistema, definições de ferramentas
  e habilidades instaladas ocupam a janela antes de qualquer trabalho.
- **Houve uma compactação automática.** Perto do limite, a conversa foi trocada por um
  resumo. O histórico caiu de 387 mil para 42 mil tokens; a resposta seguinte já tinha
  121 mil, porque instruções, ferramentas e habilidades são recarregadas.
- **Compactar custa qualidade, não só tokens.** Depois dela o modelo trabalha a partir do
  resumo, não da conversa original, e pode precisar reler arquivos para recuperar detalhes.
- **Os degraus são leituras grandes.** Arquivos longos, saídas de comando extensas e
  documentação carregada de uma vez aparecem como saltos na linha.
- **Trechos planos são tempo sem respostas**, não trabalho: a pessoa estava ausente ou um
  processo rodava em segundo plano.

## Como ler estes números

- **Leitura de cache é 95% do total.** A cada chamada, a conversa inteira é relida, mas a
  preço bem menor que entrada nova. O total bruto exagera o custo; o que mais pesa é saída
  e escrita em cache.
- **Subagentes custam à parte.** Os 14 subagentes (6 implementadores, 6 revisores, 1 de
  correção e 1 de re-revisão) usaram modelos menores e somam cerca de um sexto dos tokens.
- **O custo é o equivalente na API, não a fatura.** O script multiplica os tokens de cada
  modelo pelos preços da API da Anthropic conferidos em 3 de novembro de 2026 (tabela `PRECOS`
  no script). Quem usa o Claude Code por assinatura não paga por token; o valor serve para
  comparar entregas e modelos. Atualize os preços antes de usar o script em outra data.
- **Escrita de cache pesa tanto quanto a saída.** Na sessão principal a escrita foi feita com
  duração de 1 hora, que custa o dobro do preço de entrada; nos subagentes, com 5 minutos
  (1,25 vez). A leitura de cache, apesar de ser 95% dos tokens, é cerca de um quinto do custo.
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
mensagens e de subagentes, modelos usados, custo equivalente, número de compactações da
janela de contexto, e o que foi aceito, corrigido ou descartado do
que o assistente produziu.
