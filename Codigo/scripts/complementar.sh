#!/usr/bin/env bash
# Completa a coleta que começou antes do corte (documento v1.3, 6.2; H-8): roda DEPOIS do corte.
#
# uso: scripts/complementar.sh [caminho/revarq.toml]
#
# Refaz a avaliação de todos os candidatos (revarq-select-repos --force). O que foi obtido antes do
# corte e cobre a janela do estudo (contagem e coleta de PRs, medição de estrutura, as consultas
# "merged:A..B" e "history(until: B)" com B depois do instante da busca) vence quando o corte passa e
# é buscado de novo; o resto vem do cache (janelas que terminam antes do instante da busca, PRs já
# integrados, metadados) e não gasta cota. As decisões são refeitas com os dados do corte, então um
# candidato recusado antes por pouco pode passar, e o prefixo global é recalculado.
#
# Rode depois de coletar.sh (que pode ter começado antes do corte) e antes de medir.sh e fechar.sh.
# Variáveis de ambiente (opcionais): REVARQ_RETRIES (padrão 2), REVARQ_JOBS.
# Log: <data_dir>/logs/complementar.log
set -Eeuo pipefail
if [[ $# -gt 1 ]]; then
    printf 'usage: %s [path/revarq.toml]\n' "$0" >&2
    exit 2
fi
source "$(dirname "$0")/_comum.sh"
v13_init "${1:-revarq.toml}"
v13_require_frozen
v13_require_calendar
v13_require_official_list
v13_require_window_closed
v13_stay_awake "$@"

v13_stage 'complement' revarq-select-repos --force ${v13_jobs[@]+"${v13_jobs[@]}"}
v13_say "complement completed"
