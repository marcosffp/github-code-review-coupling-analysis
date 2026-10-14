#!/bin/bash
S="$(cd "$(dirname "$0")" && pwd)"; cd "$S"
C=/Users/marcos/orca/workspaces/plf-es-2026-2-ti6-8508100-revisao-arquitetural/investigar/colega/revarq_P1.sqlite
BASE="nuxt__nuxt ohif__viewers honojs__hono gitpod-io__gitpod umijs__umi"
G2="matrix-org__matrix-js-sdk vuejs__core software-mansion__react-native-gesture-handler"
OUTDIR=$S/variante_20 ./rodar_limpo.sh               > $S/variante_20.log 2>&1
OUTDIR=$S/variante_29 ./rodar_limpo.sh "$C"          > $S/variante_29.log 2>&1
OUTDIR=$S/variante_26 DESCARTES="$BASE $G2" ./rodar_limpo.sh "$C" > $S/variante_26.log 2>&1
echo VARIANTES_OK
