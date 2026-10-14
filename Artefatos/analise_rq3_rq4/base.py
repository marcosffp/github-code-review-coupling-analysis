"""Carregamento e populações das análises de RQ3 e RQ4 (mesmas regras do pipeline revarq).

Entrada: o SQLite consolidado (`revarq_consolidado.sqlite`) gerado por `revarq-consolidate` e
`revarq-compute-metrics`. Nada aqui coleta dados nem escreve no banco.
"""
import math
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

DB = os.environ.get("REVARQ_DB")
OUT = os.environ.get("REVARQ_OUT", os.path.join(os.path.dirname(__file__), "resultados"))
os.makedirs(OUT, exist_ok=True)
SEED = 42


def con():
    if not DB:
        sys.exit("defina REVARQ_DB com o caminho de revarq_consolidado.sqlite")
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    return c


def pr_sar() -> pd.DataFrame:
    return pd.read_sql("select * from metricas_pr_sar", con())


def pr_edges_ok() -> pd.DataFrame:
    return pd.read_sql("select * from pr_arestas where status='ok'", con())


def rq3_frame() -> pd.DataFrame:
    """População do RQ3: PRs com pr_arestas ok e sar_residual calculado (como o pipeline)."""
    sar, edges = pr_sar(), pr_edges_ok()
    df = sar.merge(edges, on=["repo_id", "pr_id"], how="inner", suffixes=("", "_e"))
    df = df[df["sar_residual"].notna()].copy()
    df["y"] = np.log1p(df["churn_total"].fillna(0))
    df["log_linhas"] = np.log1p(df["linhas_alteradas"])
    df["log_arquivos"] = np.log1p(df["arquivos_alterados"])
    df["n_modulos"] = df["n_modulos_tocados"].astype(float)
    return df.sort_values(["repo_id", "pr_id"]).reset_index(drop=True)


def clip_pct(v: np.ndarray, lo=1.0, hi=99.0) -> np.ndarray:
    a, b = np.percentile(v, lo), np.percentile(v, hi)
    return np.clip(v, a, b)


def rq4_frame(min_prs=3) -> pd.DataFrame:
    """Unidades módulo x janela do RQ4 (n_prs >= min_prs, SAR encolhido e crescimento definidos)."""
    mj = pd.read_sql("select * from metricas_modulo_janela", con())
    extra = pd.read_sql("select repo_id, modulo, janela, n_arquivos, n_prs_total_da_janela, "
                        "n_prs_ok_da_janela from modulo_janela", con())
    mj = mj.merge(extra, on=["repo_id", "modulo", "janela"], how="left")
    u = mj[(mj.n_prs >= min_prs) & mj.sar_encolhido.notna() & mj.crescimento_relativo.notna()].copy()
    u = u.sort_values(["repo_id", "modulo", "janela"]).reset_index(drop=True)
    u["g"] = clip_pct(u["crescimento_relativo"].to_numpy())
    return u


def save(df: pd.DataFrame, name: str):
    p = os.path.join(OUT, name)
    df.to_csv(p, index=False)
    return p


def fmt(x, d=4):
    return "" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}g}"
