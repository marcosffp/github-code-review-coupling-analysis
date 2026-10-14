"""Reúne todos os coeficientes (pipeline + verificações) numa tabela só.

Uso: REVARQ_ANALISE=/caminho/variante_29/analise  (saída do revarq-analyze do conjunto principal)
"""
import os

import pandas as pd

from base import OUT, save

A = os.environ["REVARQ_ANALISE"]
rows = []


def put(rq, classe, origem, modelo, unidade, termo, coef, ep, lo, hi, p, n, n_rep, nota=""):
    rows.append(dict(rq=rq, classe=classe, origem=origem, modelo=modelo, unidade_de_analise=unidade, termo=termo,
                     coeficiente=coef, erro_padrao=ep, ic95_baixo=lo, ic95_alto=hi, p=p, n=n, n_repos=n_rep, nota=nota))


def cell(v):
    return None if pd.isna(v) else v


# --- pipeline original (revarq-analyze, 29 repositórios)
r = pd.read_csv(os.path.join(A, "rq3_principal.csv"))
for _, x in r.iterrows():
    put("RQ3", "confirmatoria" if x.termo == "sar_residual" else "controle", "pipeline", "principal", "PR", x.termo, x.coeficiente,
        x.erro_padrao_agrupado, x.ic95_baixo, x.ic95_alto, x.p, x.n, x.n_repos)
r = pd.read_csv(os.path.join(A, "rq4_principal.csv"))
for _, x in r.iterrows():
    put("RQ4", "confirmatoria" if x.termo == "sar_encolhido" else "controle", "pipeline", "principal (misto REML)", "modulo x janela 30 d",
        x.termo, x.coeficiente, x.erro_padrao, x.ic95_baixo, x.ic95_alto, x.p, x.n, x.n_repos, f"status={x.status}")
for arq, rq, un in [("rq3_secundarias.csv", "RQ3", "PR"), ("rq3_robustez.csv", "RQ3", "PR")]:
    d = pd.read_csv(os.path.join(A, arq))
    for _, x in d.iterrows():
        if pd.isna(x.coeficiente):
            continue
        put(rq, "exploratoria", "pipeline", x.modelo, un, x.termo, x.coeficiente, x.erro_padrao_agrupado, x.ic95_baixo, x.ic95_alto, x.p, x.n, x.n_repos, str(x.status))
for arq in ["rq4_secundarias.csv", "rq4_robustez.csv"]:
    d = pd.read_csv(os.path.join(A, arq))
    for _, x in d.iterrows():
        if pd.isna(x.coeficiente):
            continue
        put("RQ4", "exploratoria", "pipeline", x.modelo, "modulo x janela 30 d", x.termo, x.coeficiente, x.erro_padrao, x.ic95_baixo, x.ic95_alto, x.p, x.n, x.n_repos, f"status={x.status}")

# --- verificações desta análise
d = pd.read_csv(os.path.join(OUT, "03_rq3_verificacoes.csv"))
for _, x in d.iterrows():
    if pd.isna(x.coeficiente) and pd.isna(x.p):
        continue
    put("RQ3", "verificacao", "03_rq3.py", f"[{x.grupo}] {x.modelo}", "PR", x.termo, cell(x.coeficiente), cell(x.erro_padrao), cell(x.ic95_baixo),
        cell(x.ic95_alto), cell(x.p), cell(x.n), cell(x.n_repos), cell(x.nota))
d = pd.read_csv(os.path.join(OUT, "04_rq4_verificacoes.csv"))
for _, x in d.iterrows():
    if pd.isna(x.coeficiente) and pd.isna(x.p):
        continue
    put("RQ4", "verificacao", "04_rq4.py", f"[{x.grupo}] {x.modelo}", "modulo x janela 30 d", "sar_encolhido", cell(x.coeficiente),
        cell(x.erro_padrao), cell(x.ic95_baixo), cell(x.ic95_alto), cell(x.p), cell(x.n), None, cell(x.nota))
d = pd.read_csv(os.path.join(OUT, "05_construtos_alternativos.csv"))
for _, x in d.iterrows():
    put("RQ3", "exploratoria", "05_construtos_alternativos.py", f"exposicao: {x.operacionalizacao}", "PR", "exposicao", x.coeficiente,
        x.erro_padrao, x.ic95_baixo, x.ic95_alto, x.p, x.n, 29, f"padronizado={x.efeito_padronizado:.3f} [{x.padronizado_ic_baixo:.3f}; {x.padronizado_ic_alto:.3f}]")
d = pd.read_csv(os.path.join(OUT, "06_variantes_conjuntos.csv"))
for _, x in d.iterrows():
    put("RQ3", "sensibilidade_conjunto", "06_variantes_conjuntos.py", f"conjunto: {x.conjunto_repos}", "PR", "sar_residual", x.rq3_coef, None,
        x.rq3_ic_baixo, x.rq3_ic_alto, x.rq3_p, x.rq3_n_prs, None, f"padronizado={x.rq3_padronizado:.3f}")
    put("RQ4", "sensibilidade_conjunto", "06_variantes_conjuntos.py", f"conjunto: {x.conjunto_repos}", "modulo x janela 30 d", "sar_encolhido",
        x.rq4_coef, None, x.rq4_ic_baixo, x.rq4_ic_alto, x.rq4_p, x.rq4_n_unidades, None, f"padronizado={x.rq4_padronizado:.3f}; status={x.rq4_status}")
out = pd.DataFrame(rows)
save(out, "tabela_coeficientes.csv")
print(len(out), "linhas")
