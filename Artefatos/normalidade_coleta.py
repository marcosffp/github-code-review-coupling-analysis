"""Teste de normalidade da coleta oficial (1.000 repositórios) e alternativas sem normalidade.

Regra da professora: o teste t (e o t/Wald dos coeficientes de regressão) só vale se a distribuição for normal;
se não for, é preciso testar a normalidade e procurar uma alternativa.

O que o script faz:
  1. Testa a normalidade das variáveis usadas nas RQs (Shapiro-Wilk, D'Agostino-K², Anderson-Darling,
     assimetria e curtose em excesso). Shapiro-Wilk em até 5.000 observações (amostra fixa, semente 42);
     D'Agostino e Anderson-Darling usam todas.
  2. Reproduz os dois modelos confirmatórios e confere o resultado com `analise/*.csv` do revarq-analyze:
       RQ3 (C1): logística de churn_entre > 0 sobre SAR residual, erro padrão agrupado por repositório;
       RQ4 (C2): modelo misto g_{k+1} ~ x_k + log E_k + log n_prs + TS + (1|repo).
     Testa a normalidade dos resíduos e dos efeitos aleatórios do modelo misto. Na logística o pressuposto de
     resíduo normal não existe (o p é de Wald com erro padrão agrupado), e isso fica registrado.
  3. Roda a alternativa que não assume normalidade e responde à mesma pergunta do modelo: o bootstrap de
     repositórios (RQ3 e RQ4). O Spearman marginal sai ao lado, só como associação bruta (sem controles).

Uso (da raiz do repositório):
    Codigo/.venv/bin/python Artefatos/normalidade_coleta.py
Variáveis: REVARQ_EXPORT (pasta `exportacao/` do consolidado), REVARQ_ANALISE (pasta `analise/`).
"""
from __future__ import annotations

import os
import warnings
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BASE = Path("/Users/marcos/revarq_consolidacao_f")
EXPORT = Path(os.environ.get("REVARQ_EXPORT", BASE / "exportacao"))
ANALISE = Path(os.environ.get("REVARQ_ANALISE", BASE / "analise"))
SAIDA = Path(__file__).resolve().parent / "resultados_normalidade"
SAIDA.mkdir(exist_ok=True)
ALFA = 0.05
SEMENTE = 42
B_RQ4 = 2000
B_RQ3 = 300
warnings.filterwarnings("ignore")


def testar(nome: str, x, grupo: str) -> dict:
    v = np.asarray(pd.Series(x).dropna(), float)
    n = len(v)
    amostra = v if n <= 5000 else np.random.default_rng(SEMENTE).choice(v, 5000, replace=False)
    sw = stats.shapiro(amostra)
    k2 = stats.normaltest(v)
    ad = stats.anderson(v, dist="norm")
    ad_rej = bool(ad.statistic > ad.critical_values[2])
    return dict(grupo=grupo, variavel=nome, n=n, n_shapiro=len(amostra),
                assimetria=stats.skew(v), curtose_excesso=stats.kurtosis(v),
                shapiro_W=sw.statistic, shapiro_p=sw.pvalue, dagostino_p=k2.pvalue,
                anderson_rejeita_5pct=ad_rej,
                normal_aos_5pct=bool(sw.pvalue >= ALFA and k2.pvalue >= ALFA and not ad_rej))


def qq(series: dict, arquivo: str, titulo: str):
    k = len(series)
    cols = min(k, 3)
    lin = int(np.ceil(k / cols))
    fig, axs = plt.subplots(lin, cols, figsize=(4.2 * cols, 3.8 * lin), squeeze=False)
    for ax, (nome, v) in zip(axs.ravel(), series.items()):
        v = np.asarray(pd.Series(v).dropna(), float)
        if len(v) > 5000:
            v = np.random.default_rng(SEMENTE).choice(v, 5000, replace=False)
        stats.probplot(v, dist="norm", plot=ax)
        ax.set_title(nome, fontsize=10)
        ax.get_lines()[0].set_markersize(3)
    for ax in axs.ravel()[k:]:
        ax.axis("off")
    fig.suptitle(titulo)
    fig.tight_layout()
    fig.savefig(SAIDA / arquivo, dpi=110)
    plt.close(fig)


def quadro_rq4() -> pd.DataFrame:
    d = pd.read_csv(EXPORT / "metricas_repo_janela_consolidado.csv").sort_values(["repo_id", "janela"])
    nxt = d[["repo_id", "janela", "arestas_entre"]].copy()
    nxt["janela"] -= 1
    m = d.merge(nxt.rename(columns={"arestas_entre": "E_next"}), on=["repo_id", "janela"], how="left")
    m["g_bruto"] = (m.E_next - m.arestas_entre) / m.arestas_entre
    u = m[(m.arestas_entre > 0) & m.E_next.notna() & m.x_k.notna()].copy()
    lo, hi = np.percentile(u.g_bruto, [1, 99])
    u["g"] = u.g_bruto.clip(lo, hi)
    u["logE"] = np.log(u.arestas_entre)
    u["lognp"] = np.log(u.n_prs.clip(lower=1))
    u["ts"] = (u.linguagem == "typescript").astype(float)
    return u.reset_index(drop=True)


