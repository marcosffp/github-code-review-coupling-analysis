"""RQ4: reprodução, estrutura das unidades, adequação do modelo misto e especificações alternativas."""
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

from base import SEED, rq4_frame, save

warnings.filterwarnings("ignore")
u = rq4_frame()
u["m"] = u.repo_id + "|" + u.modulo
cl = pd.factorize(u.repo_id)[0]
G = u.repo_id.nunique()
rows = []


def add(grupo, modelo, coef, se, lo, hi, p, n, nota=""):
    rows.append(dict(grupo=grupo, modelo=modelo, coeficiente=coef, erro_padrao=se, ic95_baixo=lo, ic95_alto=hi, p=p, n=n, nota=nota))


# ---- estrutura das unidades
per_repo = u.groupby("repo_id").size()
per_mod = u.groupby("m").size()
st = [
    ("unidades", len(u)), ("repositorios", u.repo_id.nunique()), ("modulos (repo x modulo)", u.m.nunique()),
    ("janelas distintas", u.janela.nunique()),
    ("unidades por repositorio: min / mediana / max", f"{per_repo.min()} / {per_repo.median():.0f} / {per_repo.max()}"),
    ("maior repositorio (% das unidades)", float(per_repo.max() / len(u))),
    ("janelas por modulo: mediana / max", f"{per_mod.median():.0f} / {per_mod.max()}"),
    ("modulos com 1 unidade (%)", float((per_mod == 1).mean())),
    ("PRs por unidade: mediana / media / max", f"{u.n_prs.median():.0f} / {u.n_prs.mean():.2f} / {u.n_prs.max()}"),
    ("crescimento relativo bruto: min / p1 / mediana / p99 / max",
     " / ".join(f"{v:.3g}" for v in [u.crescimento_relativo.min(), *np.percentile(u.crescimento_relativo, [1, 50, 99]), u.crescimento_relativo.max()])),
    ("% unidades com crescimento = 0", float((u.crescimento_relativo == 0).mean())),
    ("b_anterior: p10 / mediana / p90", " / ".join(f"{v:.0f}" for v in np.percentile(u.b_anterior, [10, 50, 90]))),
    ("desvio do SAR encolhido", float(u.sar_encolhido.std())), ("desvio do SAR medio", float(u.sar_medio.std())),
    ("correlacao Spearman crescimento ~ b_anterior", float(u.g.corr(u.b_anterior, method="spearman"))),
    ("correlacao Spearman SAR encolhido ~ janela", float(u.sar_encolhido.corr(u.janela, method="spearman"))),
    ("correlacao Spearman crescimento ~ janela", float(u.g.corr(u.janela, method="spearman"))),
]
try:
    nul = smf.mixedlm("g ~ 1", u, groups=u.repo_id, re_formula="~1", vc_formula={"mod": "0 + C(m)"}).fit(reml=True)
    vr, vm, ve = float(nul.cov_re.iloc[0, 0]), float(nul.vcomp[0]), float(nul.scale)
    t = vr + vm + ve
    st.append(("variancia do crescimento: repo / modulo / residuo (modelo nulo, REML)", f"{vr:.5f} / {vm:.5f} / {ve:.5f}"))
    st.append(("ICC repositorio / modulo (nulo)", f"{vr/t:.3f} / {vm/t:.3f}"))
except Exception as e:
    st.append(("modelo nulo falhou", str(e)[:80]))
save(pd.DataFrame(st, columns=["item", "valor"]), "04_rq4_estrutura.csv")


def clustered(formula_or_xy, term, data=None, cluster=None, weights=None):
    if isinstance(formula_or_xy, str):
        mod = smf.wls(formula_or_xy, data, weights=weights) if weights is not None else smf.ols(formula_or_xy, data)
        f = mod.fit(cov_type="cluster", cov_kwds={"groups": cluster, "use_correction": True, "df_correction": True})
    b, se = f.params[term], f.bse[term]
    g = len(np.unique(cluster))
    qq = stats.t.ppf(0.975, g - 1)
    return b, se, b - qq * se, b + qq * se, 2 * stats.t.sf(abs(b / se), g - 1), f


