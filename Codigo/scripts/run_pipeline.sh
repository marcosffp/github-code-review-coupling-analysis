#!/usr/bin/env bash
# Executa o pipeline inteiro: etapa 1, cadeias por integrante, as etapas 9 a 11 e a exportação.
#
# Com "window_end" em [study] do revarq.toml, cada cadeia roda também as etapas da medição nova
# (collect-snapshots, define-modules, extract-snapshot-edges, extract-pr-edges,
# aggregate-module-windows e validate-diff-local) antes de revarq-validate. Sem "window_end"
# (seção ausente ou comentada), a cadeia é a do piloto, porque collect-snapshots exige a data.
# O último passo é revarq-export-csv.
#
# Variáveis de ambiente (todas opcionais):
#   REVARQ_RETRIES            tentativas extras padrão por comando (padrão 2).
#   REVARQ_SELECT_RETRIES     tentativas extras para seleção de repositórios (padrão 0).
#   REVARQ_MEMBER_JOBS        cadeias de integrante ao mesmo tempo, de 1 a 6 (padrão 1,
#                             o comportamento serial de sempre).
#   REVARQ_JOBS               se definida (1 a 32), vira "--jobs N" em cada comando de etapa,
#                             menos consolidate, compute-metrics, analyze e export-csv, que não
#                             têm unidades por repositório (export-csv nem aceita a opção).
#                             Versões antigas dos comandos não conhecem "--jobs" e o rejeitam
#                             (código 2): deixe a variável sem definir nelas.
#   REVARQ_HEARTBEAT_SECONDS  intervalo da linha "still running" (padrão 60).
#
# Logs em <data_dir>/logs: orquestrador.log (geral) e orquestrador-<Pn>.log (um por cadeia).
# Cada linha de evento é gravada com um único printf, então linhas de cadeias diferentes
# não se misturam dentro de uma mesma linha.
set -Eeuo pipefail

