# Análise das RQ3 e RQ4 (TypeScript) sem nova coleta

Leia nesta ordem: `DIAGNOSTICO.md` (o que foi investigado e as decisões), `TEXTO_RESULTADOS_RQ3_RQ4.md` (texto do
relatório), `TABELA_COMPARATIVA.md`, `REGISTRO_VERIFICACOES.md`. Os números estão em `resultados/`.

- `resultados/pipeline_29_repos/`: saída original do `revarq-analyze` (preservada).
- `resultados/tabela_coeficientes.csv`: todos os coeficientes, ICs, p, n e unidade de análise.
- `base.py` e `01` a `07`: scripts de análise (somente leitura do SQLite).
- `pipeline/rodar_limpo.sh` e `rodar_variantes.sh`: reconstroem as bases consolidadas dos conjuntos de 20, 26 e 29
  repositórios a partir do P3 e do `revarq_P1.sqlite` do colega (aplicam a regra D-A e os descartes).
- `run_all.sh`: reproduz tudo.
