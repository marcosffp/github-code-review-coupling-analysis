#!/usr/bin/env fish
# Executa o pipeline inteiro: etapa 1, cadeias por integrante, as etapas 9 a 11 e a exportação.
#
# Com "window_end" em [study] do revarq.toml, cada cadeia roda também as etapas da medição nova
# (collect-snapshots, define-modules, extract-snapshot-edges, extract-pr-edges,
# aggregate-module-windows e validate-diff-local) antes de revarq-validate. Sem "window_end"
# (seção ausente ou comentada), a cadeia é a do piloto, porque collect-snapshots exige a data.
# O último passo é revarq-export-csv.
#
# Variáveis de ambiente (todas opcionais):
#   REVARQ_RETRIES            tentativas extras por comando (padrão 2).
#   REVARQ_SELECT_RETRIES     tentativas extras para seleção de repositórios (padrão 0).
#   REVARQ_MEMBER_JOBS        cadeias de integrante ao mesmo tempo, de 1 a 6 (padrão 1,
#                             o comportamento serial de sempre). Com mais de 1, cada cadeia
#                             roda num processo fish filho deste mesmo script.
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
#
# REVARQ_CHAIN_MEMBER e REVARQ_CHAIN_STATUS_FILE são internas: o script as usa para se
# chamar a si mesmo e rodar a cadeia de um só integrante. Não as defina à mão.

if test (count $argv) -gt 1
    printf 'usage: %s [path/revarq.toml]\n' (status filename) >&2
    exit 2
end

set member_jobs 1
if set -q REVARQ_MEMBER_JOBS
    set member_jobs "$REVARQ_MEMBER_JOBS"
end
if not string match -qr '^[1-6]$' -- "$member_jobs"
    printf 'REVARQ_MEMBER_JOBS must be an integer from 1 to 6 (got: "%s")\n' "$member_jobs" >&2
    exit 2
end

set jobs_args
if set -q REVARQ_JOBS
    if not string match -qr '^([1-9]|[12][0-9]|3[0-2])$' -- "$REVARQ_JOBS"
        printf 'REVARQ_JOBS must be an integer from 1 to 32 (got: "%s")\n' "$REVARQ_JOBS" >&2
        exit 2
    end
    set jobs_args --jobs "$REVARQ_JOBS"
end

set config_path revarq.toml
if test (count $argv) -eq 1
    set config_path $argv[1]
end

if not test -f "$config_path"
    printf 'configuration file not found: %s\n' "$config_path" >&2
    exit 2
end

if not set -q GITHUB_TOKENS; or test -z "$GITHUB_TOKENS"
    printf 'GITHUB_TOKENS is not set; export one or more GitHub tokens first\n' >&2
    exit 2
end

set config_dir (cd (dirname -- "$config_path") && pwd)
set config_name (basename -- "$config_path")
set config_path "$config_dir/$config_name"
set script_dir (cd (dirname -- (status filename)) && pwd)
set script_file "$script_dir/"(basename -- (status filename))
set data_dir_match (string match -r '^[[:space:]]*data_dir[[:space:]]*=[[:space:]]*"([^"]+)"' <"$config_path")
set data_dir $data_dir_match[2]
if test (count $data_dir) -eq 0
    printf 'run.data_dir not found in %s\n' "$config_path" >&2
    exit 2
end

set data_path "$config_dir/$data_dir"
mkdir -p "$data_path/logs"
set run_log "$data_path/logs/orquestrador.log"
set retry_limit 2
if set -q REVARQ_RETRIES
    set retry_limit $REVARQ_RETRIES
end
set select_retry_limit 0
if set -q REVARQ_SELECT_RETRIES
    set select_retry_limit $REVARQ_SELECT_RETRIES
end
set heartbeat_seconds 60
if set -q REVARQ_HEARTBEAT_SECONDS
    set heartbeat_seconds $REVARQ_HEARTBEAT_SECONDS
end

set members P1 P2 P3 P4 P5 P6
set study_commands \
    revarq-collect-snapshots \
    revarq-define-modules \
    revarq-extract-snapshot-edges \
    revarq-extract-pr-edges \
    revarq-aggregate-module-windows \
    revarq-validate-diff-local
set member_commands \
    revarq-collect-releases \
    revarq-check-repo \
    revarq-collect-prs \
    revarq-extract-edges \
    revarq-aggregate-coupling \
    revarq-compute-delta
