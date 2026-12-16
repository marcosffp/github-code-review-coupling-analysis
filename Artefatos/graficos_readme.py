"""Gera os gráficos do README a partir de `analise/*.csv` (consolidação de 03/11/2026).

Uso (dentro de Codigo/ ou de qualquer pasta com matplotlib e pandas):

    REVARQ_ANALISE=/caminho/para/analise uv run --with matplotlib --with pandas \
        python ../Artefatos/graficos_readme.py

Saída: Documentacao/image/graficos/*.png
O funil (figura 1) usa os totais da Tabela 1 do artigo e de Artefatos/funil_revarq.html.
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

RAIZ = Path(__file__).resolve().parent.parent
ANALISE = Path(os.environ.get("REVARQ_ANALISE", "/Users/marcos/revarq_consolidacao_f/analise"))
SAIDA = RAIZ / "Documentacao" / "image" / "graficos"
SAIDA.mkdir(parents=True, exist_ok=True)

AZUL, AZUL_ESC, CINZA, LARANJA, TEXTO = "#1565C0", "#0D47A1", "#9AA5B1", "#E65100", "#1F2933"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.edgecolor": "#52606D",
        "axes.labelcolor": TEXTO,
        "text.color": TEXTO,
        "xtick.color": TEXTO,
        "ytick.color": TEXTO,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def br(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def salvar(fig: plt.Figure, nome: str) -> None:
    fig.savefig(SAIDA / nome, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("ok", SAIDA / nome)


# 1. Funil de seleção e motivos de reprovação ---------------------------------
def funil() -> None:
    etapas = [
        ("Candidatos listados", 161_531),
        ("Avaliados até fechar 1.000", 84_256),
        ("Aprovados nos critérios gerais", 11_975),
        ("Elegíveis à RQ4 (estudo)", 1_000),
    ]
    motivos = [
        ("PRs integrados insuficientes", 43_533),
        ("Idade mínima", 26_624),
        ("Autores humanos insuficientes", 1_940),
        ("Qualidade dos dados de PR", 45),
        ("Duplicado ou indisponível", 37),
        ("Linguagem", 34),
    ]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw={"width_ratios": [1.15, 1]})
    nomes = [e[0] for e in etapas][::-1]
    vals = [e[1] for e in etapas][::-1]
    a.barh(nomes, vals, color=[AZUL_ESC, AZUL, "#5B9BD5", CINZA], height=0.62)
    for i, v in enumerate(vals):
        a.text(v + 2500, i, br(v), va="center", fontweight="bold")
    a.set_xlim(0, 190_000)
    a.set_xticks([0, 50_000, 100_000, 150_000])
    a.set_xlabel("Repositórios")
    a.set_title("Funil de seleção", loc="left", fontweight="bold")
    a.xaxis.set_major_formatter(lambda x, _: br(x))

    nm = [m[0] for m in motivos][::-1]
    vm = [m[1] for m in motivos][::-1]
    b.barh(nm, vm, color=AZUL, height=0.62)
    for i, v in enumerate(vm):
        b.text(v + 700, i, br(v), va="center")
    b.set_xlim(0, 52_000)
    b.set_xticks([0, 20_000, 40_000])
    b.set_xlabel("Repositórios reprovados (n = 72.213)")
    b.set_title("Critério que reprovou o candidato", loc="left", fontweight="bold")
    b.xaxis.set_major_formatter(lambda x, _: br(x))
    fig.text(
        0.01, -0.03,
        "Fonte: dados da pesquisa (consolidação de 03/11/2026). 68 candidatos ficaram não determinados "
        "por falha técnica e não entram nos reprovados.",
        fontsize=9, color="#52606D",
    )
    fig.tight_layout()
    salvar(fig, "01_funil_selecao.png")


# 2. RQ1: heatmap de Spearman ------------------------------------------------
def rq1() -> None:
    d = pd.read_csv(ANALISE / "rq1_v13_associacoes.csv")
    d = d[d["conjunto"] == "principal"]
    ordem_m = ["dr", "ti_horas", "ar", "nr", "nr_por_100_prs"]
    rot_m = ["DR\n(PRs revisados)", "TI\n(h até 1ª revisão)", "AR\n(reviews por PR)", "NR\n(revisores)", "NR por\n100 PRs"]
    ordem_c = ["log_linhas_producao", "log_autores_prs", "idade_anos", "typescript", "tem_ci"]
    rot_c = ["Tamanho\n(log linhas)", "Autores de PR\n(log)", "Idade\n(anos)", "É TypeScript", "Tem CI"]
    rho = np.full((5, 5), np.nan)
    sig = np.zeros((5, 5), bool)
    for _, r in d.iterrows():
        i, j = ordem_m.index(r["metrica"]), ordem_c.index(r["caracteristica"])
        rho[i, j] = r["rho"]
        sig[i, j] = r["q_bh"] < 0.05
    fig, ax = plt.subplots(figsize=(9.2, 5))
    im = ax.imshow(rho, cmap="RdBu_r", vmin=-0.7, vmax=0.7, aspect="auto")
    for i in range(5):
        for j in range(5):
            cor = "white" if abs(rho[i, j]) > 0.4 else TEXTO
            txt = f"{rho[i, j]:+.2f}".replace(".", ",") + ("*" if sig[i, j] else "")
            ax.text(j, i, txt, ha="center", va="center", color=cor,
                    fontweight="bold" if sig[i, j] else "normal", alpha=1 if sig[i, j] else 0.55)
    ax.set_xticks(range(5), rot_c)
    ax.set_yticks(range(5), rot_m)
    ax.xaxis.tick_top()
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cb.set_label("ρ de Spearman")
    ax.set_title("", pad=0)
    fig.text(0.01, -0.02,
             "* q_BH < 0,05 (correção de Benjamini-Hochberg sobre os 25 pares). n = 1.000 repositórios. "
             "Associação, não causa.\nFonte: dados da pesquisa (rq1_v13_associacoes.csv).",
             fontsize=9, color="#52606D")
    fig.tight_layout()
    salvar(fig, "02_rq1_associacoes.png")


# 3. RQ2: distribuição do tau de Mann-Kendall -----------------------------------
def rq2() -> None:
    d = pd.read_csv(ANALISE / "rq2_v13_evolucao_e_k.csv").dropna(subset=["tau"])
    cresc = (d["q_bh"] < 0.05) & (d["tau"] > 0)
    decr = (d["q_bh"] < 0.05) & (d["tau"] < 0)
    sem = ~(cresc | decr)
    bins = np.linspace(-1, 1, 41)
    fig, ax = plt.subplots(figsize=(9.2, 4.4))
    ax.hist([d.loc[cresc, "tau"], d.loc[sem, "tau"], d.loc[decr, "tau"]], bins=bins, stacked=True,
            color=[AZUL, CINZA, LARANJA],
            label=[f"Crescente ({cresc.sum()})", f"Sem tendência ({sem.sum()})", f"Decrescente ({decr.sum()})"])
    med = d["tau"].median()
    ax.axvline(med, color=TEXTO, ls="--", lw=1)
    ax.text(med - 0.02, ax.get_ylim()[1] * 0.93, f"mediana τ = {med:.2f}".replace(".", ","), ha="right", fontsize=10)
    ax.set_xlabel("τ de Mann-Kendall de E_k (arestas entre módulos × tempo), por repositório")
    ax.set_ylabel("Repositórios")
    ax.set_xlim(-1, 1)
    ax.legend(frameon=False, loc="upper left")
    fig.text(0.01, -0.04,
             f"n = {len(d)} repositórios com ≥ 8 snapshots; tendência com q_BH < 0,05. "
             f"Crescentes: {cresc.mean():.0%}.\nFonte: dados da pesquisa (rq2_v13_evolucao_e_k.csv).",
             fontsize=9, color="#52606D")
    fig.tight_layout()
    salvar(fig, "03_rq2_crescimento.png")


# 4. RQ3 e RQ4: efeito e IC contra a faixa de efeito irrelevante ---------------
def rq3_rq4() -> None:
    d = pd.read_csv(ANALISE / "confirmatorias_v13.csv").set_index("rq")
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.4))
    cfg = {
        "rq3": ("RQ3: chance de o módulo alterar dependências", "log da razão de chances por +1 DP de revisão"),
        "rq4": ("RQ4: crescimento das dependências na janela seguinte", "β padronizado de revisão (janela k)"),
    }
    for ax, rq in zip(axes, ["rq3", "rq4"]):
        r = d.loc[rq]
        lim = max(abs(r.sesoi_baixo), abs(r.sesoi_alto)) * 1.15
        ax.axvspan(r.sesoi_baixo, r.sesoi_alto, color="#D9E6F5", zorder=0)
        ax.axvline(0, color=TEXTO, lw=1)
        ax.errorbar(r.estimativa, 0, xerr=[[r.estimativa - r.ic95_baixo], [r.ic95_alto - r.estimativa]],
                    fmt="o", color=AZUL_ESC, capsize=6, lw=2.2, ms=9, zorder=3)
        ax.text(r.estimativa, 0.22, f"{r.estimativa:+.3f}".replace(".", ","), ha="center", fontweight="bold",
                bbox=dict(fc="#D9E6F5", ec="none", pad=1.5), zorder=4)
        ax.text(0, -0.33, f"IC 95%: [{r.ic95_baixo:+.3f}; {r.ic95_alto:+.3f}]  ·  p = {r.p:.3f}".replace(".", ","),
                ha="center", fontsize=10, bbox=dict(fc="#D9E6F5", ec="none", pad=2), zorder=4)
        ax.text(r.sesoi_baixo, 0.62, "faixa sem efeito\nrelevante (SESOI)", fontsize=9, color="#3E5C80", va="top")
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-0.6, 0.7)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(cfg[rq][1])
        ax.set_title(cfg[rq][0], loc="left", fontweight="bold", fontsize=11)
    fig.text(0.01, -0.07,
             "Intervalo inteiro dentro da faixa sombreada = nulo informativo. RQ3: 55.059 pares módulo × snapshot; "
             "RQ4: 7.933 repositório × janela; 1.000 repositórios.\nFonte: dados da pesquisa (confirmatorias_v13.csv).",
             fontsize=9, color="#52606D")
    fig.tight_layout()
    salvar(fig, "04_rq3_rq4_efeitos.png")


# 5. Composição da amostra por linguagem e RQ2 por linguagem ----------------------
def linguagens() -> None:
    d = pd.read_csv(ANALISE / "rq2_v13_evolucao_e_k.csv").dropna(subset=["tau"])
    d["cresc"] = (d["q_bh"] < 0.05) & (d["tau"] > 0)
    g = d.groupby("linguagem")["cresc"].agg(["sum", "count"])
    g["pct"] = g["sum"] / g["count"] * 100
    nomes = {"python": "Python", "typescript": "TypeScript"}
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    idx = list(g.index)
    ax.barh([nomes[i] for i in idx], [100] * len(idx), color="#E4E7EB", height=0.5)
    ax.barh([nomes[i] for i in idx], g["pct"], color=AZUL, height=0.5)
    for k, i in enumerate(idx):
        ax.text(g.loc[i, "pct"] - 1.5, k, f"{g.loc[i, 'pct']:.0f}%".replace(".", ","), ha="right", va="center",
                color="white", fontweight="bold")
        ax.text(101, k, f"{int(g.loc[i, 'sum'])} de {int(g.loc[i, 'count'])}", va="center", fontsize=10)
    ax.set_xlim(0, 118)
    ax.set_xlabel("% de repositórios com dependências crescentes")
    ax.spines["bottom"].set_visible(False)
    ax.set_xticks([])
    fig.text(0.01, -0.06, "Fonte: dados da pesquisa (rq2_v13_evolucao_e_k.csv).", fontsize=9, color="#52606D")
    fig.tight_layout()
    salvar(fig, "05_rq2_por_linguagem.png")


if __name__ == "__main__":
    funil()
    rq1()
    rq2()
    rq3_rq4()
    linguagens()
