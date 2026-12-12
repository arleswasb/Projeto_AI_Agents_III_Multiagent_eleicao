"""Gera os gráficos consolidados do benchmark BUWeb a partir de results/resultados_execucoes.csv."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_buweb")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from eleicao_ma.evaluate import resumo_metricas_por_sistema

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "results" / "resultados_execucoes.csv"
IMG_DIR = ROOT / "docs" / "images"
RES_DIR = ROOT / "results"

LABELS_SISTEMA = {
    "langgraph_unico": "LG · Agente Único",
    "langgraph_gerador_verificador": "LG · Gerador+Verif.",
    "langgraph_supervisor": "LG · Supervisor",
    "crewai_unico": "CrewAI · Agente Único",
    "crewai_gerador_verificador": "CrewAI · Gerador+Verif.",
    "crewai_supervisor": "CrewAI · Supervisor",
}

CORES_FW = {"LangGraph": "#2563EB", "CrewAI": "#F59E0B"}
MARCADORES_ARQ = {
    "agente único": "o",
    "gerador + verificador": "s",
    "supervisor": "^",
}


def salvar(fig, nome: str):
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    RES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG_DIR / nome, dpi=160, bbox_inches="tight")
    fig.savefig(RES_DIR / nome, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✅ {IMG_DIR / nome}")


def main():
    df = pd.read_csv(CSV_PATH)
    resumo = resumo_metricas_por_sistema(df)
    resumo["acerto_pct"] = resumo["taxa_acerto_juiz"] * 100
    resumo["traj_pct"] = resumo["taxa_trajetoria_ok"] * 100
    resumo["label"] = resumo["sistema"].map(LABELS_SISTEMA).fillna(resumo["sistema"])

    sns.set_theme(style="whitegrid", context="notebook")

    # ── 1. Gráfico obrigatório: Acerto versus Custo (Chamadas e Tokens) ──────
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.8), sharey=True)

    offsets_calls = {
        "langgraph_unico": (-10, -34),
        "langgraph_gerador_verificador": (14, 4),
        "langgraph_supervisor": (-95, 14),
        "crewai_unico": (10, 6),
        "crewai_gerador_verificador": (10, -24),
        "crewai_supervisor": (10, 10),
    }
    offsets_tok = {
        "langgraph_unico": (-10, -34),
        "langgraph_gerador_verificador": (-110, 12),
        "langgraph_supervisor": (-45, -34),
        "crewai_unico": (10, 6),
        "crewai_gerador_verificador": (-125, -24),
        "crewai_supervisor": (-95, 16),
    }

    for ax, col_x, xlabel, offsets in (
        (
            axes[0],
            "chamadas_modelo_total",
            "Total de Chamadas ao Modelo (20 perguntas)",
            offsets_calls,
        ),
        (
            axes[1],
            "tokens_total",
            "Total de Tokens Consumidos (entrada + saída)",
            offsets_tok,
        ),
    ):
        for _, row in resumo.iterrows():
            ax.scatter(
                row[col_x],
                row["acerto_pct"],
                s=max(140, row["latencia_total_s"] * 2.2),
                color=CORES_FW[row["framework"]],
                marker=MARCADORES_ARQ[row["arquitetura"]],
                edgecolors="black",
                linewidth=1.2,
                alpha=0.88,
                zorder=4,
            )
            dx, dy = offsets.get(row["sistema"], (8, 6))
            ax.annotate(
                f"{row['label']}\n({row['acerto_pct']:.0f}%, {row['latencia_total_s']:.0f}s)",
                (row[col_x], row["acerto_pct"]),
                textcoords="offset points",
                xytext=(dx, dy),
                fontsize=8.5,
                fontweight="bold",
                color="#1E293B",
            )
        ax.set_xlabel(xlabel, fontsize=11, fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.set_ylim(50, 102)

    axes[0].set_ylabel("Taxa de Acerto do Juiz LLM (%)", fontsize=11, fontweight="bold")
    axes[0].set_xlim(20, 155)
    axes[1].set_xlim(30000, 108000)

    # Legenda limpa de framework e arquitetura
    handles = [
        plt.Line2D([0], [0], marker="o", color="w", label="LangGraph", markerfacecolor="#2563EB", markersize=10, markeredgecolor="black"),
        plt.Line2D([0], [0], marker="o", color="w", label="CrewAI", markerfacecolor="#F59E0B", markersize=10, markeredgecolor="black"),
        plt.Line2D([0], [0], marker="o", color="w", label="Agente Único", markerfacecolor="#94A3B8", markersize=9, markeredgecolor="black"),
        plt.Line2D([0], [0], marker="s", color="w", label="Gerador + Verificador", markerfacecolor="#94A3B8", markersize=9, markeredgecolor="black"),
        plt.Line2D([0], [0], marker="^", color="w", label="Supervisor + Especialistas", markerfacecolor="#94A3B8", markersize=10, markeredgecolor="black"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=True, bbox_to_anchor=(0.5, -0.04))
    fig.suptitle(
        "Fronteira Acerto vs. Custo — 6 Sistemas (qwen3:8b local · tamanho = tempo total)",
        fontsize=13,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    salvar(fig, "acerto_vs_custo.png")

    # ── 2. Taxa de Acerto (Juiz vs. Manual) e Trajetória ─────────────────────
    manual_path = RES_DIR / "verificacao_manual.csv"
    manual_pct = None
    if manual_path.is_file():
        df_man = pd.read_csv(manual_path, keep_default_na=False)
        if (df_man["veredito_manual"].astype(str).str.strip() != "").all():
            df_man["m_ok"] = df_man["veredito_manual"].astype(str).str.lower() == "true"
            m_agg = df_man.groupby("sistema", sort=False)["m_ok"].mean() * 100
            manual_pct = resumo["sistema"].map(m_agg)

    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    x = np.arange(len(resumo))
    if manual_pct is not None:
        w = 0.26
        bars_list = [
            ax.bar(x - w, resumo["acerto_pct"], width=w, label="Acerto (Juiz LLM)", color="#2563EB", edgecolor="black"),
            ax.bar(x, manual_pct, width=w, label="Acerto (Verificação Manual)", color="#7C3AED", edgecolor="black"),
            ax.bar(x + w, resumo["traj_pct"], width=w, label="Trajetória Correta", color="#10B981", edgecolor="black"),
        ]
    else:
        w = 0.36
        bars_list = [
            ax.bar(x - w / 2, resumo["acerto_pct"], width=w, label="Taxa de Acerto (Juiz LLM)", color="#2563EB", edgecolor="black"),
            ax.bar(x + w / 2, resumo["traj_pct"], width=w, label="Trajetória Correta (Ferramenta Esperada)", color="#10B981", edgecolor="black"),
        ]

    for bars in bars_list:
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.0f}%",
                (bar.get_x() + bar.get_width() / 2, h),
                ha="center",
                va="bottom",
                xytext=(0, 3),
                textcoords="offset points",
                fontsize=8.5,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(resumo["label"], rotation=15, ha="right", fontsize=10)
    ax.set_ylabel("Percentual (%)", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 112)
    ax.set_title("Acerto (Juiz LLM vs. Verificação Manual) e Trajetória por Sistema (20 perguntas)", fontsize=12.5, fontweight="bold", pad=28)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.09), ncol=3, frameon=True)
    fig.tight_layout()
    salvar(fig, "acerto_e_trajetoria.png")

    # ── 3. Latência por pergunta: Média, Mediana e Percentil 95 ──────────────
    fig, ax = plt.subplots(figsize=(11, 5.5))
    x = np.arange(len(resumo))
    w = 0.26
    bars_med = ax.bar(x - w, resumo["latencia_media_s"], width=w, label="Média (s)", color="#3B82F6", edgecolor="black")
    bars_p50 = ax.bar(x, resumo["latencia_mediana_s"], width=w, label="Mediana (s)", color="#6366F1", edgecolor="black")
    bars_p95 = ax.bar(x + w, resumo["latencia_p95_s"], width=w, label="Percentil 95 (s)", color="#EF4444", edgecolor="black")

    for bars in (bars_med, bars_p50, bars_p95):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}s",
                (bar.get_x() + bar.get_width() / 2, h),
                ha="center",
                va="bottom",
                xytext=(0, 3),
                textcoords="offset points",
                fontsize=8,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(resumo["label"], rotation=15, ha="right", fontsize=10)
    ax.set_ylabel("Tempo por pergunta (segundos)", fontsize=11, fontweight="bold")
    ax.set_ylim(0, resumo["latencia_p95_s"].max() * 1.18)
    ax.set_title("Latência por Pergunta: Média, Mediana e Percentil 95 (RTX 5060 · qwen3:8b)", fontsize=13, fontweight="bold", pad=12)
    ax.legend(loc="upper right", frameon=True)
    fig.tight_layout()
    salvar(fig, "latencia_metricas.png")

    # ── 4. Heatmap de acertos/erros por pergunta × sistema ───────────────────
    ordem_sistemas = list(LABELS_SISTEMA.keys())
    piv = df.pivot(index="pergunta_id", columns="sistema", values="veredito_juiz").astype(int)[ordem_sistemas]
    cats = df.drop_duplicates("pergunta_id").set_index("pergunta_id")["categoria"]
    piv.index = [f"{qid} ({cats[qid]})" for qid in piv.index]
    piv.columns = [LABELS_SISTEMA[c] for c in piv.columns]

    fig, ax = plt.subplots(figsize=(10.5, 8.2))
    sns.heatmap(
        piv,
        annot=True,
        fmt="d",
        cmap=sns.color_palette(["#FCA5A5", "#86EFAC"]),
        cbar=False,
        linewidths=0.8,
        linecolor="white",
        ax=ax,
    )
    ax.set_title("Mapa de Acertos (1) e Erros (0) por Pergunta × Sistema (Veredito Juiz LLM)", fontsize=12.5, fontweight="bold", pad=12)
    ax.set_xlabel("")
    ax.set_ylabel("")
    plt.xticks(rotation=20, ha="right")
    fig.tight_layout()
    salvar(fig, "matriz_erros_perguntas.png")


if __name__ == "__main__":
    main()