# ---- principal reproduzido (REML misto, intercepto por repositorio + componente por módulo)
mm = smf.mixedlm("g ~ sar_encolhido", u, groups=u.repo_id, re_formula="~1", vc_formula={"mod": "0 + C(m)"}).fit(reml=True, method="lbfgs")
b, se = mm.params["sar_encolhido"], mm.bse["sar_encolhido"]
add("principal", "misto REML (repo + modulo aninhado), Wald normal", b, se, b - 1.96 * se, b + 1.96 * se, 2 * stats.norm.sf(abs(b / se)),
    len(u), f"var repo={float(mm.cov_re.iloc[0,0]):.5f}, modulo={float(mm.vcomp[0]):.5f}, resid={float(mm.scale):.5f}; convergiu={mm.converged}; pipeline: +0,0691 (EP 0,0488; p 0,157)")
sdx, sdy = u.sar_encolhido.std(), u.g.std()
add("escala", "efeito padronizado do misto = coef*dp(x)/dp(y)", b * sdx / sdy, se * sdx / sdy, (b - 1.96 * se) * sdx / sdy, (b + 1.96 * se) * sdx / sdy,
    2 * stats.norm.sf(abs(b / se)), len(u), "pipeline: 0,040 [-0,015; 0,095]")
# verificação do aviso 'singular': perfil da variância por módulo
ll_full = float(mm.llf)
try:
    only_repo = smf.mixedlm("g ~ sar_encolhido", u, groups=u.repo_id, re_formula="~1").fit(reml=True)
    only_mod = smf.mixedlm("g ~ sar_encolhido", u, groups=u.m, re_formula="~1").fit(reml=True)
    add("singular", "so intercepto de repositorio", only_repo.params["sar_encolhido"], only_repo.bse["sar_encolhido"], None, None,
        only_repo.pvalues["sar_encolhido"], len(u), f"var repo={float(only_repo.cov_re.iloc[0,0]):.5f}")
    add("singular", "so intercepto de modulo (repo x modulo)", only_mod.params["sar_encolhido"], only_mod.bse["sar_encolhido"], None, None,
        only_mod.pvalues["sar_encolhido"], len(u), f"var modulo={float(only_mod.cov_re.iloc[0,0]):.5f}")
except Exception as e:
    add("singular", "falhou", None, None, None, None, None, len(u), str(e)[:80])

# ---- OLS e variações (erro padrão agrupado por repositório, t com G-1)
def ols(label, formula, data=u, cluster=None, weights=None, nota="", term="sar_encolhido"):
    cluster = pd.factorize(data.repo_id)[0] if cluster is None else cluster
    b, se, lo, hi, p, f = clustered(formula, term, data, cluster, weights)
    add("especificacao", label, b, se, lo, hi, p, int(f.nobs), nota)
    return b, se


ols("OLS agrupado por repositorio (robustez do pipeline)", "g ~ sar_encolhido")
ols("OLS + efeito fixo de modulo (dentro do modulo)", "g ~ sar_encolhido + C(m)", nota="compara janelas do mesmo módulo")
ols("OLS + efeito fixo de modulo + janela calendario", "g ~ sar_encolhido + C(m) + C(janela)", nota="retira choques comuns no tempo")
u["log_b_ant"] = np.log1p(u.b_anterior); u["log_n_prs"] = np.log(u.n_prs); u["log_arq"] = np.log1p(u.n_arquivos)
ols("OLS + controles (log b anterior, log n PRs, log arquivos)", "g ~ sar_encolhido + log_b_ant + log_n_prs + log_arq")
ols("OLS + controles + efeito fixo de modulo + janela", "g ~ sar_encolhido + log_b_ant + log_n_prs + log_arq + C(m) + C(janela)")
ols("SAR medio nao encolhido (atenuado pelo ruido)", "g ~ sar_medio", term="sar_medio",
    nota="o encolhimento é a correção de ruído; este é o limite inferior em módulo")
