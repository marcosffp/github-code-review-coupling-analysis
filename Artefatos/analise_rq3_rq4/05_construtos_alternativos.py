"""Operacionalizações alternativas da atividade de revisão, avaliadas pelas propriedades da medida
(antes do desfecho) e depois, para comparação, no mesmo modelo do RQ3. Nenhuma foi escolhida pelo p."""
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from base import con, rq3_frame, save

warnings.filterwarnings("ignore")
df = rq3_frame()
cl = pd.factorize(df.repo_id)[0]
G = len(set(cl))
pd_ = pd.read_sql("select repo_id, pr_id, n_comentarios from pr_dados", con())
df = df.merge(pd_, on=["repo_id", "pr_id"], how="left")
df["comentarios_humanos"] = df.n_comentarios.astype(float)
cands = {
    "SAR (principal, rank, residual)": ("sar", None),
    "DR (rank)": ("dr", "rank"), "TI (rank)": ("ti", "rank"), "AR (rank)": ("ar", "rank"), "NR (rank)": ("nr", "rank"),
    "discussao em arquivo de producao (AR>0 ou DR>0)": ("disc", "bin"),
    "log1p(comentarios humanos)": ("lcom", "num"),
    "mais de 1 revisor humano (NR>=2)": ("nr2", "bin"),
    "houve changes_requested": ("cr", "bin"),
    "SAR sem NR (3 componentes)": ("sar3", "num"),
}
df["disc"] = ((df.ar > 0) | (df.dr > 0)).astype(float)
df["lcom"] = np.log1p(df.comentarios_humanos)
df["nr2"] = (df.nr >= 2).astype(float)
df["cr"] = (df.n_changes_requested > 0).astype(float)
n = len(df)
r3 = pd.DataFrame({c: (stats.rankdata(df[c]) - 1) / (n - 1) for c in ["dr", "ti", "ar"]})
df["sar3"] = r3.mean(axis=1)
for c in ["dr", "ti", "ar", "nr"]:
    df[c + "_rank"] = (stats.rankdata(df[c]) - 1) / (n - 1)

ctrl = pd.concat([df[["log_linhas", "log_arquivos", "n_modulos"]], pd.get_dummies(df.tipo_pr, prefix="tipo_pr", drop_first=True, dtype=float)], axis=1)
R = pd.get_dummies(df.repo_id, drop_first=True, dtype=float)
Z = np.c_[np.ones(n), ctrl.to_numpy(float), R.to_numpy(float)]


def resid(v):
    return v - Z @ np.linalg.lstsq(Z, v, rcond=None)[0]


Xc = sm.add_constant(ctrl)
rows = []
for label, (col, kind) in cands.items():
    x = df.sar_residual.to_numpy(float) if col == "sar" else df[col + "_rank" if kind == "rank" else col].to_numpy(float)
    x_res = x if col == "sar" else resid(x)
    d = Xc.copy(); d.insert(1, "exposicao", x_res)
    f = sm.OLS(df.y, d).fit(cov_type="cluster", cov_kwds={"groups": cl, "use_correction": True, "df_correction": True})
    b, se = f.params["exposicao"], f.bse["exposicao"]
    q = stats.t.ppf(0.975, G - 1)
    sdx = np.std(x_res, ddof=1); sdy = df.y.std()
    # propriedades da medida (independentes do desfecho)
    raw = df[col + "_rank"] if kind == "rank" else (df["sar"] if col == "sar" else df[col])
    grp = raw.groupby(df.repo_id)
    msb = (grp.size() * (grp.mean() - raw.mean()) ** 2).sum() / (G - 1)
    msw = ((raw - grp.transform("mean")) ** 2).sum() / (n - G)
    k = grp.size().to_numpy(float); k0 = (n - (k ** 2).sum() / n) / (G - 1)
    icc_repo = max(0.0, (msb - msw) / (msb + (k0 - 1) * msw))
    r2_ctrl = 1 - np.var(resid(raw.to_numpy(float))) / np.var(raw.to_numpy(float))
    rows.append(dict(operacionalizacao=label, n=n, prop_zeros=float((raw == 0).mean()), icc_repositorio=icc_repo,
                     r2_explicado_por_tamanho_tipo_repo=float(r2_ctrl),
                     coeficiente=b, erro_padrao=se, ic95_baixo=b - q * se, ic95_alto=b + q * se,
                     p=2 * stats.t.sf(abs(b / se), G - 1), efeito_padronizado=b * sdx / sdy,
                     padronizado_ic_baixo=(b - q * se) * sdx / sdy, padronizado_ic_alto=(b + q * se) * sdx / sdy))
out = pd.DataFrame(rows)
save(out, "05_construtos_alternativos.csv")

# componentes juntos (qual deles sustenta a associação)
comp = pd.DataFrame({c: resid(df[c + "_rank"].to_numpy(float)) for c in ["dr", "ti", "ar", "nr"]})
d = pd.concat([Xc.reset_index(drop=True), comp], axis=1)
f = sm.OLS(df.y, d).fit(cov_type="cluster", cov_kwds={"groups": cl, "use_correction": True, "df_correction": True})
joint = pd.DataFrame({"termo": comp.columns, "coeficiente": f.params[comp.columns].to_numpy(), "erro_padrao": f.bse[comp.columns].to_numpy(),
                      "p": [2 * stats.t.sf(abs(f.params[c] / f.bse[c]), G - 1) for c in comp.columns]})
save(joint, "05_componentes_conjuntos.csv")
pd.set_option("display.width", 260, "display.max_colwidth", 60, "display.float_format", lambda v: f"{v:.4g}")
print(out.to_string(index=False))
print(joint.to_string(index=False))
print("PRs sem n_comentarios:", int(df.n_comentarios.isna().sum()))
