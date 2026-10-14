"""RQ3: reprodução do modelo principal e verificações (erro padrão, influência, heterogeneidade,
outras respostas e escalas). Tudo sobre os mesmos PRs do pipeline; nada é recoletado."""
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

from base import SEED, rq3_frame, save

warnings.filterwarnings("ignore")
df = rq3_frame()
G = df.repo_id.nunique()
rows = []


def add(grupo, modelo, termo, coef, se, lo, hi, p, n, nota=""):
    rows.append(dict(grupo=grupo, modelo=modelo, termo=termo, coeficiente=coef, erro_padrao=se,
                     ic95_baixo=lo, ic95_alto=hi, p=p, n=n, n_repos=df.repo_id.nunique() if n else None, nota=nota))


tipo = pd.get_dummies(df.tipo_pr, prefix="tipo_pr", drop_first=True, dtype=float)
ctrl = pd.concat([df[["log_linhas", "log_arquivos", "n_modulos"]], tipo], axis=1)
X = sm.add_constant(pd.concat([df[["sar_residual"]], ctrl], axis=1))
cl = pd.factorize(df.repo_id)[0]


def clustered(y, X, cl, term="sar_residual"):
    f = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": cl, "use_correction": True, "df_correction": True})
    g = len(np.unique(cl))
    # t(G-1), como o pipeline
    b, se = f.params[term], f.bse[term]
    t = b / se
    p = 2 * stats.t.sf(abs(t), g - 1)
    q = stats.t.ppf(0.975, g - 1)
    return f, b, se, b - q * se, b + q * se, p


f, b, se, lo, hi, p = clustered(df.y, X, cl)
add("principal", "OLS log1p(churn_total) ~ sar_residual + controles (CR1, t G-1)", "sar_residual", b, se, lo, hi, p, len(df),
    "reproduz rq3_principal: +0,269 (EP 0,1025; p 0,0139)")
fclass = sm.OLS(df.y, X).fit()
add("principal", "mesmo, erro padrão clássico", "sar_residual", fclass.params["sar_residual"], fclass.bse["sar_residual"],
    *fclass.conf_int().loc["sar_residual"], fclass.pvalues["sar_residual"], len(df), "ignora a dependência dentro do repositório")
b_obs, se_obs = b, se
sd_x, sd_y = df.sar_residual.std(), df.y.std()
add("escala", "efeito padronizado = coef*dp(x)/dp(y)", "sar_residual", b * sd_x / sd_y, se * sd_x / sd_y,
    lo * sd_x / sd_y, hi * sd_x / sd_y, p, len(df), "escala do pipeline (beta padronizado parcial)")
# correlação parcial a partir de t
dfres = len(df) - X.shape[1]
tcl = b / se
tcl_classic = fclass.tvalues["sar_residual"]
r_partial = tcl_classic / np.sqrt(tcl_classic ** 2 + dfres)
add("escala", "correlacao parcial de Pearson (de t clássico, controles + resposta)", "sar_residual", r_partial, None, None, None,
    fclass.pvalues["sar_residual"], len(df), "valor pontual; sem controle de repositório no outcome")

# --- erro padrão: bootstrap em cluster com resíduo selvagem (restrito), 29 clusters
Xc = sm.add_constant(ctrl).to_numpy(float)
Q, _ = np.linalg.qr(Xc)
yv = df.y.to_numpy(float); zv = df.sar_residual.to_numpy(float)
Mz = zv - Q @ (Q.T @ zv); My = yv - Q @ (Q.T @ yv)
zz = Mz @ Mz
n, K = len(df), Xc.shape[1] + 1
cfac = G / (G - 1) * (n - 1) / (n - K)
order = np.argsort(cl, kind="stable")
bounds = np.r_[0, np.cumsum(np.bincount(cl))]


def t_stat(ytil):
    bb = (Mz @ ytil) / zz
    e = ytil - bb * Mz
    s = np.add.reduceat((Mz * e)[order], bounds[:-1])
    var = cfac * (s ** 2).sum() / zz ** 2
    return bb / np.sqrt(var), bb


t_obs, _ = t_stat(My)
rng = np.random.default_rng(SEED)
B = 19999
cnt = 0
tb = np.empty(B)
for i in range(B):
    w = rng.choice([-1.0, 1.0], size=G)[cl]
    yb = My * w
    ytil = yb - Q @ (Q.T @ yb)
    tb[i], _ = t_stat(ytil)
p_wcb = float((np.abs(tb) >= abs(t_obs)).mean())
add("erro_padrao", "bootstrap selvagem em cluster (Rademacher, hipótese nula imposta, B=19.999)", "sar_residual",
    b_obs, None, None, None, p_wcb, len(df), f"t observado = {t_obs:.3f}; G={G} clusters")

# --- influência: sai um repositório de cada vez
loo = []
for r in df.repo_id.unique():
    s = df[df.repo_id != r]
    Xs = sm.add_constant(pd.concat([s[["sar_residual"]], pd.concat([s[["log_linhas", "log_arquivos", "n_modulos"]],
          pd.get_dummies(s.tipo_pr, prefix="tipo_pr", drop_first=True, dtype=float)], axis=1)], axis=1))
    _, bb, ss, l, h, pp = clustered(s.y, Xs, pd.factorize(s.repo_id)[0])
    loo.append(dict(repo_excluido=r, n_prs_excluidos=int((df.repo_id == r).sum()), coeficiente=bb, ic95_baixo=l, ic95_alto=h, p=pp))