u["sar_c"] = u.sar_encolhido - u.groupby("repo_id").sar_encolhido.transform("mean")
ols("SAR encolhido centrado por repositorio", "g ~ sar_c", term="sar_c")
ols("ponderado por n_prs", "g ~ sar_encolhido", weights=u.n_prs, nota="WLS, peso = PRs na unidade")
# desfechos alternativos
pos = u[u.b > 0].copy()
pos["lg"] = np.log(pos.b / pos.b_anterior)
ols("log(b / b anterior) (so b > 0)", "lg ~ sar_encolhido", data=pos, nota=f"n={len(pos)}; elimina cauda de crescimento relativo")
u["g30"] = u.crescimento_por_30_dias
ols("crescimento absoluto por 30 dias (limitado p1-p99)", "g30c ~ sar_encolhido",
    data=u.assign(g30c=np.clip(u.g30, *np.percentile(u.g30.dropna(), [1, 99]))))
# mesmo sem limitar o crescimento
ols("crescimento relativo sem limitar aos percentis", "crescimento_relativo ~ sar_encolhido", nota="a cauda pesa; ver n_prs/ b pequeno")
# outro nível de PRs mínimos (pipeline: 2 e 5)
for k in (2, 5):
    d = rq4_frame(k); d["m"] = d.repo_id + "|" + d.modulo
    ols(f"OLS agrupado, n_prs >= {k}", "g ~ sar_encolhido", data=d, nota=f"n={len(d)}")

# defasagem: SAR encolhido da janela w-1 contra o crescimento em w
mj = u.set_index(["repo_id", "modulo", "janela"])
full = pd.read_sql("select * from metricas_modulo_janela", __import__("base").con())
prev = full.rename(columns={"sar_encolhido": "sar_ant", "n_prs": "n_prs_ant"})[["repo_id", "modulo", "janela", "sar_ant", "n_prs_ant"]]
prev["janela"] += 1
lag = u.merge(prev, on=["repo_id", "modulo", "janela"], how="inner")
lag = lag[(lag.n_prs_ant >= 3) & lag.sar_ant.notna()]
ols("defasagem: SAR da janela anterior (OLS agrupado)", "g ~ sar_ant", data=lag, term="sar_ant", nota=f"n={len(lag)}")

# bootstrap selvagem em cluster para o OLS agrupado simples e para o efeito fixo de módulo
def wcb(y, x, Cm, cl, B=19999):
    """p do teste de x por bootstrap selvagem em cluster (Rademacher, H0 imposta) via FWL."""
    G_ = len(np.unique(cl)); n_, K_ = len(y), (Cm.shape[1] + 1)
    Q, _ = np.linalg.qr(Cm)
    Mz = x - Q @ (Q.T @ x); My = y - Q @ (Q.T @ y); zz = Mz @ Mz
    order = np.argsort(cl, kind="stable"); bounds = np.r_[0, np.cumsum(np.bincount(cl))]
    cfac = G_ / (G_ - 1) * (n_ - 1) / (n_ - K_)

    def t_(yt):
        bb = (Mz @ yt) / zz; e = yt - bb * Mz
        s = np.add.reduceat((Mz * e)[order], bounds[:-1])
        return bb / np.sqrt(cfac * (s ** 2).sum() / zz ** 2)

    t0 = t_(My); rng = np.random.default_rng(SEED); cnt = 0
    for _ in range(B):
        w = rng.choice([-1.0, 1.0], size=G_)[cl]
        yb = My * w
        cnt += abs(t_(yb - Q @ (Q.T @ yb))) >= abs(t0)
    return float(t0), cnt / B


