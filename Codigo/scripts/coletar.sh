#!/usr/bin/env bash
# Coleta do funil v1.3 sem ninguém olhando: roda revarq-select-repos e recomeça sozinho se parar.
#
# uso: scripts/coletar.sh [caminho/revarq.toml]
#
# O que resolve, para quem minera no próprio computador:
#   - o computador não dorme durante a coleta (caffeinate no macOS, systemd-inhibit no Linux);
#   - se o comando sai com código 1 (fail-fast, rede caída por muito tempo, falha numa unidade),
#     espera um pouco e retoma de onde parou: a retomada é idempotente e as respostas já
#     buscadas estão no cache em brutos/, então nada é cobrado de novo da cota;
#   - código 2 (configuração, trava da pasta de dados, Preflight) não adianta repetir: para.
#
# Variáveis de ambiente (opcionais):
#   REVARQ_MAX_RESTARTS   reinícios seguidos sem avanço antes de desistir (padrão 12).
#   REVARQ_FIRST_WAIT     espera antes do primeiro reinício, em segundos (padrão 120); dobra a
#                         cada reinício seguido sem avanço, até 1800.
#   REVARQ_JOBS           vira "--jobs N" (padrão: o de [run] jobs; 0 no toml = automático).
#   REVARQ_SKIP_PREFLIGHT 1 pula o revarq-preflight que roda uma vez antes da coleta.
#   REVARQ_ALLOW_UNFROZEN 1 deixa rodar sem expected_config_hash/expected_bots_hash (só para testes).
#   REVARQ_ALLOW_EARLY    1 deixa coletar antes do corte da janela (só testes).
#   REVARQ_BUILD_LIST     1 deixa montar a lista por conta própria (só testes e rodadas de reserva);
#                         o normal é scripts/lista_r1.py install <pasta de dados> (lista oficial).
#
# "Avanço" = o número de linhas de candidatos_decisao cresceu desde a tentativa anterior.
# Log: <data_dir>/logs/coletar.log
set -Eeuo pipefail

config_path=${1:-revarq.toml}
if [[ ! -f "$config_path" ]]; then
    printf 'configuration file not found: %s\n' "$config_path" >&2
    exit 2
fi
config_path=$(cd "$(dirname "$config_path")" && pwd)/$(basename "$config_path")
data_dir=$(awk -F'=' '/^[[:space:]]*data_dir[[:space:]]*=/{gsub(/[" ]/, "", $2); print $2; exit}' "$config_path")
if [[ -z "$data_dir" ]]; then
    printf 'run.data_dir not found in %s\n' "$config_path" >&2
    exit 2
fi
case $data_dir in
    /*) ;;
    *) data_dir=$(dirname "$config_path")/$data_dir ;;
esac
mkdir -p "$data_dir/logs"
log="$data_dir/logs/coletar.log"

max_restarts=${REVARQ_MAX_RESTARTS-12}
wait_seconds=${REVARQ_FIRST_WAIT-120}
jobs_args=()
if [[ -n ${REVARQ_JOBS+x} ]]; then
    jobs_args=(--jobs "$REVARQ_JOBS")
fi

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$log" >&2; }

decided() {
    # linhas gravadas de decisão (SQLite ou CSV); 0 se ainda não existe
    local total=0 file
    for file in "$data_dir"/dados/candidatos_decisao_*.csv; do
        [[ -f $file ]] && total=$((total + $(wc -l <"$file")))
    done
    for file in "$data_dir"/revarq_*.sqlite; do
        [[ -f $file ]] && command -v sqlite3 >/dev/null 2>&1 &&
            total=$((total + $(sqlite3 "$file" 'select count(*) from candidatos_decisao' 2>/dev/null || echo 0)))
    done
    printf '%s' "$total"
}

source "$(dirname "$0")/_comum.sh"
# A coleta real exige a configuração congelada (hash em [preflight]) e o calendário v1.3.
v13_require_frozen
v13_require_calendar
v13_require_official_list
v13_require_window_closed

keep_awake=()
if command -v caffeinate >/dev/null 2>&1; then
    keep_awake=(caffeinate -dimsu)
elif command -v systemd-inhibit >/dev/null 2>&1; then
    keep_awake=(systemd-inhibit --what=idle:sleep --why="revarq collection")
fi

# Preflight (documento v1.3, 9.1): ambiente, contas, cotas, configuração congelada. Código 2 aborta.
if [[ ${REVARQ_SKIP_PREFLIGHT-0} != 1 ]]; then
    say "running revarq-preflight"
    if ! uv run revarq-preflight --config "$config_path"; then
        say "preflight failed; nothing was collected"
        exit 2
    fi
fi

restarts=0
before=$(decided)
while true; do
    say "starting revarq-select-repos (restarts without progress: $restarts of $max_restarts)"
    set +e
    ${keep_awake[@]+"${keep_awake[@]}"} uv run revarq-select-repos --config "$config_path" \
        ${jobs_args[@]+"${jobs_args[@]}"}
    status=$?
    set -e
    case $status in
        0) say "collection finished (exit 0)"; exit 0 ;;
        2) say "exit 2: configuration, data-directory lock or Preflight problem; not retrying"; exit 2 ;;
        3) say "exit 3: fail-fast abort (same technical defect repeating); fix it before resuming"; exit 3 ;;
    esac
    after=$(decided)
    if (( after > before )); then
        restarts=0
        wait_seconds=${REVARQ_FIRST_WAIT-120}
    else
        restarts=$((restarts + 1))
    fi
    before=$after
    if (( restarts > max_restarts )); then
        say "exit $status with no progress in $max_restarts restarts; giving up"
        exit "$status"
    fi
    say "exit $status; resuming in ${wait_seconds}s"
    sleep "$wait_seconds"
    wait_seconds=$(( wait_seconds * 2 > 1800 ? 1800 : wait_seconds * 2 ))
done
