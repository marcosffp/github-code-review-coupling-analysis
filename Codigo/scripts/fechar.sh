#!/usr/bin/env bash
# Fecha a coleta (documento v1.3, seções 4.5 e 8): junta os arquivos dos integrantes, calcula as
# métricas (DR, TI, AR, NR, SAR ponderado, x_k, churn, ΔI, confiabilidade), roda as análises e exporta.
# Roda na máquina que reuniu os arquivos _P1 a _P6, depois de medir.sh em cada integrante.
#
# uso: scripts/fechar.sh [caminho/revarq.toml]
#
# revarq-consolidate confere antes de gravar que todas as máquinas cobrem o prefixo global e que os
# arquivos concordam (hash da configuração científica); se recusar, nada é gravado.
#
# Variáveis de ambiente (opcionais): REVARQ_RETRIES (padrão 2).
# Log: <data_dir>/logs/fechar.log
set -Eeuo pipefail
if [[ $# -gt 1 ]]; then
    printf 'usage: %s [path/revarq.toml]\n' "$0" >&2
    exit 2
fi
source "$(dirname "$0")/_comum.sh"
v13_init "${1:-revarq.toml}"
v13_require_calendar
v13_require_window_closed
v13_stay_awake "$@"

v13_stage 'consolidation' revarq-consolidate
v13_stage 'study metrics' revarq-compute-study-metrics
v13_stage 'analysis' revarq-analyze
v13_stage 'export' revarq-export-csv
v13_say "closing completed"
