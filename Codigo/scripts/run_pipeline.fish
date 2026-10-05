#!/usr/bin/env fish

if test (count $argv) -gt 1
    printf 'usage: %s [path/revarq.toml]\n' $argv[0] >&2
    exit 2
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

set member_config ''
function cleanup --on-event fish_exit
    if test -n "$member_config"
        rm -f "$member_config"
    end
end

function make_member_config
    set -l member $argv[1]
    if test -n "$member_config"
        rm -f "$member_config"
    end
    set member_config (mktemp "$config_dir/.revarq-$member.XXXXXX.toml")
    sed -E "s/^(member[[:space:]]*=[[:space:]]*)\"P[1-6]\"/\\1\"$member\"/" \
        "$config_path" >"$member_config"
end

function run_command
    set -l label $argv[1]
    set -e argv[1]
    set -l attempt 1
    while test $attempt -le (math $retry_limit + 1)
        printf '[%s] %s (attempt %d)\n' (date -Is) "$label" $attempt | tee -a "$run_log"
        command $argv >>"$run_log" 2>&1 &
        set -l pid $last_pid
        set -l started (date +%s)
        while kill -0 $pid 2>/dev/null
            set -l elapsed (math (date +%s) - $started)
            printf '[%s] still running: %s (%ds)\n' \
                (date -Is) "$label" $elapsed | tee -a "$run_log"
            sleep 60
        end
        wait $pid
        set -l exit_status $status
        if test $exit_status -eq 0
            printf '[%s] completed: %s\n' (date -Is) "$label" | tee -a "$run_log"
            return 0
        end
        if test $exit_status -eq 2
            printf '[%s] configuration error; stopping: %s\n' \
                (date -Is) "$label" | tee -a "$run_log" >&2
            return $exit_status
        end
        printf '[%s] failed with code %d: %s\n' \
            (date -Is) $exit_status "$label" | tee -a "$run_log" >&2
        set attempt (math $attempt + 1)
    end
    printf '[%s] retries exhausted: %s\n' (date -Is) "$label" | tee -a "$run_log" >&2
    return 1
end

function run_required
    run_command $argv
    set -l exit_status $status
    if test $exit_status -ne 0
        printf '[%s] pipeline stopped after failure\n' (date -Is) | tee -a "$run_log" >&2
        exit $exit_status
    end
end

function require_rosters
    for member in P1 P2 P3 P4 P5 P6
        set -l roster "$data_path/dados/repos_$member.csv"
        if not test -s "$roster"
            printf '[%s] missing roster: %s\n' (date -Is) "$roster" | tee -a "$run_log" >&2
            printf '[%s] pipeline stopped: selection did not produce all six rosters\n' \
                (date -Is) | tee -a "$run_log" >&2
            exit 1
        end
    end
end

function preflight
    set -l depends_jar (uv run python -c 'import sys, tomllib; from pathlib import Path; p=Path(sys.argv[1]); c=tomllib.loads(p.read_text()); print((p.parent / c["extractors"]["depends_jar"]).resolve())' "$config_path")
    if test $status -ne 0; or test (count $depends_jar) -eq 0
        printf '[%s] could not read extractors.depends_jar\n' (date -Is) | tee -a "$run_log" >&2
        exit 2
    end
    if not test -f "$depends_jar"
        printf '[%s] missing Depends JAR: %s\n' (date -Is) "$depends_jar" | tee -a "$run_log" >&2
        printf 'download Depends v0.9.7 and update extractors.depends_jar before retrying\n' >&2
        exit 2
    end
    for executable in git java npx
        if not command -q $executable
            printf '[%s] missing executable: %s\n' (date -Is) "$executable" | tee -a "$run_log" >&2
            exit 2
        end
    end
end

printf '[%s] pipeline started; log: %s\n' (date -Is) "$run_log" | tee -a "$run_log"
preflight
run_required 'stage 1: repository selection' \
    uv run revarq-select-repos --config "$config_path"
require_rosters

for member in P1 P2 P3 P4 P5 P6
    make_member_config $member
    for command_name in \
        revarq-collect-releases \
        revarq-check-repo \
        revarq-collect-prs \
        revarq-extract-edges \
        revarq-aggregate-coupling \
        revarq-compute-delta \
        revarq-validate
        run_required "$member: $command_name" uv run $command_name --config "$member_config"
    end
end

make_member_config P1
run_required 'stage 9: consolidation' uv run revarq-consolidate --config "$member_config"
run_required 'stage 10: metrics' uv run revarq-compute-metrics --config "$member_config"
run_required 'stage 11: analysis' uv run revarq-analyze --config "$member_config"

printf '[%s] pipeline completed\n' (date -Is) | tee -a "$run_log"