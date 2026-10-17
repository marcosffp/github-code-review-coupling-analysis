#!/usr/bin/env bash
# Mede a estrutura dos repositórios aprovados deste integrante (documento v1.3, seção 3.7, etapa 5):
# os 15 snapshots do calendário de 90 dias, o layout de módulos congelado no final e as arestas de
# cada snapshot. Roda em cada máquina, depois de coletar.sh (revarq-select-repos).
#
# uso: scripts/medir.sh [caminho/revarq.toml]
#
# Variáveis de ambiente (opcionais):
#   REVARQ_RETRIES   tentativas extras por etapa (padrão 2).
#   REVARQ_JOBS      vira "--jobs N" (1 a 32).
#
# Exige [study] snapshot_grid = "calendar". Log: <data_dir>/logs/medir.log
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

v13_stage 'snapshots' revarq-collect-snapshots ${v13_jobs[@]+"${v13_jobs[@]}"}
v13_stage 'modules' revarq-define-modules ${v13_jobs[@]+"${v13_jobs[@]}"}
v13_stage 'snapshot edges' revarq-extract-snapshot-edges ${v13_jobs[@]+"${v13_jobs[@]}"}
v13_say "measurement completed"
