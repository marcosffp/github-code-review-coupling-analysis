"""Junta os resultados principais de cada conjunto de repositórios (cada um recalculado do zero).

Uso: REVARQ_VARIANTES="20:/caminho/variante_20,26:/caminho/variante_26,29:/caminho/variante_29"
"""
import os

import pandas as pd

from base import save

rows = []
for item in os.environ["REVARQ_VARIANTES"].split(","):
    nome, caminho = item.split(":", 1)
    a = os.path.join(caminho, "analise")
    r3 = pd.read_csv(os.path.join(a, "rq3_principal.csv"))
    r3 = r3[r3.termo == "sar_residual"].iloc[0]
    r4 = pd.read_csv(os.path.join(a, "rq4_principal.csv"))
    r4 = r4[r4.termo == "sar_encolhido"].iloc[0]
    pw = pd.read_csv(os.path.join(a, "poder.csv")).set_index("rq")
    cf = pd.read_csv(os.path.join(a, "confiabilidade_sar.csv"))
    cf = cf[cf.escopo == "geral"].iloc[0]
    rows.append({
        "conjunto_repos": nome,
        "rq3_n_prs": r3.n, "rq3_coef": r3.coeficiente, "rq3_ic_baixo": r3.ic95_baixo, "rq3_ic_alto": r3.ic95_alto, "rq3_p": r3.p,
        "rq3_padronizado": r3.efeito_padronizado, "rq3_pad_ic_baixo": r3.efeito_ic_baixo, "rq3_pad_ic_alto": r3.efeito_ic_alto,
        "rq4_n_unidades": r4.n, "rq4_coef": r4.coeficiente, "rq4_ic_baixo": r4.ic95_baixo, "rq4_ic_alto": r4.ic95_alto, "rq4_p": r4.p,
        "rq4_status": r4.status, "rq4_padronizado": r4.efeito_padronizado, "rq4_pad_ic_baixo": r4.efeito_ic_baixo,
        "rq4_pad_ic_alto": r4.efeito_ic_alto,
        "split_half_r": cf.split_half_r, "spearman_brown": cf.spearman_brown, "n_unidades_conf": cf.n_unidades,
    })
out = pd.DataFrame(rows)
save(out, "06_variantes_conjuntos.csv")
pd.set_option("display.width", 250, "display.float_format", lambda v: f"{v:.4g}")
print(out.T.to_string())
