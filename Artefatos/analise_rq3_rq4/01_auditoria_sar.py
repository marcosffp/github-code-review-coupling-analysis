"""Auditoria do SAR: recomputação, componentes, consistência interna e residualização."""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from base import fmt, pr_sar, save

df = pr_sar()
rows = []


def add(secao, item, valor, nota=""):
    rows.append({"secao": secao, "item": item, "valor": valor, "nota": nota})


n = len(df)
add("populacao", "PRs em metricas_pr_sar", n)
add("populacao", "repositorios", df.repo_id.nunique())

# 1. recomputação do SAR principal (média dos ranks percentis, empates pela média dos ranks)
comp = ["dr", "ti", "ar", "nr"]
ranks = pd.DataFrame({c: (stats.rankdata(df[c], method="average") - 1) / (n - 1) for c in comp})
sar_re = ranks.mean(axis=1)
add("recomputacao", "max |SAR armazenado - SAR recomputado|", float((sar_re - df.sar).abs().max()),
    "média dos 4 ranks percentis (r-1)/(n-1), empate = média dos ranks")
add("recomputacao", "correlacao armazenado x recomputado", float(np.corrcoef(sar_re, df.sar)[0, 1]))

# 2. componentes
for c in comp:
    v = df[c]
    add("componentes", f"{c}: % zeros", float((v == 0).mean()))
    add("componentes", f"{c}: n valores distintos", int(v.nunique()))
    add("componentes", f"{c}: media / mediana / desvio / max",
        f"{v.mean():.3f} / {v.median():.3f} / {v.std():.3f} / {v.max():.3f}")
    top_tie = v.value_counts(normalize=True).iloc[0]
    add("componentes", f"{c}: fracao do valor mais frequente (empate)", float(top_tie))
sp = df[comp].corr(method="spearman")
for i, a in enumerate(comp):
    for b in comp[i + 1:]:
        add("componentes", f"Spearman {a}~{b}", float(sp.loc[a, b]))
within = df[comp].rank(method="average") - df.groupby("repo_id")[comp].rank(method="average").mean()
rk = df[comp].rank(method="average")
rk_w = rk - rk.groupby(df.repo_id).transform("mean")
spw = rk_w.corr()
for i, a in enumerate(comp):
    for b in comp[i + 1:]:
        add("componentes", f"corr dentro do repositorio (ranks centrados) {a}~{b}", float(spw.loc[a, b]))


def cronbach(m: pd.DataFrame) -> float:
    z = (m - m.mean()) / m.std(ddof=1)
    k = z.shape[1]
    r = z.corr().to_numpy()
    rbar = (r.sum() - k) / (k * (k - 1))
    return k * rbar / (1 + (k - 1) * rbar)


add("consistencia", "alfa de Cronbach padronizado (ranks, PR a PR)", float(cronbach(ranks)),
    "consistência interna do composto, nível PR")
add("consistencia", "alfa de Cronbach padronizado (ranks centrados por repositório)",
    float(cronbach(rk_w)))
ev = np.linalg.eigvalsh(ranks.corr().to_numpy())[::-1]
add("consistencia", "autovalores da correlação dos 4 ranks", ", ".join(f"{e:.3f}" for e in ev))
add("consistencia", "parcela da variância no 1o componente", float(ev[0] / ev.sum()))
load = np.linalg.eigh(ranks.corr().to_numpy())[1][:, -1]
load = load if load.sum() > 0 else -load
add("consistencia", "cargas do 1o componente (dr, ti, ar, nr)", ", ".join(f"{x:.2f}" for x in load))

# 3. quem tem revisão humana
add("construto", "% PRs sem revisao humana (teve_revisao_humana=0)", float((df.teve_revisao_humana == 0).mean()))
add("construto", "% PRs de bot", float((df.e_bot == 1).mean()))
add("construto", "% PRs com NR=0", float((df.nr == 0).mean()))
add("construto", "% PRs com AR=0 e DR=0 (nenhum comentario inline em arquivo de producao)",
    float(((df.ar == 0) & (df.dr == 0)).mean()))
