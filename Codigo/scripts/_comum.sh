#!/usr/bin/env bash
# Funções comuns de coletar.sh, medir.sh e fechar.sh (fluxo do documento v1.3). Não se executa direto.
#
# Cada script chama `v13_init <revarq.toml>` e depois `v13_stage <rótulo> <comando> [args]`.
# Uma etapa que sai com código 1 (falha numa unidade, rede, fail-fast) é repetida até
# REVARQ_RETRIES vezes (padrão 2): a retomada é idempotente. Código 2 (configuração, trava,
# Preflight) não adianta repetir e para o script.

v13_say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$v13_log" >&2; }

v13_init() {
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
    v13_log="$data_dir/logs/$(basename "$0" .sh).log"
    retry_limit=${REVARQ_RETRIES-2}
    v13_jobs=()
    if [[ -n ${REVARQ_JOBS+x} ]]; then
        if ! [[ $REVARQ_JOBS =~ ^([1-9]|[12][0-9]|3[0-2])$ ]]; then
            printf 'REVARQ_JOBS must be an integer from 1 to 32 (got: "%s")\n' "$REVARQ_JOBS" >&2
            exit 2
        fi
        v13_jobs=(--jobs "$REVARQ_JOBS")
    fi
}

# Chave ativa (não comentada) do revarq.toml, para os guardas abaixo.
v13_has_key() { grep -Eq "^[[:space:]]*$1[[:space:]]*=" "$config_path"; }

# O fluxo do documento v1.3 exige os 15 snapshots do calendário; com a grade antiga os scripts
# de medição produziriam janelas de 30 dias, que não servem às métricas.
v13_require_calendar() {
    if ! grep -Eq '^[[:space:]]*snapshot_grid[[:space:]]*=[[:space:]]*"calendar"' "$config_path"; then
        printf '%s: [study] snapshot_grid = "calendar" is required (v1.3 flow); see revarq.example.toml\n' \
            "$(basename "$0")" >&2
        exit 2
    fi
}

# A coleta real só começa com a configuração congelada (documento v1.3, 9.2 P1).
v13_require_frozen() {
    if [[ ${REVARQ_ALLOW_UNFROZEN-0} == 1 ]]; then
        return 0
    fi
    if ! v13_has_key expected_config_hash || ! v13_has_key expected_bots_hash; then
        printf '%s: configuration is not frozen; run "uv run revarq-freeze-config --write" first\n' \
            "$(basename "$0")" >&2
        printf '(REVARQ_ALLOW_UNFROZEN=1 skips this check, for tests only)\n' >&2
        exit 2
    fi
}

v13_stage() {
    local label=$1 command_name=$2 attempt=0 status
    shift 2
    while true; do
        v13_say "$label: starting (attempt $((attempt + 1)))"
        set +e
        uv run "$command_name" --config "$config_path" "$@"
        status=$?
        set -e
        case $status in
            0) v13_say "$label: completed"; return 0 ;;
            2) v13_say "$label: exit 2 (configuration, lock or Preflight); not retrying"; exit 2 ;;
            3) v13_say "$label: exit 3 (fail-fast abort, fix the defect first); not retrying"; exit 3 ;;
        esac
        attempt=$((attempt + 1))
        if ((attempt > retry_limit)); then
            v13_say "$label: exit $status after $attempt attempts; stopping"
            exit "$status"
        fi
        v13_say "$label: exit $status; retrying"
    done
}

# O computador não dorme durante a etapa: relança o script sob caffeinate (macOS) ou
# systemd-inhibit (Linux), uma vez só (REVARQ_AWAKE marca o relançamento).
v13_stay_awake() {
    [[ -z ${REVARQ_AWAKE-} ]] || return 0
    if command -v caffeinate >/dev/null 2>&1; then
        REVARQ_AWAKE=1 exec caffeinate -dimsu "$0" "$@"
    elif command -v systemd-inhibit >/dev/null 2>&1; then
        REVARQ_AWAKE=1 exec systemd-inhibit --what=idle:sleep --why="revarq" "$0" "$@"
    fi
}