if [[ $# -gt 1 ]]; then
    printf 'usage: %s [path/revarq.toml]\n' "$0" >&2
    exit 2
fi

member_jobs=${REVARQ_MEMBER_JOBS-1}
if ! [[ $member_jobs =~ ^[1-6]$ ]]; then
    printf 'REVARQ_MEMBER_JOBS must be an integer from 1 to 6 (got: "%s")\n' "$member_jobs" >&2
    exit 2
fi

jobs_args=()
if [[ -n ${REVARQ_JOBS+x} ]]; then
    if ! [[ $REVARQ_JOBS =~ ^([1-9]|[12][0-9]|3[0-2])$ ]]; then
        printf 'REVARQ_JOBS must be an integer from 1 to 32 (got: "%s")\n' "$REVARQ_JOBS" >&2
        exit 2
    fi
    jobs_args=(--jobs "$REVARQ_JOBS")
fi

config_path=${1:-revarq.toml}
if [[ ! -f "$config_path" ]]; then
    printf 'configuration file not found: %s\n' "$config_path" >&2
    exit 2
fi

config_dir=$(cd "$(dirname "$config_path")" && pwd)
config_name=$(basename "$config_path")
config_path="$config_dir/$config_name"
data_dir=$(awk -F'=' '/^[[:space:]]*data_dir[[:space:]]*=/{gsub(/[" ]/, "", $2); print $2; exit}' "$config_path")
if [[ -z "$data_dir" ]]; then
    printf 'run.data_dir not found in %s\n' "$config_path" >&2
    exit 2
fi

data_path="$config_dir/$data_dir"
mkdir -p "$data_path/logs"
run_log="$data_path/logs/orquestrador.log"
retry_limit=${REVARQ_RETRIES:-2}
select_retry_limit=${REVARQ_SELECT_RETRIES:-0}
heartbeat_seconds=${REVARQ_HEARTBEAT_SECONDS:-60}
members=(P1 P2 P3 P4 P5 P6)
study_commands=(
    revarq-collect-snapshots
    revarq-define-modules
    revarq-extract-snapshot-edges
    revarq-extract-pr-edges
    revarq-aggregate-module-windows
    revarq-validate-diff-local
)
member_commands=(
    revarq-collect-releases
    revarq-check-repo
    revarq-collect-prs
    revarq-extract-edges
    revarq-aggregate-coupling
    revarq-compute-delta
)
# A medição nova só entra se "window_end" está configurado (linha não comentada).
if grep -Eq '^[[:space:]]*window_end[[:space:]]*=' "$config_path"; then
    member_commands+=("${study_commands[@]}")
fi
member_commands+=(revarq-validate)

# Estado do processo corrente. Cada cadeia roda num subshell e redefine estas variáveis.
chain_log=''
chain_config=''
current_pid=''

timestamp() {
    date -Is 2>/dev/null || date '+%Y-%m-%dT%H:%M:%S%z'
}

# emit out|err formato [args...]: uma linha com carimbo, gravada com um único printf por destino.
emit() {
    local stream=$1
    shift
    local line
    line="[$(timestamp)] $(printf "$@")"
    printf '%s\n' "$line" >>"$run_log"
    if [[ -n "$chain_log" ]]; then
        printf '%s\n' "$line" >>"$chain_log"
    fi
    if [[ $stream == err ]]; then
        printf '%s\n' "$line" >&2
    else
        printf '%s\n' "$line"
    fi
}

# Cria um arquivo de configuração temporário para o integrante e imprime o caminho.
make_member_config() {
    local member=$1
    local target
    target=$(mktemp "$config_dir/.revarq-${member}.XXXXXX.toml")
    sed -E "s/^(member[[:space:]]*=[[:space:]]*)\"P[1-6]\"/\\1\"$member\"/" \
        "$config_path" >"$target"
    printf '%s\n' "$target"
}

chain_cleanup() {
    if [[ -n "$current_pid" ]]; then
        kill "$current_pid" 2>/dev/null || true
        current_pid=''
    fi
    if [[ -n "$chain_config" ]]; then
        rm -f "$chain_config"
        chain_config=''
    fi
}

# Dispara o comando em segundo plano. Dentro de uma cadeia a saída vai para o log da cadeia
# (e também para o log geral quando as cadeias rodam em série); fora dela, para o log geral.
start_command() {
    if [[ -z "$chain_log" ]]; then
        "$@" >>"$run_log" 2>&1 &
    elif ((member_jobs == 1)); then
        "$@" > >(tee -a "$run_log" >>"$chain_log") 2>&1 &
    else
        "$@" >>"$chain_log" 2>&1 &
    fi
    current_pid=$!
}

run_command() {
    local label=$1
    shift
    local command_retry_limit=$retry_limit
    if [[ $label == 'stage 1: repository selection' ]]; then
        command_retry_limit=$select_retry_limit
    fi
    local attempt=1
    while ((attempt <= command_retry_limit + 1)); do
        emit out '%s (attempt %d)' "$label" "$attempt"
        start_command "$@"
        local pid=$current_pid
        local started=$SECONDS
        local last_beat=$SECONDS
        while kill -0 "$pid" 2>/dev/null; do
            if ((SECONDS - last_beat >= heartbeat_seconds)); then
                emit out 'still running: %s (%ds)' "$label" "$((SECONDS - started))"
                last_beat=$SECONDS
            fi
            sleep 0.1
        done
        local status=0
        wait "$pid" || status=$?
        current_pid=''
        if ((status == 0)); then
            emit out 'completed: %s' "$label"
            return 0
        fi
        if ((status == 2)); then
            emit err 'configuration error; stopping: %s' "$label"
            return "$status"
        fi
        emit err 'failed with code %d: %s' "$status" "$label"
        ((attempt++))
    done
    emit err 'retries exhausted: %s' "$label"
    return 1
}

# Corpo de uma cadeia (roda num subshell): configuração, log e limpeza próprios.
run_member_chain() {
    local member=$1
    chain_log="$data_path/logs/orquestrador-$member.log"
    trap chain_cleanup EXIT
    trap 'exit 143' INT TERM
    chain_config=$(make_member_config "$member")
    local command_name
    for command_name in "${member_commands[@]}"; do
        run_command "$member: $command_name" \
            uv run "$command_name" --config "$chain_config" \
            ${jobs_args[@]+"${jobs_args[@]}"} || return $?
    done
}

active_pids=()
active_members=()
failed_members=()
skipped_members=()
first_failure=0

# Colhe as cadeias que terminaram e registra as que falharam.
reap_finished() {
    local index status
    local -a keep_pids=() keep_members=()
    for ((index = 0; index < ${#active_pids[@]}; index++)); do
        if kill -0 "${active_pids[index]}" 2>/dev/null; then
            keep_pids+=("${active_pids[index]}")
            keep_members+=("${active_members[index]}")
            continue
        fi
        status=0
        wait "${active_pids[index]}" || status=$?
        if ((status != 0)); then
            failed_members+=("${active_members[index]}")
            if ((first_failure == 0)); then
                first_failure=$status
            fi
        fi
    done
    active_pids=(${keep_pids[@]+"${keep_pids[@]}"})
    active_members=(${keep_members[@]+"${keep_members[@]}"})
}

abort_chains() {
    local pid
    for pid in ${active_pids[@]+"${active_pids[@]}"}; do
        kill "$pid" 2>/dev/null || true
    done
    exit 130
}

# Roda as cadeias, no máximo member_jobs ao mesmo tempo. Depois da primeira falha nenhuma
# cadeia nova começa; as que estão rodando terminam.
run_member_chains() {
    local member
    for member in "${members[@]}"; do
        while ((${#active_pids[@]} >= member_jobs)); do
            reap_finished
            if ((${#active_pids[@]} >= member_jobs)); then
                sleep 0.1
            fi
        done
        reap_finished
        if ((${#failed_members[@]} > 0)); then
            skipped_members+=("$member")
            continue
        fi
        (run_member_chain "$member") &
        active_pids+=("$!")
        active_members+=("$member")
    done
    while ((${#active_pids[@]} > 0)); do
        reap_finished
        if ((${#active_pids[@]} > 0)); then
            sleep 0.1
        fi
    done
}

final_config=''
cleanup() {
    if [[ -n "$final_config" ]]; then
        rm -f "$final_config"
    fi
}
trap cleanup EXIT
trap abort_chains INT TERM

emit out 'pipeline started; log: %s' "$run_log"
run_command 'stage 1: repository selection' \
    uv run revarq-select-repos --config "$config_path" ${jobs_args[@]+"${jobs_args[@]}"}

emit out 'member chains: %d at a time; logs: %s/orquestrador-<member>.log' \
    "$member_jobs" "$data_path/logs"
run_member_chains
if ((${#failed_members[@]} > 0)); then
    emit err 'member chains failed: %s' "${failed_members[*]}"
    if ((${#skipped_members[@]} > 0)); then
        emit err 'member chains not started: %s' "${skipped_members[*]}"
    fi
    emit err 'pipeline stopped: stages 9 to 11 and the export skipped'
    exit "$first_failure"
fi

final_config=$(make_member_config P1)
run_command 'stage 9: consolidation' uv run revarq-consolidate --config "$final_config"
run_command 'stage 10: metrics' uv run revarq-compute-metrics --config "$final_config"
run_command 'stage 11: analysis' uv run revarq-analyze --config "$final_config"
run_command 'export: csv files' uv run revarq-export-csv --config "$final_config"

emit out 'pipeline completed'