loo = pd.DataFrame(loo).sort_values("coeficiente")
save(loo, "03_rq3_sai_um_repositorio.csv")
add("influencia", "sai um repositorio por vez: menor coeficiente", "sar_residual", loo.coeficiente.min(), None,
    None, None, float(loo.loc[loo.coeficiente.idxmin(), "p"]), None, loo.loc[loo.coeficiente.idxmin(), "repo_excluido"])
add("influencia", "sai um repositorio por vez: maior coeficiente", "sar_residual", loo.coeficiente.max(), None,
    None, None, float(loo.loc[loo.coeficiente.idxmax(), "p"]), None, loo.loc[loo.coeficiente.idxmax(), "repo_excluido"])
add("influencia", "sai um repositorio por vez: n de saidas com p<0,05", "sar_residual", int((loo.p < 0.05).sum()), None, None, None, None, None,
    f"de {len(loo)}")

# --- heterogeneidade: inclinação por repositório + meta-análise de efeitos aleatórios (DerSimonian-Laird)
sl = []
for r, s in df.groupby("repo_id"):
    if len(s) < 60:
        continue
    Xs = pd.concat([s[["sar_residual", "log_linhas", "log_arquivos"]]], axis=1)
    if s.n_modulos.nunique() > 1:
        Xs["n_modulos"] = s.n_modulos
    fr = sm.OLS(s.y, sm.add_constant(Xs)).fit(cov_type="HC1")
    sl.append(dict(repo_id=r, n=len(s), coef=fr.params["sar_residual"], se=fr.bse["sar_residual"]))
sl = pd.DataFrame(sl)
w = 1 / sl.se ** 2
mu_fe = (w * sl.coef).sum() / w.sum()
Q_ = (w * (sl.coef - mu_fe) ** 2).sum()
c_ = w.sum() - (w ** 2).sum() / w.sum()
tau2 = max(0.0, (Q_ - (len(sl) - 1)) / c_)
wr = 1 / (sl.se ** 2 + tau2)
mu_re = (wr * sl.coef).sum() / wr.sum()
se_re = np.sqrt(1 / wr.sum())
i2 = max(0.0, (Q_ - (len(sl) - 1)) / Q_) if Q_ > 0 else 0.0
q = stats.t.ppf(0.975, len(sl) - 1)
add("heterogeneidade", "meta-analise (efeitos aleatorios) das inclinacoes por repositorio", "sar_residual", mu_re, se_re,
    mu_re - q * se_re, mu_re + q * se_re, 2 * stats.t.sf(abs(mu_re / se_re), len(sl) - 1), int(sl.n.sum()),
    f"{len(sl)} repos com n>=60; tau={np.sqrt(tau2):.3f}; I2={i2:.2f}; Q p={stats.chi2.sf(Q_, len(sl)-1):.3f}")
sl["sinal_positivo"] = sl.coef > 0
save(sl, "03_rq3_inclinacao_por_repositorio.csv")
add("heterogeneidade", "repositorios com inclinacao positiva", "sar_residual", int(sl.sinal_positivo.sum()), None, None, None,
    float(stats.binomtest(int(sl.sinal_positivo.sum()), len(sl), 0.5).pvalue), None, f"de {len(sl)} (teste do sinal)")

# --- modelo misto com intercepto e inclinação aleatórios por repositório
try:
    d = df.copy()
    d["tipo"] = d.tipo_pr
    mm = smf.mixedlm("y ~ sar_residual + log_linhas + log_arquivos + n_modulos + C(tipo)", d, groups=d.repo_id,
                     re_formula="~sar_residual").fit(reml=True, method="lbfgs")
    pr = mm.params["sar_residual"]; sr = mm.bse["sar_residual"]
    add("especificacao", "misto REML: intercepto + inclinacao aleatorios por repositorio", "sar_residual", pr, sr, pr - 1.96 * sr,
        pr + 1.96 * sr, 2 * stats.norm.sf(abs(pr / sr)), len(d), f"convergiu={mm.converged}")
except Exception as e:  # pragma: no cover
    add("especificacao", "misto (falhou)", "sar_residual", None, None, None, None, None, len(df), str(e)[:80])

# --- efeito fixo de repositório no desfecho (o expositor já é intrarrepositório)
Xfe = sm.add_constant(pd.concat([X.drop(columns="const"), pd.get_dummies(df.repo_id, drop_first=True, dtype=float)], axis=1))
_, b2, s2, l2, h2, p2 = clustered(df.y, Xfe, cl)
add("especificacao", "OLS com efeito fixo de repositorio no desfecho (CR1)", "sar_residual", b2, s2, l2, h2, p2, len(df))

