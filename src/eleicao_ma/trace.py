"""Gravador de trilha: a sequência de eventos de uma execução, para o replay da Arena.

Usa ContextVar, como as métricas de utils.py: cada execução assíncrona tem a sua
trilha. Sem gravador ativo, todas as funções são no-op.
"""
from __future__ import annotations

import json
import time
from contextvars import ContextVar

from langchain_core.messages import AIMessage, ToolMessage

LIMITE_SAIDA = 2000
AGENTE_PADRAO = "assistente"

_TRILHA: ContextVar[dict | None] = ContextVar("trilha_execucao", default=None)
_AGENTE: ContextVar[str | None] = ContextVar("agente_atual", default=None)


def iniciar_trilha():
    """Inicia a trilha da execução atual. Devolve (estado, token)."""
    estado = {
        "t0": time.perf_counter(),
        "ultimo": 0.0,
        "eventos": [],
        "vistos": set(),
    }
    return estado, _TRILHA.set(estado)


def finalizar_trilha(token):
    """Restaura o ContextVar da trilha."""
    _TRILHA.reset(token)


def definir_agente(nome: str):
    """Marca quem age a partir daqui. Cada nó de grafo chama isto ao começar."""
    _AGENTE.set(nome)


def _texto(valor, limite: int = LIMITE_SAIDA):
    if valor is None:
        return None
    if not isinstance(valor, str):
        try:
            valor = json.dumps(valor, ensure_ascii=False)
        except (TypeError, ValueError):
            return "<não serializável>"
    if len(valor) > limite:
        return valor[:limite] + f"… [truncado: {len(valor)} caracteres]"
    return valor


def _json_seguro(valor):
    if valor is None:
        return None
    try:
        return json.loads(json.dumps(valor, ensure_ascii=False))
    except (TypeError, ValueError):
        return {"valor": "<não serializável>"}


def _montar(t, dur, tipo, agente, nome, entrada, saida, pedidos, tokens_in, tokens_out):
    return {
        "t": round(float(t), 3),
        "dur": round(max(float(dur), 0.0), 3),
        "tipo": tipo,
        "agente": agente,
        "nome": nome or "",
        "entrada": _json_seguro(entrada),
        "saida": _texto(saida),
        "pedidos": _json_seguro(pedidos),
        "tokens_in": int(tokens_in or 0),
        "tokens_out": int(tokens_out or 0),
    }


def evento(
    tipo: str,
    nome: str = "",
    *,
    entrada=None,
    saida=None,
    pedidos=None,
    tokens_in: int = 0,
    tokens_out: int = 0,
    dur: float | None = None,
):
    """Acrescenta um evento. `dur` omitido = tempo desde o evento anterior."""
    estado = _TRILHA.get()
    if estado is None:
        return
    t = time.perf_counter() - estado["t0"]
    if dur is None:
        dur = t - estado["ultimo"]
    estado["ultimo"] = t
    estado["eventos"].append(
        _montar(
            t, dur, tipo, _AGENTE.get() or AGENTE_PADRAO, nome,
            entrada, saida, pedidos, tokens_in, tokens_out,
        )
    )


def evento_modelo(resposta, tokens_in: int = 0, tokens_out: int = 0):
    """Evento de chamada ao modelo: texto devolvido e ferramentas pedidas."""
    if _TRILHA.get() is None:
        return
    pedidos = [
        {"nome": c["name"], "args": c["args"]}
        for c in (getattr(resposta, "tool_calls", None) or [])
    ]
    conteudo = getattr(resposta, "content", None)
    if conteudo is None and resposta is not None:
        dump = getattr(resposta, "model_dump", None)
        conteudo = dump() if callable(dump) else str(resposta)
    evento(
        "modelo",
        saida=conteudo,
        pedidos=pedidos or None,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


def ferramentas_pendentes(msgs):
    """Registra os resultados de ferramenta ainda não registrados.

    Chamado no início de cada nó de modelo: os ToolMessage novos são do lote que
    acabou de rodar, em paralelo, entre a chamada anterior ao modelo e esta. Todos
    recebem a mesma duração.
    """
    estado = _TRILHA.get()
    if estado is None:
        return
    novas = [
        m
        for m in msgs
        if isinstance(m, ToolMessage) and m.tool_call_id not in estado["vistos"]
    ]
    if not novas:
        return
    chamadas = {
        c["id"]: c
        for m in msgs
        if isinstance(m, AIMessage)
        for c in (m.tool_calls or [])
    }
    dur = (time.perf_counter() - estado["t0"]) - estado["ultimo"]
    for m in novas:
        estado["vistos"].add(m.tool_call_id)
        chamada = chamadas.get(m.tool_call_id, {})
        evento(
            "ferramenta",
            chamada.get("name") or getattr(m, "name", None) or "?",
            entrada=chamada.get("args"),
            saida=m.content,
            dur=dur,
        )


def de_passos_crew(passos: list[dict], tools_names: set[str] | None = None) -> list[dict]:
    """Converte os `passos` coletados do event bus do CrewAI no formato da trilha."""
    eventos = []
    ultimo = 0.0
    for p in sorted(passos, key=lambda p: float(p.get("t", 0.0))):
        t = float(p.get("t", 0.0))
        dur = t - ultimo
        ultimo = t
        agente = str(p.get("agente") or "?").strip()
        args = p.get("args")
        tipo = p.get("tipo")
        if tipo == "modelo":
            ev = _montar(
                t, dur, "modelo", agente, "", None, p.get("saida"), None,
                p.get("tokens_entrada", 0), p.get("tokens_saida", 0),
            )
        elif tipo == "delegou":
            destino = args.get("coworker", "?") if isinstance(args, dict) else "?"
            ev = _montar(t, dur, "transicao", agente, str(destino), args, None, None, 0, 0)
        else:
            nome = str(p.get("nome", "?"))
            if tools_names is not None and nome not in tools_names:
                ev = _montar(
                    t, dur, "transicao", agente, "relatorio", args, p.get("saida"),
                    None, 0, 0,
                )
            else:
                ev = _montar(
                    t, dur, "ferramenta", agente, nome, args, p.get("saida"), None, 0, 0
                )
        eventos.append(ev)
    return eventos