# A medição nova só entra se "window_end" está configurado (linha não comentada).
if string match -qr '^[[:space:]]*window_end[[:space:]]*=' <"$config_path"
    set -a member_commands $study_commands
end
set -a member_commands revarq-validate

# Estado do processo corrente. Cada cadeia (processo filho) tem o seu próprio.
set -g chain_log ''
set -g member_config ''
set -g temp_files

function cleanup --on-event fish_exit
    if test -n "$member_config"
        rm -f "$member_config"
    end
    for temp_file in $temp_files
        rm -f "$temp_file"
    end
end

function timestamp
    date -Is 2>/dev/null; or date '+%Y-%m-%dT%H:%M:%S%z'
end

# emit out|err formato [args...]: uma linha com carimbo, gravada com um único printf por destino.
function emit
    set -l stream $argv[1]
    set -l fmt $argv[2]
    set -e argv[1]
    set -e argv[1]
    set -l line "["(timestamp)"] "(printf $fmt $argv)
    printf '%s\n' "$line" >>"$run_log"
    if test -n "$chain_log"
        printf '%s\n' "$line" >>"$chain_log"
    end
    if test "$stream" = err
        printf '%s\n' "$line" >&2
    else
        printf '%s\n' "$line"
    end
end

function make_member_config
    set -l member $argv[1]
    if test -n "$member_config"
        rm -f "$member_config"
    end
    set -g member_config (mktemp "$config_dir/.revarq-$member.XXXXXX.toml")
    sed -E "s/^(member[[:space:]]*=[[:space:]]*)\"P[1-6]\"/\\1\"$member\"/" \
        "$config_path" >"$member_config"
end

# Roda o comando num "sh" que grava o código de saída em um arquivo; assim o código não depende
# da semântica do "wait" do fish. Dentro de uma cadeia a saída vai para o log da cadeia (e
# também para o log geral quando as cadeias rodam em série); fora dela, para o log geral.
function launch_command
    set -l status_file $argv[1]
    set -e argv[1]
    set -l wrapper 'f=$1; shift; "$@"; printf "%s\n" "$?" >"$f"'
    if test -z "$chain_log"
        sh -c $wrapper sh $status_file $argv >>"$run_log" 2>&1 &
    else if test $member_jobs -eq 1
        sh -c $wrapper sh $status_file $argv 2>&1 | tee -a "$run_log" >>"$chain_log" &
    else
        sh -c $wrapper sh $status_file $argv >>"$chain_log" 2>&1 &
    end
end

function run_command
    set -l label $argv[1]
    set -e argv[1]
    set -l command_retry_limit $retry_limit
    if test "$label" = 'stage 1: repository selection'
        set command_retry_limit $select_retry_limit
    end
    set -l attempt 1
    while test $attempt -le (math $command_retry_limit + 1)
        emit out '%s (attempt %d)' "$label" $attempt
        set -l status_file (mktemp "$config_dir/.revarq-status.XXXXXX")
        set -ga temp_files $status_file
        launch_command $status_file $argv
        set -l pid $last_pid
        set -l started (date +%s)
        set -l last_beat $started
        while kill -0 $pid 2>/dev/null
            set -l now (date +%s)
            if test (math $now - $last_beat) -ge $heartbeat_seconds
                emit out 'still running: %s (%ds)' "$label" (math $now - $started)
                set last_beat $now
            end
            sleep 0.1
        end
        set -l exit_status 1
        if test -s "$status_file"
            set exit_status (string trim <"$status_file")
        end
        rm -f "$status_file"
        if test $exit_status -eq 0
            emit out 'completed: %s' "$label"
            return 0
        end
        if test $exit_status -eq 2
            emit err 'configuration error; stopping: %s' "$label"
            return $exit_status
        end
        emit err 'failed with code %d: %s' $exit_status "$label"
        set attempt (math $attempt + 1)
    end
    emit err 'retries exhausted: %s' "$label"
    return 1
end

function run_required
    run_command $argv
    set -l exit_status $status
    if test $exit_status -ne 0
        emit err 'pipeline stopped after failure'
        exit $exit_status
    end
end