# --- respostas alternativas (todas declaradas, nenhuma escolhida pelo p)
churn = df.churn_total.fillna(0)
add("desfecho", "estrutura da resposta: % PRs com churn_total = 0", "-", float((churn == 0).mean()), None, None, None, None, len(df))
add("desfecho", "assimetria de log1p(churn) / de churn", "-", float(stats.skew(df.y)), None, None, None, None, len(df),
    f"churn bruto: {stats.skew(churn):.1f}")
try:
    glm = sm.GLM(churn, X, family=sm.families.Poisson()).fit(cov_type="cluster", cov_kwds={"groups": cl})
    bp, sp = glm.params["sar_residual"], glm.bse["sar_residual"]
    qg = stats.t.ppf(0.975, G - 1)
    add("desfecho", "Poisson (quasi) log-link, churn_total bruto, EP agrupado", "sar_residual", bp, sp, bp - qg * sp, bp + qg * sp,
        2 * stats.t.sf(abs(bp / sp), G - 1), len(df), f"razao de taxas por unidade de SAR = {np.exp(bp):.2f}")
except Exception as e:
    add("desfecho", "Poisson (falhou)", "sar_residual", None, None, None, None, None, len(df), str(e)[:80])
y_pf = np.log1p(df.churn_total_por_arquivo.fillna(0))
_, bpf, spf, lpf, hpf, ppf = clustered(y_pf, X, cl)
add("desfecho", "log1p(churn_total por arquivo de producao)", "sar_residual", bpf, spf, lpf, hpf, ppf, len(df))
d_ = df.delta_fronteira.fillna(0).astype(float)
_, bd, sd_, ld, hd, pd_ = clustered(d_, X, cl)
add("desfecho", "delta_fronteira (com sinal, sem log)", "sar_residual", bd, sd_, ld, hd, pd_, len(df))
y_b = np.log1p(df.churn_entre.fillna(0))
_, bb_, sb_, lb_, hb_, pb_ = clustered(y_b, X, cl)
add("desfecho", "log1p(churn entre modulos)", "sar_residual", bb_, sb_, lb_, hb_, pb_, len(df))
y_i = np.log1p(df.churn_intra.fillna(0))
_, bi_, si_, li_, hi_, pi_ = clustered(y_i, X, cl)
add("desfecho", "log1p(churn dentro de modulo)", "sar_residual", bi_, si_, li_, hi_, pi_, len(df))

# --- valores extremos
cap = np.minimum(df.y, np.percentile(df.y, 99))
_, bc, sc, lc, hc, pc = clustered(cap, X, cl)
add("extremos", "resposta limitada ao percentil 99", "sar_residual", bc, sc, lc, hc, pc, len(df))
keep = df.linhas_alteradas <= df.linhas_alteradas.quantile(0.99)
Xk = X[keep]
_, bk, sk, lk, hk, pk = clustered(df.y[keep], Xk, cl[keep.to_numpy()])
add("extremos", "sem o 1% de PRs com mais linhas", "sar_residual", bk, sk, lk, hk, pk, int(keep.sum()))
keep = df.n_modulos > 0
_, bm, sm_, lm, hm, pm = clustered(df.y[keep], X[keep], cl[keep.to_numpy()])
add("extremos", "so PRs com ao menos 1 modulo tocado", "sar_residual", bm, sm_, lm, hm, pm, int(keep.sum()))

# --- correlação parcial de Spearman intrarrepositório (escala de rho), IC por bootstrap de repositórios
def partial_spearman(d):
    rx = stats.rankdata(d.sar_residual); ry = stats.rankdata(d.churn_total.fillna(0))
    T = pd.concat([d[["log_linhas", "log_arquivos", "n_modulos"]],
                   pd.get_dummies(d.tipo_pr, drop_first=True, dtype=float)], axis=1).to_numpy(float)
    R = pd.get_dummies(d.repo_id, dtype=float).to_numpy()
    Z = np.c_[np.ones(len(d)), T, R[:, 1:]]
    ex = rx - Z @ np.linalg.lstsq(Z, rx, rcond=None)[0]
    ey = ry - Z @ np.linalg.lstsq(Z, ry, rcond=None)[0]
    return float(np.corrcoef(ex, ey)[0, 1])


rho = partial_spearman(df)
rng = np.random.default_rng(SEED)
repos = df.repo_id.unique()
groups = {r: s for r, s in df.groupby("repo_id")}
bs = []
for _ in range(500):
    pick = rng.choice(repos, size=len(repos), replace=True)
    d = pd.concat([groups[r].assign(repo_id=f"{r}#{i}") for i, r in enumerate(pick)], ignore_index=True)
    bs.append(partial_spearman(d))
add("escala", "rho parcial de Spearman (ranks; controles e repositorio retirados)", "sar_residual", rho, float(np.std(bs)),
    float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)), None, len(df),
    "IC por bootstrap de repositórios (500); a escala mais próxima do |rho| >= 0,30 do protocolo")

out = pd.DataFrame(rows)
save(out, "03_rq3_verificacoes.csv")
pd.set_option("display.width", 260, "display.max_colwidth", 95, "display.float_format", lambda v: f"{v:.4g}")
print(out.drop(columns=["n_repos"]).to_string(index=False))