add("construto", "% PRs com n_modulos_tocados = 0", float((df.n_modulos_tocados == 0).mean()),
    "PRs sem módulo: não entram em nenhuma unidade do RQ4")
add("construto", "SAR minimo / mediana / maximo", f"{df.sar.min():.3f} / {df.sar.median():.3f} / {df.sar.max():.3f}")
for nome in ["sar", "sar_minmax", "sar_winsor", "sar_residual"]:
    v = df[nome].dropna()
    add("variantes", f"{nome}: n / desvio / assimetria", f"{len(v)} / {v.std():.4f} / {stats.skew(v):.3f}")
v = df[["sar", "sar_minmax", "sar_winsor", "sar_residual"]].dropna()
for a, b in [("sar", "sar_minmax"), ("sar", "sar_winsor"), ("sar", "sar_residual"), ("sar_minmax", "sar_winsor")]:
    add("variantes", f"Spearman {a}~{b}", float(v[a].corr(v[b], method="spearman")))

# 4. decomposição por repositório e residualização
df = df.copy()
df["log_linhas"] = np.log1p(df.linhas_alteradas)
df["log_arquivos"] = np.log1p(df.arquivos_alterados)
sizes = df.repo_id.map(df.repo_id.value_counts())
fit = df[sizes >= 2].copy()
X0 = pd.get_dummies(fit.repo_id, drop_first=True, dtype=float)
ctrl = fit[["log_linhas", "log_arquivos", "n_modulos_tocados"]].astype(float)
tipo = pd.get_dummies(fit.tipo_pr, drop_first=True, dtype=float)
r2_repo = sm.OLS(fit.sar, sm.add_constant(X0)).fit().rsquared
r2_ctrl = sm.OLS(fit.sar, sm.add_constant(pd.concat([ctrl, tipo], axis=1))).fit().rsquared
full = sm.OLS(fit.sar, sm.add_constant(pd.concat([ctrl, tipo, X0], axis=1))).fit()
add("residualizacao", "R2 do SAR so com repositorio (efeito fixo)", float(r2_repo))
add("residualizacao", "R2 do SAR so com tamanho/modulos/tipo", float(r2_ctrl))
add("residualizacao", "R2 do SAR com tudo (modelo da residualizacao)", float(full.rsquared))
res = pd.Series(full.resid.to_numpy(), index=fit.index)
cmp_ = pd.concat([res, df.sar_residual], axis=1).dropna()
add("residualizacao", "max |residuo recomputado - sar_residual armazenado|",
    float((cmp_.iloc[:, 0] - cmp_.iloc[:, 1]).abs().max()))
add("residualizacao", "PRs sem sar_residual (repositorio com 1 PR)", int(df.sar_residual.isna().sum()))
add("residualizacao", "correlacao SAR x SAR residual", float(df.sar.corr(df.sar_residual)))
add("residualizacao", "desvio SAR / desvio SAR residual", f"{df.sar.std():.4f} / {df.sar_residual.std():.4f}")
for c in comp:
    add("residualizacao", f"correlacao SAR residual ~ {c} (Spearman)", float(df.sar_residual.corr(df[c], method="spearman")))
# quanto do SAR é explicado por tamanho: Spearman bruto
for c in ["linhas_alteradas", "arquivos_alterados", "n_modulos_tocados"]:
    add("residualizacao", f"Spearman SAR ~ {c}", float(df.sar.corr(df[c], method="spearman")))

# ICC de repositório do SAR (ANOVA de uma via)
g = df.groupby("repo_id").sar
k = g.size().to_numpy(float)
N = k.sum()
msb = (k * (g.mean() - df.sar.mean()) ** 2).sum() / (len(k) - 1)
msw = ((df.sar - g.transform("mean")) ** 2).sum() / (N - len(k))
k0 = (N - (k ** 2).sum() / N) / (len(k) - 1)
add("residualizacao", "ICC(1) do SAR por repositorio", float((msb - msw) / (msb + (k0 - 1) * msw)))

out = pd.DataFrame(rows)
save(out, "01_auditoria_sar.csv")
pd.set_option("display.width", 250, "display.max_colwidth", 90, "display.max_rows", 200)
print(out.to_string(index=False))
