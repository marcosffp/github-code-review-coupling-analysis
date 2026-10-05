#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# -gt 1 ]]; then
    printf 'usage: %s [path/revarq.toml]\n' "$0" >&2
    exit 2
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

member_config=''
cleanup() {
    if [[ -n "$member_config" ]]; then
        rm -f "$member_config"
    fi
}
trap cleanup EXIT

make_member_config() {
    local member=$1
    if [[ -n "$member_config" ]]; then
        rm -f "$member_config"
    fi
    member_config=$(mktemp "$config_dir/.revarq-${member}.XXXXXX.toml")
    sed -E "s/^(member[[:space:]]*=[[:space:]]*)\"P[1-6]\"/\\1\"$member\"/" \
        "$config_path" >"$member_config"
}

run_command() {
    local label=$1
    shift
    local attempt=1
    while ((attempt <= retry_limit + 1)); do
        printf '[%s] %s (attempt %d)\n' "$(date -Is)" "$label" "$attempt" | tee -a "$run_log"
        "$@" >>"$run_log" 2>&1 &
        local pid=$!
        local started=$SECONDS
        while kill -0 "$pid" 2>/dev/null; do
            printf '[%s] still running: %s (%ds)\n' \
                "$(date -Is)" "$label" "$((SECONDS - started))" | tee -a "$run_log"
            sleep 60
        done
        local status=0
        wait "$pid" || status=$?
        if ((status == 0)); then
            printf '[%s] completed: %s\n' "$(date -Is)" "$label" | tee -a "$run_log"
            return 0
        fi
        if ((status == 2)); then
            printf '[%s] configuration error; stopping: %s\n' \
                "$(date -Is)" "$label" | tee -a "$run_log" >&2
            return "$status"
        fi
        printf '[%s] failed with code %d: %s\n' \
            "$(date -Is)" "$status" "$label" | tee -a "$run_log" >&2
        ((attempt++))
    done
    printf '[%s] retries exhausted: %s\n' "$(date -Is)" "$label" | tee -a "$run_log" >&2
    return 1
}

printf '[%s] pipeline started; log: %s\n' "$(date -Is)" "$run_log" | tee -a "$run_log"
run_command 'stage 1: repository selection' \
    uv run revarq-select-repos --config "$config_path"

for member in P1 P2 P3 P4 P5 P6; do
    make_member_config "$member"
    for command in \
        revarq-collect-releases \
        revarq-check-repo \
        revarq-collect-prs \
        revarq-extract-edges \
        revarq-aggregate-coupling \
        revarq-compute-delta \
        revarq-validate; do
        run_command "$member: $command" uv run "$command" --config "$member_config"
    done
done

make_member_config P1
run_command 'stage 9: consolidation' uv run revarq-consolidate --config "$member_config"
run_command 'stage 10: metrics' uv run revarq-compute-metrics --config "$member_config"
run_command 'stage 11: analysis' uv run revarq-analyze --config "$member_config"

printf '[%s] pipeline completed\n' "$(date -Is)" | tee -a "$run_log"