def quadro_rq3() -> pd.DataFrame:
    p = pd.read_csv(EXPORT / "metricas_modulo_par_consolidado.csv")
    u = p[(p.n_prs >= 3) & p.sar_residual.notna() & p.churn_entre.notna() & (p.par <= 13)].copy()
    u["y"] = (u.churn_entre > 0).astype(float)
    u["la"] = np.log(u.n_arquivos_anterior)
    u["lp"] = np.log(u.n_prs)
    u["ts"] = (u.linguagem == "typescript").astype(float)
    return u.reset_index(drop=True)


def boot_clusters(cl: np.ndarray, rng) -> np.ndarray:
    ids = np.unique(cl)
    ordem = np.argsort(cl, kind="stable")
    cortes = np.r_[0, np.cumsum(np.bincount(np.searchsorted(ids, cl)))]
    sorteio = rng.integers(0, len(ids), len(ids))
    return np.concatenate([ordem[cortes[i]:cortes[i + 1]] for i in sorteio])


def p_boot(bs: np.ndarray) -> float:
    return float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))


def main():
    linhas = []

    # ------------------------------------------------------------ 1. variáveis
    rep = pd.read_csv(EXPORT / "metricas_repositorio_consolidado.csv")
    rep["nr_por_100_prs"] = 100 * rep.nr / rep.n_prs_humanos
    rep["sem_revisao"] = 1 - rep.dr
    for c in ["dr", "sem_revisao", "ti_horas", "ar", "nr", "nr_por_100_prs"]:
        linhas.append(testar(c, rep[c], "repositório (RQ1; n = 1.000)"))
    mp = pd.read_csv(EXPORT / "metricas_modulo_par_consolidado.csv")
    linhas.append(testar("sar_residual (exposição RQ3)", mp.sar_residual, "módulo × par (RQ3)"))
    linhas.append(testar("churn_entre (desfecho RQ3)", mp.churn_entre, "módulo × par (RQ3)"))

    u4 = quadro_rq4()
    linhas.append(testar("x_k (exposição RQ4)", u4.x_k, "repositório × janela (RQ4)"))
    linhas.append(testar("g_{k+1} truncado p1/p99 (desfecho RQ4)", u4.g, "repositório × janela (RQ4)"))

    # ------------------------------------------------------------ 2. modelos
    # RQ4: misto
    f4 = smf.mixedlm("g ~ x_k + logE + lognp + ts", u4, groups=u4.repo_id).fit(reml=True)
    ref4 = pd.read_csv(ANALISE / "rq4_v13_principal.csv").set_index("termo")
    conf = [dict(modelo="RQ4 misto", n_aqui=int(f4.nobs), n_oficial=int(ref4.loc["x_k", "n"]),
                 coef_aqui=float(f4.params["x_k"]), coef_oficial=float(ref4.loc["x_k", "coeficiente"]),
                 p_aqui=float(f4.pvalues["x_k"]), p_oficial=float(ref4.loc["x_k", "p"]))]
    res_marg = pd.Series(f4.resid.to_numpy())
    efeitos = np.array([float(v.iloc[0]) for v in f4.random_effects.values()])
    res_cond = res_marg - u4.repo_id.map({k: float(v.iloc[0]) for k, v in f4.random_effects.items()}).to_numpy()
    linhas.append(testar("resíduo marginal do misto RQ4", res_marg, "modelo RQ4"))
    linhas.append(testar("resíduo condicional do misto RQ4", res_cond, "modelo RQ4"))
    linhas.append(testar("efeitos aleatórios por repositório (RQ4)", efeitos, "modelo RQ4"))

    # RQ3: logística (resíduo normal não é pressuposto)
    u3 = quadro_rq3()
    X3 = sm.add_constant(u3[["sar_residual", "la", "lp", "ts"]])
    cl3 = pd.factorize(u3.repo_id)[0]
    f3 = sm.Logit(u3.y, X3).fit(disp=0, cov_type="cluster", cov_kwds={"groups": cl3})
    ref3 = pd.read_csv(ANALISE / "rq3_v13_principal.csv").set_index("termo")
    conf.append(dict(modelo="RQ3 logística", n_aqui=int(f3.nobs), n_oficial=int(ref3.loc["sar_residual", "n"]),
                     coef_aqui=float(f3.params["sar_residual"]), coef_oficial=float(ref3.loc["sar_residual", "coeficiente"]),
                     p_aqui=float(f3.pvalues["sar_residual"]), p_oficial=float(ref3.loc["sar_residual", "p"])))
    conf = pd.DataFrame(conf)
    conf["reproduz"] = np.isclose(conf.coef_aqui, conf.coef_oficial, rtol=1e-3) & (conf.n_aqui == conf.n_oficial)
    conf.to_csv(SAIDA / "conferencia_modelos.csv", index=False)

    tab = pd.DataFrame(linhas)
    tab.to_csv(SAIDA / "normalidade.csv", index=False)

    # ------------------------------------------------------------ 3. alternativas sem normalidade
    alt = []
    rng = np.random.default_rng(SEMENTE)

    # RQ4: OLS com bootstrap de repositórios (não assume resíduo normal nem independência entre janelas)
    Xf = sm.add_constant(u4[["x_k", "logE", "lognp", "ts"]]).to_numpy(float)
    yv = u4.g.to_numpy(float)
    cl4 = pd.factorize(u4.repo_id)[0]
    b0 = np.linalg.lstsq(Xf, yv, rcond=None)[0][1]
    bs = np.empty(B_RQ4)
    for i in range(B_RQ4):
        idx = boot_clusters(cl4, rng)
        bs[i] = np.linalg.lstsq(Xf[idx], yv[idx], rcond=None)[0][1]
    rho4 = stats.spearmanr(u4.x_k, u4.g)
    ic = f4.conf_int().loc["x_k"]
    alt.append(dict(modelo="RQ4 (x_k → g_{k+1})", n=len(u4), coef_modelo_principal=float(f4.params["x_k"]),
                    p_modelo_principal=float(f4.pvalues["x_k"]),
                    coef_bootstrap=float(b0), ic95_boot_baixo=float(np.percentile(bs, 2.5)),
                    ic95_boot_alto=float(np.percentile(bs, 97.5)), p_bootstrap=p_boot(bs),
                    spearman_marginal_rho=float(rho4.statistic), spearman_marginal_p=float(rho4.pvalue)))

    # RQ3: logística com bootstrap de repositórios (B reduzido: cada ajuste tem 55 mil linhas)
    y3 = u3.y.to_numpy(float)
    X3a = X3.to_numpy(float)
    bl = []
    for _ in range(B_RQ3):
        idx = boot_clusters(cl3, rng)
        try:
            r = sm.Logit(y3[idx], X3a[idx]).fit(disp=0, start_params=f3.params.to_numpy())
            bl.append(r.params[1])
        except Exception:
            continue
    bl = np.array(bl)
    rho3 = stats.spearmanr(u3.sar_residual, u3.y)
    alt.append(dict(modelo="RQ3 (SAR residual → churn_entre > 0)", n=len(u3),
                    coef_modelo_principal=float(f3.params["sar_residual"]), p_modelo_principal=float(f3.pvalues["sar_residual"]),
                    coef_bootstrap=float(np.mean(bl)), ic95_boot_baixo=float(np.percentile(bl, 2.5)),
                    ic95_boot_alto=float(np.percentile(bl, 97.5)), p_bootstrap=p_boot(bl),
                    spearman_marginal_rho=float(rho3.statistic), spearman_marginal_p=float(rho3.pvalue)))
    alt = pd.DataFrame(alt)
    alt["decisao_principal"] = np.where(alt.p_modelo_principal < ALFA, "rejeita H0", "não rejeita H0")
    alt["decisao_bootstrap"] = np.where(alt.p_bootstrap < ALFA, "rejeita H0", "não rejeita H0")
    # O Spearman é marginal (sem controles nem centralização por repositório): não é equivalente ao teste dos modelos,
    # só mostra a associação bruta. Com n grande, ρ ≈ 0,03 já tem p pequeno; por isso não entra como decisão.
    alt.to_csv(SAIDA / "alternativas_sem_normalidade.csv", index=False)

    # ------------------------------------------------------------ gráficos
    qq({"DR (revisados ÷ PRs)": rep.dr, "TI (horas)": rep.ti_horas, "AR": rep.ar, "NR": rep.nr},
       "qq_variaveis_repositorio.png", "Q-Q plot contra a normal: métricas por repositório (n = 1.000)")
    qq({"resíduo marginal RQ4": res_marg, "resíduo condicional RQ4": res_cond, "efeitos aleatórios RQ4": efeitos,
        "x_k": u4.x_k, "g_{k+1} truncado": u4.g, "sar_residual (RQ3)": mp.sar_residual},
       "qq_modelos.png", "Q-Q plot contra a normal: modelo da RQ4 e variáveis das RQ3 e RQ4")

    pd.set_option("display.width", 230, "display.max_columns", 40, "display.float_format", lambda v: f"{v:.4g}")
    print("== Os modelos reproduzem o revarq-analyze?")
    print(conf.to_string(index=False))
    print("\n== Normalidade (H0: normal; rejeita se p < 0,05)")
    print(tab[["grupo", "variavel", "n", "assimetria", "curtose_excesso", "shapiro_p", "dagostino_p",
               "anderson_rejeita_5pct", "normal_aos_5pct"]].to_string(index=False))
    print("\n== Modelo principal x alternativas sem normalidade")
    print(alt.T.to_string(header=False))
    print(f"\nArquivos em {SAIDA}")


if __name__ == "__main__":
    main()