# Cadeia de um integrante: configuração temporária e log próprios; a limpeza é do próprio
# processo (serial) ou do processo filho (paralelo).
function run_member_chain
    set -l member $argv[1]
    set -g chain_log "$data_path/logs/orquestrador-$member.log"
    make_member_config $member
    set -l chain_status 0
    for command_name in $member_commands
        run_command "$member: $command_name" uv run $command_name --config "$member_config" $jobs_args
        set chain_status $status
        if test $chain_status -ne 0
            break
        end
    end
    rm -f "$member_config"
    set -g member_config ''
    set -g chain_log ''
    return $chain_status
end

function preflight
    for executable in git npx
        if not command -q $executable
            emit err 'missing executable: %s' "$executable"
            exit 2
        end
    end
end

set -g active_pids
set -g active_members
set -g active_files
set -g failed_members
set -g skipped_members
set -g first_failure 0

# Colhe as cadeias paralelas que terminaram e registra as que falharam.
function reap_chains
    set -l keep_pids
    set -l keep_members
    set -l keep_files
    for index in (seq (count $active_pids))
        set -l pid $active_pids[$index]
        set -l member $active_members[$index]
        set -l file $active_files[$index]
        if not test -s "$file"; and kill -0 $pid 2>/dev/null
            set -a keep_pids $pid
            set -a keep_members $member
            set -a keep_files $file
            continue
        end
        set -l code 1
        if test -s "$file"
            set code (string trim <"$file")
        end
        rm -f "$file"
        if test $code -ne 0
            set -ga failed_members $member
            if test $first_failure -eq 0
                set -g first_failure $code
            end
        end
    end
    set -g active_pids $keep_pids
    set -g active_members $keep_members
    set -g active_files $keep_files
end

# Dispara a cadeia do integrante num processo fish filho que roda este mesmo script.
function launch_chain
    set -l member $argv[1]
    set -l status_file (mktemp "$config_dir/.revarq-chain-$member.XXXXXX")
    set -ga temp_files $status_file
    env REVARQ_CHAIN_MEMBER=$member REVARQ_CHAIN_STATUS_FILE=$status_file \
        fish "$script_file" "$config_path" &
    set -ga active_pids $last_pid
    set -ga active_members $member
    set -ga active_files $status_file
end

# No máximo member_jobs cadeias ao mesmo tempo. Depois da primeira falha nenhuma cadeia nova
# começa; as que estão rodando terminam.
function run_parallel_chains
    for member in $members
        while test (count $active_pids) -ge $member_jobs
            reap_chains
            if test (count $active_pids) -ge $member_jobs
                sleep 0.1
            end
        end
        reap_chains
        if test (count $failed_members) -gt 0
            set -ga skipped_members $member
            continue
        end
        launch_chain $member
    end
    while test (count $active_pids) -gt 0
        reap_chains
        if test (count $active_pids) -gt 0
            sleep 0.1
        end
    end
end

# Modo interno: uma cadeia só, chamada por launch_chain.
if set -q REVARQ_CHAIN_MEMBER
    run_member_chain $REVARQ_CHAIN_MEMBER
    set -l chain_status $status
    if set -q REVARQ_CHAIN_STATUS_FILE
        echo $chain_status >"$REVARQ_CHAIN_STATUS_FILE"
    end
    exit $chain_status
end

emit out 'pipeline started; log: %s' "$run_log"
preflight
run_required 'stage 1: repository selection' \
    uv run revarq-select-repos --config "$config_path" $jobs_args

emit out 'member chains: %d at a time; logs: %s/orquestrador-<member>.log' \
    $member_jobs "$data_path/logs"
if test $member_jobs -eq 1
    for member in $members
        run_member_chain $member
        set -l chain_status $status
        if test $chain_status -ne 0
            emit err 'member chains failed: %s' $member
            emit err 'pipeline stopped: stages 9 to 11 and the export skipped'
            exit $chain_status
        end
    end
else
    run_parallel_chains
    if test (count $failed_members) -gt 0
        emit err 'member chains failed: %s' (string join ' ' $failed_members)
        if test (count $skipped_members) -gt 0
            emit err 'member chains not started: %s' (string join ' ' $skipped_members)
        end
        emit err 'pipeline stopped: stages 9 to 11 and the export skipped'
        exit $first_failure
    end
end

make_member_config P1
run_required 'stage 9: consolidation' uv run revarq-consolidate --config "$member_config"
run_required 'stage 10: metrics' uv run revarq-compute-metrics --config "$member_config"
run_required 'stage 11: analysis' uv run revarq-analyze --config "$member_config"
run_required 'export: csv files' uv run revarq-export-csv --config "$member_config"

emit out 'pipeline completed'
