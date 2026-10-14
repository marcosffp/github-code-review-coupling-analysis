"""Auditoria da confiabilidade split-half do SAR (G8): o que ela mede e como se compara."""
import json

import numpy as np
import pandas as pd

from base import SEED, con, pr_sar, save

sar = pr_sar()
edges = pd.read_sql("select repo_id, pr_id, modulos_tocados from pr_arestas where status='ok'", con())
m = sar.merge(edges, on=["repo_id", "pr_id"])
m["mods"] = m.modulos_tocados.apply(lambda s: json.loads(s) if s else [])
long = m[["repo_id", "pr_id", "janela_fixa", "sar", "sar_residual", "mods"]].explode("mods").dropna(subset=["mods"])
long = long.rename(columns={"mods": "modulo"})
units = long.groupby(["repo_id", "modulo", "janela_fixa"])
rows = []


def add(item, valor, nota=""):
    rows.append({"item": item, "valor": valor, "nota": nota})


size = units.sar.size()
add("PRs com modulo (linhas PR x modulo)", len(long))
add("unidades modulo x janela (n>=1)", len(size))
add("unidades com n>=2 PRs", int((size >= 2).sum()))
add("unidades com n>=3 PRs", int((size >= 3).sum()))
add("tamanho da unidade: mediana / media / p90 / max", f"{size.median():.0f} / {size.mean():.2f} / {size.quantile(.9):.0f} / {size.max()}")
add("% das unidades com n=2", float((size[size >= 2] == 2).mean()), "split-half com uma metade de 1 PR")

# split-half como o pipeline (n>=2 PRs, repositório com >=2 unidades elegíveis, centrado por repositório)
elig = units.sar.apply(list)
elig = elig[elig.apply(len) >= 2]
cnt = elig.groupby(level="repo_id").size()
elig = elig[elig.index.get_level_values("repo_id").map(cnt) >= 2]
repo_codes = pd.factorize(elig.index.get_level_values("repo_id"))[0]
rng = np.random.default_rng(SEED)
rs = []
for _ in range(100):
    a = np.empty(len(elig)); b = np.empty(len(elig))
    for i, v in enumerate(elig.to_numpy()):
        o = rng.permutation(len(v)); v = np.asarray(v)
        a[i], b[i] = v[o[::2]].mean(), v[o[1::2]].mean()
    c = np.bincount(repo_codes, weights=(a + b) / 2) / np.bincount(repo_codes)
    a, b = a - c[repo_codes], b - c[repo_codes]
    rs.append(np.corrcoef(a, b)[0, 1])
r = float(np.mean(rs))
add("split-half r reproduzido (media de 100 divisoes, semente 42)", r, "pipeline: 0,0715")
add("Spearman-Brown 2r/(1+r)", 2 * r / (1 + r), "pipeline: 0,1335")
add("n unidades no split-half", len(elig))

# ANOVA de uma via das unidades (SAR centrado por repositório)
d = long.copy()
d["sar_c"] = d.sar - d.groupby("repo_id").sar.transform("mean")
d["u"] = list(zip(d.repo_id, d.modulo, d.janela_fixa))
g = d.groupby("u").sar_c
k = g.size()
d = d[d.u.isin(k[k >= 2].index)]
g = d.groupby("u").sar_c
k = g.size().to_numpy(float); N = k.sum(); J = len(k)
gm = d.sar_c.mean()
msb = (k * (g.mean() - gm) ** 2).sum() / (J - 1)
msw = ((d.sar_c - g.transform("mean")) ** 2).sum() / (N - J)
k0 = (N - (k ** 2).sum() / N) / (J - 1)
icc1 = (msb - msw) / (msb + (k0 - 1) * msw)
tau2 = max(0.0, (msb - msw) / k0)
add("variancia entre unidades (tau2)", float(tau2))
add("variancia dentro da unidade (sigma2 = PR a PR)", float(msw))
add("ICC(1) por unidade (centrado por repositorio)", float(icc1), "fração da variância do SAR que é 'do módulo-janela'")
for kk in [1, 2, 3, 5, 10]:
    add(f"confiabilidade da media de {kk} PRs = k*ICC/(1+(k-1)ICC)", float(kk * icc1 / (1 + (kk - 1) * icc1)))
# sem centrar
d2 = long.copy(); d2["u"] = list(zip(d2.repo_id, d2.modulo, d2.janela_fixa))
kk2 = d2.groupby("u").sar.size(); d2 = d2[d2.u.isin(kk2[kk2 >= 2].index)]
g2 = d2.groupby("u").sar; k2 = g2.size().to_numpy(float); N2 = k2.sum(); J2 = len(k2)
msb2 = (k2 * (g2.mean() - d2.sar.mean()) ** 2).sum() / (J2 - 1)
msw2 = ((d2.sar - g2.transform("mean")) ** 2).sum() / (N2 - J2)
k02 = (N2 - (k2 ** 2).sum() / N2) / (J2 - 1)
add("ICC(1) por unidade sem centrar por repositorio", float((msb2 - msw2) / (msb2 + (k02 - 1) * msw2)))

# G8 aplicado: split_half_r (sem correção) contra 0,5
add("G8 como implementado: split_half_r >= 0,5?", "nao" if r < 0.5 else "sim", "compara r sem Spearman-Brown")
add("G8 com Spearman-Brown: 2r/(1+r) >= 0,5?", "nao" if 2 * r / (1 + r) < 0.5 else "sim")

# encolhimento realmente aplicado no RQ4
mj = pd.read_sql("select * from metricas_modulo_janela where sar_medio is not null and sar_encolhido is not null", con())
mu = d2.sar.mean()
mj["B"] = (mj.sar_encolhido - mu) / (mj.sar_medio - mu).replace(0, np.nan)
rq4 = mj[mj.n_prs >= 3]
add("RQ4: unidades (n_prs>=3)", len(rq4))
add("RQ4: fator de encolhimento B medio (1=sem encolher)", float(rq4.B.replace([np.inf, -np.inf], np.nan).median()), "mediana de (encolhido-mu)/(medio-mu)")
add("RQ4: desvio do SAR medio / do SAR encolhido", f"{rq4.sar_medio.std():.4f} / {rq4.sar_encolhido.std():.4f}")
add("RQ4: correlacao SAR medio x SAR encolhido", float(rq4.sar_medio.corr(rq4.sar_encolhido)))
add("RQ4: confiabilidade esperada da media (n medio de PRs na unidade)", float(rq4.n_prs.mean() * icc1 / (1 + (rq4.n_prs.mean() - 1) * icc1)), f"n medio = {rq4.n_prs.mean():.2f}")

out = pd.DataFrame(rows)
save(out, "02_confiabilidade.csv")
pd.set_option("display.width", 250, "display.max_colwidth", 100)
print(out.to_string(index=False))
