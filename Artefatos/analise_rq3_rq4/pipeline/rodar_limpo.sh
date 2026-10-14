#!/bin/bash
# Rodada limpa: copia as bases (P3 + P1 do colega, se existir), aplica D-A e descartes, consolida e calcula.
# Uso: rodar_limpo.sh [caminho/revarq_P1.sqlite]   (descartes: DESCARTES="a__b c__d" para sobrescrever)
set -e
S="$(cd "$(dirname "$0")" && pwd)"; D=$S/ts_downstream; P="${OUTDIR:-$S/rodada_limpa}"
BIN=~/Developer/plf-es-2026-2-ti6-8508100-revisao-arquitetural/Codigo/.venv/bin
export PYTHONPATH="$D/code/Codigo/src"
DESCARTES="${DESCARTES:-nuxt__nuxt ohif__viewers honojs__hono gitpod-io__gitpod umijs__umi}"
rm -rf "$P"; mkdir -p "$P/logs"
sqlite3 "$D/revarq_P3.sqlite" "pragma wal_checkpoint(truncate)" >/dev/null
sqlite3 "$D/revarq_P3.sqlite" ".backup $P/revarq_P3.sqlite"
[ -n "$1" ] && sqlite3 "$1" ".backup $P/revarq_P1.sqlite"
sed "s#^data_dir = .*#data_dir = \"$P\"#" "$D/revarq.toml" > "$P/revarq.toml"; cp "$D/repos_excluidos.csv" "$P/"
# repos presentes nas duas bases: fica a cópia de P3 (amostra de diff-local maior), sai a de P1
if [ -f "$P/revarq_P1.sqlite" ]; then
  SOBREP=$(comm -12 <(sqlite3 "$P/revarq_P1.sqlite" "select repo_id from repos order by 1") <(sqlite3 "$P/revarq_P3.sqlite" "select repo_id from repos order by 1"))
  echo "sobreposicao P1/P3 (removida de P1): $(echo $SOBREP | tr '\n' ' ')"
  for r in $SOBREP; do
    for t in $(sqlite3 "$P/revarq_P1.sqlite" "select name from sqlite_master where type='table'"); do
      sqlite3 "$P/revarq_P1.sqlite" "pragma table_info($t)" | cut -d'|' -f2 | grep -qx repo_id && sqlite3 "$P/revarq_P1.sqlite" "delete from $t where repo_id='$r'"
    done
  done
fi
for db in "$P"/revarq_P*.sqlite; do
  in=$(printf "'%s'," $DESCARTES); in=${in%,}
  sqlite3 "$db" "delete from repos where repo_id in ($in);"
  for t in pr_arquivos reviews comentarios_inline comentarios_conversa commits_pr delta_pr pr_arestas diff_local; do
    sqlite3 "$db" "delete from $t where exists (select 1 from pr_dados p where p.truncado=1 and p.repo_id=$t.repo_id and p.pr_id=$t.pr_id);"
  done
  echo "$(basename $db): truncados excluidos = $(sqlite3 "$db" "select count(*) from pr_dados where truncado=1")"
  sqlite3 "$db" "select repo_id, count(*) from pr_dados where truncado=1 group by 1"
  sqlite3 "$db" "delete from pr_dados where truncado=1;"
done
cd "$P"
for c in aggregate-module-windows export-csv consolidate compute-metrics analyze; do
  f=""; [ $c = aggregate-module-windows ] && f=--force
  "$BIN/revarq-$c" --config revarq.toml $f > logs/$c.out 2>&1 && echo "$c ok: $(tail -1 logs/$c.out)" || { echo "$c FALHOU"; tail -5 logs/$c.out; exit 1; }
done
echo "Resultados em $P/analise"
