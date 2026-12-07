"""Soma o uso de tokens, mensagens e ferramentas de uma sessão do Claude Code.

O Claude Code grava cada sessão em ~/.claude/projects/<pasta-do-projeto>/<id>.jsonl e os
subagentes em <id>/subagents/*.jsonl. Cada resposta do modelo traz um campo `usage`.

Uso (a partir da raiz do repositório):
    python scripts/uso_claude_code.py                # sessão maior deste projeto
    python scripts/uso_claude_code.py --todas        # soma todas as sessões do projeto
    python scripts/uso_claude_code.py --sessao <id>  # uma sessão específica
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
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        try:
            registro = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if registro.get("timestamp"):
            instantes.append(registro["timestamp"])
        mensagem = registro.get("message") or {}
        conteudo = mensagem.get("content")
        if registro.get("type") == "assistant":
            # A mesma resposta aparece em várias linhas: conta-se cada message.id uma vez só.
            if mensagem.get("id"):
                respostas[mensagem["id"]] = (mensagem.get("usage") or {}, mensagem.get("model") or "?")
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
        "por_modelo": por_modelo,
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
    return "\n".join(linhas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projeto", type=Path, default=Path.cwd(), help="Raiz do repositório (padrão: pasta atual)")
    parser.add_argument("--sessao", help="Id da sessão (nome do arquivo .jsonl sem a extensão)")
    parser.add_argument("--todas", action="store_true", help="Soma todas as sessões do projeto")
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


if __name__ == "__main__":
    main()
