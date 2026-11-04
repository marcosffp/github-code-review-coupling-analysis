# Lista oficial de candidatos da R1 (2026-10-24)

Esta é a **lista única** de candidatos que todos os integrantes usam (documento v1.3, 5.2 e 4.5). A posição global de cada repositório na ordem do sorteio depende da lista inteira; se cada máquina montasse a sua, em horas diferentes, as posições não bateriam e o prefixo global (4.5) não fecharia. Por isso a lista é gerada **uma vez** e distribuída por este repositório.

## O que fazer (cada integrante, uma vez, antes de coletar)

Dentro de `Codigo/`, com o `revarq.toml` já copiado de `revarq.v13.toml` e o `data_dir` ajustado:

```bash
python3 scripts/lista_r1.py install ../dados_coleta     # a pasta é o run.data_dir do seu revarq.toml
python3 scripts/lista_r1.py check   ../dados_coleta     # deve imprimir "is the official list (3a3ac6ed5d34)"
```

- `install` copia `lista_r1_2026-10-24.sqlite` para `<data_dir>/revarq_2026-10-24.sqlite`, depois de conferir o `sha256` do arquivo. Se já existir uma lista **diferente** nessa pasta, recusa e não sobrescreve (apague a pasta de dados de teste ou escolha outra).
- `scripts/coletar.sh` roda o `check` sozinho e **recusa coletar** sem a lista oficial (código 2). Não monte a lista por conta própria: `REVARQ_BUILD_LIST=1` existe só para testes e para abrir uma rodada de reserva (R2/R3).
- O programa nunca consulta o GitHub de novo para listar quando a lista da data já existe (`candidate list: reusing the saved one (161531 entries)` no log).

## Conferência

| Arquivo | O que é | sha256 |
|---|---|---|
| `lista_r1_2026-10-24.sqlite` | o arquivo da lista (`SHA256SUMS`) | `65e5a154a086f13158359718937687ecba0a24712e41bb834c2d083e568419b2` |
| conteúdo (`CONTEUDO_SHA256`) | as linhas `repo_id,linguagem` em ordem; não muda quando o SQLite reescreve o arquivo | `3a3ac6ed5d349dbe4545c7341e923a5b5804dad5329f3013d99354c3c848987c` |

Também dá para conferir à mão: `shasum -a 256 lista_r1_2026-10-24.sqlite` (deve dar o primeiro valor, no arquivo do repositório antes de instalar).

## Como foi gerada

- **Consulta (rodada R1):** linguagem TypeScript ou Python, `stars >= 50` (sem limite superior), `fork:false`, `pushed >= 2023-07-01`, criado até 2026-10-24, sem filtrar arquivado nem template. Faixas de data de criação subdividem o que passa de 1.000 resultados por consulta.
- **Exclusões (H-5):** os 46 repositórios de `Artefatos/repos_antigos.csv` ficam fora (conferido: nenhum está na lista).
- **Tamanho:** 161.531 repositórios únicos, 51.039 TypeScript e 110.492 Python.
- **Gerada em** 2026-10-17, das 13:41 às 14:19 UTC (37 min, 3.155 requisições, 6 contas, 0 retries, 0 esperas de limite), com `revarq.v13.toml` (`list_min_stars = 50`) e o código desta branch (listagem em paralelo). O nome da data (2026-10-24) é o do corte do estudo (`list_dates`), não o dia da geração.
- **Diferença para a contagem anunciada pela API:** as sondagens somavam 161.557 (51.053 TS e 110.504 Python); a lista tem 26 a menos (14 TS e 12 Python), por repositórios que mudaram durante os 37 minutos ou repetições nas bordas das faixas. A lista salva é a que vale: o GitHub não devolve resultado idêntico em duas consultas.

## Quando refazer

Só por decisão registrada do grupo. Refazer muda as posições de todos. As rodadas de reserva R2 e R3 não substituem esta: entram como uma data nova em `list_dates`, com `list_min_stars` e `list_max_stars` próprios.