y = u.g.to_numpy(float); x = u.sar_encolhido.to_numpy(float)
t0, pw = wcb(y, x, np.ones((len(u), 1)), cl)
add("erro_padrao", "OLS agrupado: bootstrap selvagem em cluster (B=19.999)", None, None, None, None, pw, len(u), f"t={t0:.3f}; G={G}")
Dm = pd.get_dummies(u.m, drop_first=True, dtype=float).to_numpy()
t1, pw1 = wcb(y, x, np.c_[np.ones(len(u)), Dm], cl)
add("erro_padrao", "com efeito fixo de modulo: bootstrap selvagem (B=19.999)", None, None, None, None, pw1, len(u), f"t={t1:.3f}")

# influência: sai um repositório por vez (OLS agrupado simples e misto)
loo = []
for r in u.repo_id.unique():
    s = u[u.repo_id != r]
    bb, ss, lo_, hi_, pp, _ = clustered("g ~ sar_encolhido", "sar_encolhido", s, pd.factorize(s.repo_id)[0])
    loo.append(dict(repo_excluido=r, n_unidades_excluidas=int((u.repo_id == r).sum()), coeficiente=bb, ic95_baixo=lo_, ic95_alto=hi_, p=pp))
loo = pd.DataFrame(loo).sort_values("coeficiente")
save(loo, "04_rq4_sai_um_repositorio.csv")
add("influencia", "OLS: sai um repositorio — menor / maior coeficiente", float(loo.coeficiente.min()), float(loo.coeficiente.max()), None, None,
    float(loo.p.min()), None, f"{loo.iloc[0].repo_excluido} / {loo.iloc[-1].repo_excluido}; saidas com p<0,05: {(loo.p < .05).sum()} de {len(loo)}")

# heterogeneidade por repositório
sl = []
for r, s in u.groupby("repo_id"):
    if len(s) < 20:
        continue
    fr = sm.OLS(s.g, sm.add_constant(s[["sar_encolhido"]])).fit(cov_type="HC1")
    sl.append(dict(repo_id=r, n=len(s), coef=fr.params["sar_encolhido"], se=fr.bse["sar_encolhido"]))
sl = pd.DataFrame(sl); w_ = 1 / sl.se ** 2
mu = (w_ * sl.coef).sum() / w_.sum(); Q_ = (w_ * (sl.coef - mu) ** 2).sum(); c_ = w_.sum() - (w_ ** 2).sum() / w_.sum()
tau2 = max(0.0, (Q_ - (len(sl) - 1)) / c_); wr = 1 / (sl.se ** 2 + tau2); mur = (wr * sl.coef).sum() / wr.sum(); ser = np.sqrt(1 / wr.sum())
qq = stats.t.ppf(0.975, len(sl) - 1)
add("heterogeneidade", "meta-analise das inclinacoes por repositorio (n>=20 unidades)", mur, ser, mur - qq * ser, mur + qq * ser,
    2 * stats.t.sf(abs(mur / ser), len(sl) - 1), int(sl.n.sum()), f"{len(sl)} repos; tau={np.sqrt(tau2):.3f}; positivas={(sl.coef>0).sum()}")
save(sl, "04_rq4_inclinacao_por_repositorio.csv")

# poder: efeito mínimo detectável a partir do erro padrão observado (padronizado)
b_ols, se_ols = clustered("g ~ sar_encolhido", "sar_encolhido", u, cl)[:2]
add("poder", "efeito minimo detectavel (80% poder, alfa 0,05) a partir do EP agrupado do OLS, padronizado",
    2.8 * se_ols * sdx / sdy, None, None, None, None, len(u), "compara com o 0,30 do protocolo; Kish/conservador do pipeline: 0,60/0,50")

out = pd.DataFrame(rows)
save(out, "04_rq4_verificacoes.csv")
pd.set_option("display.width", 260, "display.max_colwidth", 95, "display.float_format", lambda v: f"{v:.4g}")
print(pd.DataFrame(st, columns=["item", "valor"]).to_string(index=False))
print(out.to_string(index=False))
