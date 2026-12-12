"""Soma o uso de tokens, mensagens e ferramentas de uma sessão do Claude Code.

O Claude Code grava cada sessão em ~/.claude/projects/<pasta-do-projeto>/<id>.jsonl e os
subagentes em <id>/subagents/*.jsonl. Cada resposta do modelo traz um campo `usage`.

Uso (a partir da raiz do repositório):
    python scripts/uso_claude_code.py                # sessão maior deste projeto
    python scripts/uso_claude_code.py --todas        # soma todas as sessões do projeto
    python scripts/uso_claude_code.py --sessao <id>  # uma sessão específica
    python scripts/uso_claude_code.py --grafico docs/uso-contexto.svg  # também desenha a janela de contexto
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

CAMPOS = {
    "input_tokens": "Entrada nova",
    "output_tokens": "Saída",
    "cache_creation_input_tokens": "Escrita em cache",
    "cache_read_input_tokens": "Leitura de cache",
}


# Preços da API da Anthropic em dólares por milhão de tokens, conferidos em 3 de novembro de 2026.
# Ordem: entrada, saída, leitura de cache, escrita de cache de 5 minutos, escrita de cache de 1 hora.
# Escrita de cache custa 1,25x a entrada (5 min) ou 2x (1 h). Atualize antes de usar em outra data.
# O Haiku 5.5 tem preço maior para prompts acima de 100 mil tokens; aqui vale a faixa menor.
PRECOS = {
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00, 16.00),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00, 8.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50, 4.00),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125, 0.20),
}
PARCELAS = ("entrada", "saida", "leitura", "escrita_5m", "escrita_1h")


def pasta_do_projeto(raiz: Path) -> Path:
    """O Claude Code nomeia a pasta trocando por '-' tudo que não é letra ou número no caminho."""
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(raiz.resolve()))


def analisar(arquivo: Path) -> dict:
    respostas: dict[str, tuple[dict, str]] = {}
    ferramentas: Counter = Counter()
    instantes: list[str] = []
    mensagens_usuario = 0
    contexto: dict[str, tuple[str, int]] = {}  # message.id -> (instante, tokens na janela)
    compactacoes: list[tuple[str, int, int]] = []  # (instante, tokens antes, tokens depois)
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        try:
            registro = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if registro.get("timestamp"):
            instantes.append(registro["timestamp"])
        if registro.get("subtype") == "compact_boundary":
            meta = registro.get("compactMetadata") or {}
            compactacoes.append((registro.get("timestamp"), meta.get("preTokens") or 0, meta.get("postTokens") or 0))
        mensagem = registro.get("message") or {}
        conteudo = mensagem.get("content")
        if registro.get("type") == "assistant":
            # A mesma resposta aparece em várias linhas: conta-se cada message.id uma vez só.
            if mensagem.get("id"):
                uso = mensagem.get("usage") or {}
                respostas[mensagem["id"]] = (uso, mensagem.get("model") or "?")
                # Tudo o que o modelo leu nesta chamada: entrada nova mais o que veio do cache.
                contexto[mensagem["id"]] = (registro.get("timestamp"), sum(
                    uso.get(c) or 0 for c in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))
            for bloco in conteudo or []:
                if isinstance(bloco, dict) and bloco.get("type") == "tool_use":
                    ferramentas[bloco["name"]] += 1
        elif registro.get("type") == "user" and not registro.get("isMeta"):
            # Só o que a pessoa digitou: ignora retornos de ferramenta e avisos do sistema.
            textos = [conteudo] if isinstance(conteudo, str) else [
                b.get("text", "") for b in conteudo or [] if isinstance(b, dict) and b.get("type") == "text"
            ]
            tem_retorno = isinstance(conteudo, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in conteudo
            )
            if not tem_retorno and any(
                t.strip() and not t.lstrip().startswith("<") and "This session is being continued" not in t
                for t in textos
            ):
                mensagens_usuario += 1
    tokens: Counter = Counter()
    modelos: Counter = Counter()
    por_modelo: Counter = Counter()  # (modelo, parcela) -> tokens, para o cálculo de custo
    for uso, modelo in respostas.values():
        modelos[modelo] += 1
        for campo in CAMPOS:
            tokens[campo] += uso.get(campo) or 0
        escrita = uso.get("cache_creation") or {}
        escrita_1h = escrita.get("ephemeral_1h_input_tokens") or 0
        por_modelo[modelo, "entrada"] += uso.get("input_tokens") or 0
        por_modelo[modelo, "saida"] += uso.get("output_tokens") or 0
        por_modelo[modelo, "leitura"] += uso.get("cache_read_input_tokens") or 0
        por_modelo[modelo, "escrita_1h"] += escrita_1h
        # Sem o detalhe por duração, toda a escrita é tratada como de 5 minutos (a mais barata).
        por_modelo[modelo, "escrita_5m"] += (uso.get("cache_creation_input_tokens") or 0) - escrita_1h
    return {
        "respostas": len(respostas), "tokens": tokens, "modelos": modelos, "ferramentas": ferramentas,
        "por_modelo": por_modelo, "contexto": sorted(contexto.values()), "compactacoes": compactacoes,
        "usuario": mensagens_usuario, "inicio": min(instantes, default=None), "fim": max(instantes, default=None),
    }


def somar(partes: list[dict]) -> dict:
    total = {"respostas": 0, "tokens": Counter(), "modelos": Counter(), "ferramentas": Counter(),
             "por_modelo": Counter(), "usuario": 0}
    for p in partes:
        total["respostas"] += p["respostas"]
        total["usuario"] += p["usuario"]
        for chave in ("tokens", "modelos", "ferramentas", "por_modelo"):
            total[chave].update(p[chave])
    return total


def n(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def usd(valor: float) -> str:
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabela_de_custo(por_modelo: Counter) -> list[str]:
    """Custo equivalente na API: tokens de cada parcela vezes o preço do modelo."""
    linhas = [
        "| Modelo | Entrada | Saída | Leitura de cache | Escrita de cache | Total (US$) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    geral, sem_preco = 0.0, []
    for modelo in sorted({m for m, _ in por_modelo}):
        if modelo not in PRECOS:
            sem_preco.append(modelo)
            continue
        custo = {p: por_modelo[modelo, p] * preco / 1e6 for p, preco in zip(PARCELAS, PRECOS[modelo])}
        total = sum(custo.values())
        geral += total
        linhas.append(f"| {modelo} | {usd(custo['entrada'])} | {usd(custo['saida'])} | {usd(custo['leitura'])} "
                      f"| {usd(custo['escrita_5m'] + custo['escrita_1h'])} | {usd(total)} |")
    linhas.append(f"| **Total** | | | | | **{usd(geral)}** |")
    if sem_preco:
        linhas += ["", "Sem preço na tabela do script (fora do total): " + ", ".join(sem_preco)]
    return linhas


def _hora(instante: str) -> datetime:
    return datetime.fromisoformat(instante.replace("Z", "+00:00")).astimezone()


def grafico_svg(pontos: list[tuple[str, int]], compactacoes: list[tuple[str, int, int]]) -> str:
    """Linha do tamanho da janela de contexto a cada resposta, com as compactações marcadas.

    SVG puro, sem dependências. Fundo branco fixo para ler bem em qualquer tema do GitHub.
    """
    L, A, esq, dir_, topo, base = 860, 380, 64, 28, 64, 44
    tempos = [_hora(t) for t, _ in pontos]
    valores = [v for _, v in pontos]
    t0, t1 = tempos[0], tempos[-1]
    dur = max(1.0, (t1 - t0).total_seconds())
    passo = 50_000 if max(valores) <= 400_000 else 100_000
    teto = (max(valores) // passo + 1) * passo
    x = lambda t: esq + (t - t0).total_seconds() / dur * (L - esq - dir_)
    y = lambda v: topo + (1 - v / teto) * (A - topo - base)
    mil = lambda v: f"{round(v / 1000)} mil"

    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L} {A}" font-family="system-ui, -apple-system, Segoe UI, sans-serif" '
         f'role="img" aria-label="Tokens na janela de contexto a cada resposta; pico de {n(max(valores))} tokens e {len(compactacoes)} compactação(ões).">',
         f'<rect width="{L}" height="{A}" fill="#ffffff"/>',
         f'<text x="{esq}" y="26" font-size="16" font-weight="600" fill="#191919">Tokens na janela de contexto a cada resposta</text>',
         f'<text x="{esq}" y="46" font-size="12" fill="#666666">Sessão principal · {t0:%d/%m/%Y} · {len(pontos)} respostas · subagentes têm janelas próprias e não entram aqui</text>']
    for v in range(0, teto + 1, passo):
        p.append(f'<line x1="{esq}" x2="{L - dir_}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{"#c2c2c2" if v == 0 else "#e7e7e7"}"/>')
        p.append(f'<text x="{esq - 8}" y="{y(v) + 4:.1f}" font-size="11" fill="#666666" text-anchor="end">{mil(v) if v else "0"}</text>')
    # Rótulos de hora cheia e de meia hora.
    marca = t0.replace(minute=0 if t0.minute < 30 else 30, second=0, microsecond=0)
    while marca <= t1:
        if marca >= t0:
            p.append(f'<text x="{x(marca):.1f}" y="{A - base + 18}" font-size="11" fill="#666666" text-anchor="middle">{marca:%H:%M}</text>')
        marca = marca.replace(minute=30) if marca.minute == 0 else marca.replace(minute=0, hour=(marca.hour + 1) % 24)
        if marca.hour == 0 and marca.minute == 0:
            break
    for instante, antes, depois in compactacoes:
        cx = x(_hora(instante))
        p.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{topo - 6}" y2="{A - base}" stroke="#666666" stroke-dasharray="4 4"/>')
        p.append(f'<text x="{cx + 6:.1f}" y="{topo + 4}" font-size="11" fill="#191919">compactação {_hora(instante):%H:%M}</text>')
        p.append(f'<text x="{cx + 6:.1f}" y="{topo + 18}" font-size="11" fill="#666666">{mil(antes)} → {mil(depois)} de histórico</text>')
    caminho = " ".join(f"{'M' if i == 0 else 'L'}{x(t):.1f},{y(v):.1f}" for i, (t, v) in enumerate(zip(tempos, valores)))
    p.append(f'<path d="{caminho}" fill="none" stroke="#257de0" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    pico = max(range(len(valores)), key=valores.__getitem__)
    for i, ancora, dx in ((pico, "end", -8), (len(valores) - 1, "end", -8)):
        p.append(f'<circle cx="{x(tempos[i]):.1f}" cy="{y(valores[i]):.1f}" r="4" fill="#257de0" stroke="#ffffff" stroke-width="2"/>')
        p.append(f'<text x="{x(tempos[i]) + dx:.1f}" y="{y(valores[i]) - 8:.1f}" font-size="11" font-weight="600" fill="#191919" text-anchor="{ancora}">'
                 f'{"pico " if i == pico else "fim "}{mil(valores[i])}</text>')
    p.append("</svg>")
    return "\n".join(p)


def relatorio(sessoes: list[Path]) -> str:
    principais = [analisar(s) for s in sessoes]
    arquivos_sub = [a for s in sessoes for a in sorted((s.with_suffix("") / "subagents").glob("*.jsonl"))]
    subs = [analisar(a) for a in arquivos_sub]
    principal, sub = somar(principais), somar(subs)
    geral = somar([principal, sub])
    inicio = min(p["inicio"] for p in principais if p["inicio"])
    fim = max(p["fim"] for p in principais if p["fim"])
    duracao = datetime.fromisoformat(fim.replace("Z", "+00:00")) - datetime.fromisoformat(inicio.replace("Z", "+00:00"))

    linhas = [
        f"Sessões: {len(sessoes)} · de {inicio} a {fim} (UTC) · intervalo de {str(duracao).split('.')[0]}",
        "",
        "| Tokens | Sessão principal | Subagentes | Total |",
        "|---|---:|---:|---:|",
    ]
    for campo, rotulo in CAMPOS.items():
        linhas.append(f"| {rotulo} | {n(principal['tokens'][campo])} | {n(sub['tokens'][campo])} | {n(geral['tokens'][campo])} |")
    linhas.append(f"| **Total** | {n(sum(principal['tokens'].values()))} | {n(sum(sub['tokens'].values()))} | {n(sum(geral['tokens'].values()))} |")
    linhas += [
        "",
        f"- Mensagens digitadas pela pessoa: {principal['usuario']}",
        f"- Respostas de modelo: {geral['respostas']} ({principal['respostas']} na sessão principal, {sub['respostas']} em subagentes)",
        f"- Subagentes: {len(arquivos_sub)}",
        "- Respostas por modelo: " + ", ".join(f"{m} {q}" for m, q in geral["modelos"].most_common()),
        f"- Chamadas de ferramenta: {sum(geral['ferramentas'].values())}",
        "",
        "| Ferramenta | Chamadas |",
        "|---|---:|",
    ]
    linhas += [f"| {nome} | {q} |" for nome, q in geral["ferramentas"].most_common(12)]
    linhas += ["", "Custo equivalente na API (US$):", ""] + tabela_de_custo(geral["por_modelo"])
    janela = [v for p in principais for _, v in p["contexto"]]
    compactacoes = [c for p in principais for c in p["compactacoes"]]
    linhas += ["", f"Janela de contexto da sessão principal: começou em {n(janela[0])} tokens, "
               f"pico de {n(max(janela))}, {len(compactacoes)} compactação(ões)."]
    linhas += [f"- Compactação às {_hora(t):%H:%M}: {n(antes)} → {n(depois)} tokens de histórico" for t, antes, depois in compactacoes]
    return "\n".join(linhas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projeto", type=Path, default=Path.cwd(), help="Raiz do repositório (padrão: pasta atual)")
    parser.add_argument("--sessao", help="Id da sessão (nome do arquivo .jsonl sem a extensão)")
    parser.add_argument("--todas", action="store_true", help="Soma todas as sessões do projeto")
    parser.add_argument("--grafico", type=Path, help="Grava um SVG com a janela de contexto ao longo do tempo")
    args = parser.parse_args()

    pasta = pasta_do_projeto(args.projeto)
    sessoes = sorted(pasta.glob("*.jsonl"))
    if not sessoes:
        raise SystemExit(f"Nenhuma sessão encontrada em {pasta}")
    if args.sessao:
        sessoes = [s for s in sessoes if s.stem == args.sessao] or [pasta / f"{args.sessao}.jsonl"]
    elif not args.todas:
        sessoes = [max(sessoes, key=lambda s: s.stat().st_size)]
    print(relatorio(sessoes))
    if args.grafico:
        # O gráfico é de uma sessão só: com --todas, usa a maior.
        dados = analisar(max(sessoes, key=lambda s: s.stat().st_size))
        args.grafico.write_text(grafico_svg(dados["contexto"], dados["compactacoes"]), encoding="utf-8")


if __name__ == "__main__":
    main()
