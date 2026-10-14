#!/bin/bash
# Reproduz todas as verificações de RQ3 e RQ4 sem nova coleta.
# Requisitos: Python do projeto (statsmodels, scipy, pandas, numpy) e os SQLite consolidados
# gerados por pipeline/rodar_variantes.sh (ou por revarq-consolidate + revarq-compute-metrics).
#   REVARQ_DB       = .../variante_29/revarq_consolidado.sqlite   (conjunto principal, 29 repositórios)
#   REVARQ_ANALISE  = .../variante_29/analise                     (saída de revarq-analyze do mesmo conjunto)
#   REVARQ_VARIANTES= "20 repos:.../variante_20,26 repos:.../variante_26,29 repos:.../variante_29"
set -e
cd "$(dirname "$0")"
PY="${PY:-python}"
$PY 01_auditoria_sar.py        > resultados/01_saida.txt
$PY 02_confiabilidade.py       > resultados/02_saida.txt
$PY 03_rq3.py                  > resultados/03_saida.txt
$PY 04_rq4.py                  > resultados/04_saida.txt
$PY 05_construtos_alternativos.py > resultados/05_saida.txt
$PY 06_variantes_conjuntos.py  > resultados/06_saida.txt
$PY 07_tabela_coeficientes.py  > resultados/07_saida.txt
echo "ok: resultados em $(pwd)/resultados"
