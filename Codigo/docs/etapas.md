# Etapas

Esta página descreve cada uma das 11 etapas do piloto, as seis etapas da medição nova (Plano 10) e o comando de exportação: o que faz, o comando, o que lê e escreve e as decisões do plano piloto que aplica. As etapas 10 (métricas) e 11 (análise) também têm a parte do protocolo (Plano 11: SAR por ranks, tabelas `metricas_pr_sar` e `metricas_modulo_janela` e as análises RQ1 a RQ4 novas), descrita nas seções delas. Tudo aqui foi conferido no código. Voltar para o [README](../README.md). O que a coleta corrigida muda em relação ao piloto, como começar um `data_dir` novo e o que ainda está em aberto estão resumidos em [mudanças da coleta](mudancas_da_coleta.md).

## Congelar a configuração (`freeze-config`)

```bash
uv run revarq-freeze-config --config revarq.toml          # só mostra os hashes
uv run revarq-freeze-config --config revarq.toml --write  # grava em [preflight]
```

Calcula `expected_config_hash`, o SHA-256 dos **parâmetros científicos** (`run.seed` e `run.members`, `[selection]`, `[criteria]`, `[bots]`, `[study]` com os pesos do SAR e `[analysis]`), e `expected_bots_hash`, o da lista de bots e agentes de IA. Não entram no hash o integrante e a pasta de dados, o paralelismo, o GitHub, o armazenamento, as ferramentas e a seção `[preflight]`, que guarda o próprio hash; por isso o hash é o mesmo em todas as máquinas e escrevê-lo no arquivo não o muda. O mesmo hash carimba cada linha gravada (`hash_config`), e o `revarq-preflight` recusa a coleta se o do arquivo difere do congelado. A configuração pronta do estudo é o `revarq.v13.toml`.

## Os scripts do fluxo v1.3

`scripts/coletar.sh` (Preflight e `revarq-select-repos`, com recomeço automático), `scripts/medir.sh` (`collect-snapshots`, `define-modules` e `extract-snapshot-edges` sobre os 15 snapshots) e `scripts/fechar.sh` (`consolidate`, `compute-study-metrics`, `analyze` e `export-csv`). Veja o [README](../README.md#fluxo-da-coleta-do-documento-v13). Todos exigem `snapshot_grid = "calendar"`.

## Opções e comportamento comum

Todo comando de etapa aceita as mesmas quatro opções (`revarq-export-csv` é a exceção: só `--config` e `--only ESQUEMA`, veja a seção dele):

| Opção | Efeito |
|---|---|
| `--config CAMINHO` | Arquivo TOML de configuração. Padrão: `revarq.toml` no diretório atual. |
| `--only OWNER__NAME` | Processa só este repositório (minúsculas, `owner__name`). Pode repetir. Um identificador inválido encerra o comando com código 2. |
| `--force` | Refaz também as unidades já concluídas. |
| `--jobs N` | Quantas threads a etapa usa, de 1 a 32. Sem a opção, vale `jobs` de `[run]` no `revarq.toml` (padrão 1, que é o comportamento serial). Um valor fora da faixa encerra o comando com código 2. |

As etapas 8 a 11 (validar, consolidar, métricas e análise) não têm unidades por repositório: elas aceitam `--only` e `--force`, mas ignoram as duas. Se você passar alguma, o comando escreve `note: --only/--force have no effect on this stage` em stderr. Elas também aceitam `--jobs` e o ignoram, sem aviso.

**Paralelismo (`--jobs`).** Com `--jobs` maior que 1, as etapas 1 a 7 e as seis etapas da medição nova processam unidades ao mesmo tempo, e a saída é idêntica à da execução serial. O que roda junto em cada etapa:

| Etapa | O que roda em paralelo | O que segue em série |
|---|---|---|
| 1 (avaliação) | candidatos diferentes | o sorteio, que é uma unidade só |
| 2 | repositórios diferentes | |
| 3 | os titulares pendentes de cada passada; o checkout e o extrator rodam em paralelo | a atualização do `repos_Pn.csv` (ler, aplicar o resultado, promover a reserva e regravar) e as passadas, uma depois da outra |
| 4 | repositórios diferentes | |
| 5 a 7 | repositórios diferentes | as unidades de um mesmo repositório (commits, releases ou PRs), na ordem do plano |
| snapshots, `extract-snapshot-edges` e `extract-pr-edges` | repositórios diferentes | as unidades de um mesmo repositório (janelas ou PRs; os PRs em lotes de 50, na ordem do merge) |
| `define-modules`, `aggregate-module-windows` e `validate-diff-local` | repositórios diferentes (a unidade é o repositório) | |

Unidades de um mesmo repositório nunca rodam ao mesmo tempo, porque o clone em `work/owner__name` tem uma única pasta. O resumo sai na ordem das unidades, e não na ordem em que elas terminaram. Mais detalhes, e o aviso sobre o orçamento da API com um só token, estão em [resiliência](resiliencia.md) e no [README](../README.md).

**Resumo e códigos de saída.** Ao terminar, o comando imprime `<etapa>: N completed, N skipped, N failed` e uma linha `  failed <unidade>: <motivo>` para cada unidade que falhou. Código 0: sem falhas. Código 1: alguma unidade falhou ou a etapa abortou (a mensagem sai em stderr como `<etapa> aborted: ...`). Código 2: erro de configuração (`configuration error: ...`) ou argumento inválido.

**Unidades e checkpoint.** Cada etapa divide o trabalho em unidades e registra o resultado de cada uma em `logs/progresso_Pn.csv` (colunas `etapa`, `unidade`, `status`, `atualizado_em`, `motivo`). Uma nova execução pula as unidades `ok` e tenta de novo as que falharam. As gravações substituem as linhas da unidade pela chave, então rodar de novo não duplica nada. Esta página descreve os arquivos CSV; com `storage.adapter = "sqlite"` os mesmos registros ficam em tabelas de `revarq_<sufixo>.sqlite` (uma por schema), com as mesmas colunas, e o checkpoint em uma tabela `progresso`. A página de [resiliência](resiliencia.md) explica o mecanismo. As unidades de cada etapa:

| Etapa | Nome no checkpoint | Unidade |
|---|---|---|
| 1 (avaliação) | `select-repositories` | `<linguagem>:<owner__name>`, por exemplo `python:psf__requests` |
| 1 (sorteio) | `draw-repositories` | `sorteio` |
| 2 | `collect-releases` | `owner__name` |
| snapshots | `collect-snapshots` | `owner__name@W01` (repositório e janela) |
| 3 | `check-repository` | `owner__name` |
| 4 | `collect-pull-requests` | `owner__name` |
| 5 | `extract-edges` | `owner__name@<sha do commit>` |
| 6 | `aggregate-coupling` | `owner__name@R<n>` |
| 7 | `compute-delta` | `owner__name#<número do PR>` |
| módulos | `define-modules` | `owner__name` |
| arestas por snapshot | `extract-snapshot-edges` | `owner__name@W01` |
| respostas por PR | `extract-pr-edges` | `owner__name#<número do PR>` |
| fronteira por módulo e janela | `aggregate-module-windows` | `owner__name` |
| gate da extração local ao diff | `validate-diff-local` | `owner__name` |

**Arquivos por integrante.** Os arquivos do contrato se chamam `<tipo>_<Pn>.csv` e ficam em `dados/`. O sufixo `Pn` (`P1` a `P6`) é o `run.member` da configuração. Os consolidados terminam em `_consolidado` e a lista final de titulares é `repos_final.csv`. Todos os CSVs do contrato têm cabeçalho na primeira linha, colunas na ordem listada abaixo, datas em UTC (`2025-03-14T18:22:05Z`), razões com 4 casas, horas com 2 casas, listas separadas por `;`, indicadores `0` ou `1` e célula vazia para valor ausente. As linhas são gravadas ordenadas pela chave.

**Metadados de execução.** Ao fim de cada etapa (mesmo com unidades que falharam; não se a etapa abortou), o comando grava `logs/metadados_Pn.json` (protocolo 7.11), sempre por cima, por escrita atômica. Os campos da execução mais recente são `data_da_coleta`, `codigo_hash` (o commit do código, ou `desconhecida` fora de um repositório git), `ferramentas` (`python`, `node`, `grimp`, `dependency_cruiser` e `typescript`; as duas últimas são as versões fixadas em `[extractors]`, e o que não puder ser lido vira `desconhecida`), `semente` e `variavel_do_token` (o **nome** da variável de ambiente, nunca o valor). Cada etapa tem a sua entrada em `etapas`: `executada_em`, `requisicoes`, `requisicoes_na_rede`, `acertos_de_cache`, `esperas_por_retry`, `esperas_por_rate_limit`, `segundos_de_espera_por_rate_limit` (`null` nas etapas que não usam o GitHub) e `unidades_com_falha` (cada uma com `unidade` e `motivo`). O arquivo muda a cada execução (data, hash), então não o compare byte a byte entre execuções reais.

**Rede.** As etapas 1, 2 e 4 e a de snapshots consultam a API do GitHub com os tokens. As etapas 3 a 7 também usam `git` (clone parcial e checkout em `work/`) e, nas etapas 3 e 5, os extratores. Das etapas novas, `define-modules`, `extract-snapshot-edges` e `validate-diff-local` fazem checkout em `work/` (as duas últimas também rodam os extratores completos), e `extract-pr-edges` faz um checkout do último snapshot por repositório (para reconstruir o layout congelado) e lê os arquivos de cada PR direto dos objetos do clone, sem checkout por PR (e pode buscar blobs pela rede); nenhuma usa token. `aggregate-module-windows` só lê tabelas. As etapas 8 a 11 só leem e gravam arquivos locais.

> **Aviso:** as etapas 1, 2 e 4 consomem o rate limit dos tokens, e as etapas 3 a 7 clonam repositórios. O pipeline do piloto rodou contra o GitHub real, mas a coleta corrigida (a consulta de PRs com o texto, o censo e o adaptador SQLite) só foi exercitada com fakes e sem rede: nenhum teste a executou contra a API real. Antes de uma execução completa, teste com `--only` em um ou dois repositórios. Com o censo, a etapa 4 passa a custar bem mais requisições do que no piloto; veja a seção sobre rate limit em [mudanças da coleta](mudancas_da_coleta.md#rate-limit-e-tokens).

## Etapa 1: selecionar e sortear os repositórios

> Esta seção descreve o modo `pilot` (seleção do piloto). A seleção do protocolo (Plano 12: lista de candidatos datada, embaralhada com semente 42 e percorrida até 25 por linguagem) está em "Modo `protocol`", logo depois do sorteio.

**O que faz.** Para cada linguagem (TypeScript e Python), busca os repositórios mais estrelados, avalia os critérios C1 a C10 em cada candidato e sorteia 24 entre os aprovados: 20 titulares e 4 reservas. Depois divide os sorteados entre os dois integrantes da linguagem.

```bash
uv run revarq-select-repos --config revarq.toml
```

**Lê.** A API do GitHub (precisa de token): busca, metadados, tags e PRs integrados.

**Escreve.**

- `dados/selecao_candidatos_Pn.csv`, arquivo interno com um resultado por candidato. Colunas: `repo_id`, `linguagem`, `aceito` (`0` ou `1`), `criterio_reprovado`, `n_releases_estaveis`, `n_prs_merged_total`, `pct_prs_com_revisao`, `pct_prs_bot`. As métricas só vêm preenchidas quando a avaliação chegou a calculá-las.
- Os seis arquivos `dados/repos_P1.csv` a `dados/repos_P6.csv`, com os aprovados sorteados. Colunas: `repo_id`, `integrante`, `linguagem`, `n_releases_estaveis`, `n_prs_merged_total`, `pct_prs_com_revisao`, `pct_prs_bot`, `n_modulos`, `status`, `criterio_reprovado`, `posicao_sorteio`. Aqui `status` é `titular` ou `reserva`; `n_modulos` fica vazio até a etapa 3.
- Em `logs/execucao_Pn.log`, uma linha por linguagem com a ordem do sorteio (`draw python: 1 owner__repo, 2 ...`).

Como o sorteio grava os arquivos dos seis integrantes, a etapa roda uma vez para o grupo. O `Pn` do arquivo de candidatos, do log e do checkpoint é o `run.member` de quem rodou.

### A busca

> **Só `mode = "pilot"`.** A busca por estrelas, os critérios C1 a C10 e o sorteio abaixo descrevem o piloto. No modo `protocol` (v1.3) a lista datada vem de `list_min_stars`/`list_max_stars` e quem decide é o funil (veja "Modo `protocol`" mais abaixo); `criteria.min_stars` e os demais `[criteria]` não têm efeito.

A busca usa a API REST de busca com a consulta `language:<Linguagem> stars:>=<min_stars> fork:false archived:false`, ordenada por estrelas (decrescente), em páginas de 100. Traz até `selection.search_limit` repositórios por linguagem (padrão e máximo: 1.000). `min_stars` vem de `criteria.min_stars` (padrão 1.000).

### Os critérios C1 a C10

Cada candidato é avaliado **em ordem, parando no primeiro critério que falha**. Esse critério vai para `criterio_reprovado`, e os dados dos critérios seguintes nem são pedidos à API. Os limiares abaixo são os padrões de `[criteria]`:

| # | Regra | Limiar (chave) |
|---|---|---|
| C1 | A linguagem principal no GitHub é a da busca | |
| C2 | Não é fork, arquivado nem espelho; tem na raiz da branch padrão um arquivo de build da linguagem (arquivo mesmo, não pasta); nome e tópicos não têm palavras como `awesome`, `tutorial`, `course`, `curated`, `list`, `interview`, `cheatsheet`, `examples`, `cheat sheet`; a descrição não tem frases como `awesome list`, `curated list`, `list of`, `tutorial`, `course`, `cheat sheet`, `interview questions`, `examples for`, `learning resources` | arquivos de build em `[github.manifest_files]` |
| C3 | Estrelas e total de PRs integrados | `min_stars` = 1000 e `min_merged_prs_total` = 500 |
| C4 | Último commit recente e PRs integrados nos últimos 24 meses (730 dias) | `active_months` = 6, contados como 30 dias cada, e `min_merged_prs_24m` = 100 |
| C5 | Releases estáveis (tags distintas por commit) | `min_stable_releases` = 6 |
| C6 | Revisores humanos distintos, sem o autor, nos PRs integrados nas 5 janelas | `min_distinct_reviewers` = 5 |
| C7 | Fração de PRs das janelas com review, comentário de revisão ou comentário de conversa de um humano que não é o autor | `min_reviewed_ratio` = 0,5 (mínimo, inclusive) |
| C8 | Fração de PRs de bots | `max_bot_ratio` = 0,5 (estrito: com 0,5 reprova) |
| C9 | PRs elegíveis (ver a etapa 4) no total e na janela com menos PRs; janela sem nenhum conta como 0 e reprova | `min_eligible_prs` = 20 e `min_prs_per_window` = 2 |
| C10 | Fração de PRs com `merged_at` | `min_merged_at_ratio` = 0,8 |

C6 a C10 usam a mesma população: os PRs integrados nas janelas das 6 releases estáveis mais recentes (como na etapa 2). Como a busca só devolve PRs integrados, a razão do C10 é 1,0 por construção. Bots são contas com tipo `Bot`, logins terminados em `[bot]` e os logins de `bots.extra_logins`. As regras C11 e C12 dependem do código-fonte e rodam na etapa 3.

Dois resultados terminais não são critérios e gravam `aceito = 0` com um código especial em `criterio_reprovado`, concluindo a unidade sem bloquear o sorteio:

- `INDISPONIVEL`: o repositório não existe mais ou não é visível.
- `ERRO_DADOS`: os dados do repositório quebram o contrato (por exemplo, duas releases escolhidas com a mesma data de commit, o que impede montar as janelas). O motivo vai para `logs/execucao_Pn.log`.

Falhas temporárias (rede, rate limit esgotado) e outros erros permanentes fazem a unidade falhar (`falha` no checkpoint) e ela é tentada de novo na próxima execução.

### O sorteio

1. Os aprovados de cada linguagem são ordenados por `repo_id`.
2. O sorteador é derivado da semente (`run.seed`, padrão 42) com o rótulo `repos:<linguagem>` e sorteia 24 aprovados sem reposição. O resultado só depende da semente e do conjunto de aprovados, não da ordem em que os candidatos foram avaliados.
3. A posição no sorteio (1 a 24) vai para `posicao_sorteio`. As primeiras 20 posições (`selection.starters_per_language`) são titulares e as 4 últimas (`selection.reserves_per_language`) são reservas.
4. A divisão entre os integrantes segue a posição: ímpares para o primeiro da dupla e pares para o segundo (TypeScript: P3 e P4; Python: P5 e P6; no modo `pilot`, P1 e P2 ficam sem repositórios; o modo `protocol` do Plano 12 divide por integrante, veja abaixo). Cada integrante fica com 10 titulares e 2 reservas.

O sorteio é uma unidade de checkpoint própria (`draw-repositories`, unidade `sorteio`). Ele só roda quando **todos** os candidatos da busca atual, de todas as linguagens, estão `ok`. Se algum falhou, o log registra `draw postponed: N candidates failed` e o sorteio fica para a próxima execução. Com `--only` o sorteio nunca roda (`draw skipped (--only)`), porque sortear sem parte dos candidatos mudaria o resultado. Se uma linguagem tiver menos de 24 aprovados, a etapa aborta com a contagem (`<linguagem>: N approved candidates, 24 needed for the draw`) e código 1.

> **Cuidado com `--force` na etapa 1.** Ele refaz todas as avaliações e o sorteio, e o sorteio **sobrescreve inteiros** os seis `repos_Pn.csv`. Isso apaga o que a etapa 3 gravou (`n_modulos`, rejeições e promoções de reserva). Como a busca reflete o GitHub no momento, o conjunto de aprovados também pode mudar entre execuções (estrelas mudam), o que muda o sorteio. Para congelar o resultado, guarde `selecao_candidatos_Pn.csv` e os `repos_Pn.csv` e não rode `--force`. As respostas da API também ficam em `brutos/` e são reaproveitadas.

**Exemplos.**

Avaliar só um candidato (sem sortear):

```bash
uv run revarq-select-repos --config revarq.toml --only apache__kafka
```

Reavaliar tudo e sortear de novo (apaga o trabalho da etapa 3, veja o aviso acima):

```bash
uv run revarq-select-repos --config revarq.toml --force
```

> **Consumo:** até 3.000 candidatos (1.000 por linguagem). Quem passa por C1 a C5 ainda exige as tags e todos os PRs integrados nas janelas, com reviews, comentários, commits e arquivos, em várias páginas. É a etapa mais cara em rate limit. Veja a [resiliência](resiliencia.md).

**Trava da pasta de dados.** `revarq-select-repos`, `revarq-collect-snapshots` e `revarq-collect-prs` tomam um `.lock` com o PID na pasta de dados. Uma segunda instância viva sobre a mesma pasta não começa e sai com código 2; a trava de um processo que morreu é refeita, e a trava é solta ao fim da etapa mesmo com erro. As demais etapas (validação, métricas, análise) não a tomam.

### Preflight (`revarq-preflight`)

Roda uma vez, antes da coleta (documento v1.3, seção 9.1), na hora 0 de cada máquina. Verifica, sem parar na primeira falha: o hash do `revarq.toml` (contra `[preflight] expected_config_hash`, se houver), a árvore git limpa e o commit, as versões de git, Node (principal `required_node_major`, 22), uv e Python 3.12, a conta de cada token (`viewer { login databaseId }`; o `account_id` vem da API e o token nunca é impresso, só o `token_id`), os limites de `GET /rate_limit`, a lista de bots (hash contra `expected_bots_hash`), núcleos e disco (`min_cpu_count`, `min_free_disk_gb`), a persistência (escrita, leitura de volta, WAL, `integrity_check` e uma escrita interrompida que não pode deixar rastro), a trava `.lock` com PID da pasta de dados e o teste de fumaça (o repositório de `smoke_repo` e seus PRs reais, gravados em SQLite temporário: `persistidos > 0` e zero descartes). Tokens de uma mesma conta passam, mas o relatório avisa que dividem uma cota; uma conta listada para outro integrante em `accounts_registry` aborta. As capacidades opcionais (T6 em lote, snapshots por API, L1) não estão implementadas, e o relatório diz que roda o caminho básico. Código de saída 0 se tudo passou e 2 se algo falhou.

```bash
uv run revarq-preflight --config revarq.toml
```

**Node 22 sem mexer no sistema.** Se a máquina tem outro Node, instale um 22 numa pasta própria e ponha-a à frente do `PATH` só para a execução: `npm install --prefix ~/node22 node@22` e `PATH=~/node22/node_modules/.bin:$PATH uv run revarq-preflight --config revarq.toml`. A versão exigida é a de `[preflight] required_node_major`; mudá-la é decisão de reprodutibilidade (a v1.3 pede o mesmo Node em todas as máquinas), não de conveniência.

**Cota por conta.** Com mais de um token, a coleta pergunta à API a conta de cada um (`viewer.databaseId`). Tokens da mesma conta passam a dividir um só orçamento de rate limit por recurso, e só uma requisição fica em voo por conta; tokens de contas diferentes seguem independentes. Se a pergunta falhar, o orçamento fica por token e o motivo vai para o log.

### Validação contra a API real

`tools/validate_funnel_real.py` roda o avaliador do funil contra o GitHub, em pasta temporária e só leitura, e imprime a decisão por RQ, cada critério e o custo de cada etapa:

```bash
GITHUB_TOKENS=... uv run python tools/validate_funnel_real.py pallets__click:python sindresorhus__ky:typescript
```

Use-o antes da coleta para conferir contagens (T6, A1) contra a busca do GitHub, a medição de estrutura de repositórios dos dois tipos e o tempo de cada etapa.

### Modo `protocol` (Plano 12): a seleção do protocolo

`[selection] mode` escolhe o procedimento: `"protocol"` (a seção 5 do protocolo; padrão quando `[study]` está configurado) ou `"pilot"` (tudo o que está descrito acima, que continua valendo sem mudança). Todo o resto desta seção é o modo `protocol`; as opções e os limiares estão no `revarq.example.toml` e a lista dos que continuam **[calibrar]** está em [mudanças da coleta](mudancas_da_coleta.md#seleção-do-protocolo-plano-12).

```bash
uv run revarq-select-repos --config revarq.toml
```

**Verificação prévia das ferramentas.** Antes de montar a lista e de avaliar qualquer candidato, o comando confere o ambiente (`node --version` e `git --version`, pela mesma sonda que grava `ferramentas` nos metadados). Sem o `git`, ou com o Node ausente ou fora do intervalo `engines` do dependency-cruiser fixado em `[extractors]` (para o `18.5.0`: `^22 || ^24 || >=26`; a tabela versão do pacote → intervalo está em `domain/rules/node_support.py`), ele aborta com erro de configuração (código 2) dizendo a versão encontrada, o intervalo aceito e como trocar (por exemplo `nvm install 24`). Como a seleção sempre percorre TypeScript e Python, não há como rodar só Python: o Node suportado é exigido. Uma versão do dependency-cruiser sem intervalo conhecido só tem a existência do Node conferida.

**Falha de ambiente não é rejeição.** Durante a checagem de estrutura, o erro de extração que vem da ferramenta e não do repositório (`EBADENGINE` ou "Your node version ... is not supported" no stderr do `npx`, falha de resolução de rede do `npx` como `ENOTFOUND`, e executável ausente) interrompe o percurso com erro de configuração (código 2) e **não grava nada** para o candidato: nem `candidatos_rejeitados`, nem `candidatos_estrutura`, nem veredito. Depois de corrigir o ambiente, rodar de novo reavalia esse candidato. Continuam sendo reprovação do candidato (com o motivo em `candidatos_rejeitados`) o import irresolvível, o arquivo que não pôde ser analisado, o repositório sem TypeScript analisável e o estouro de tempo da extração.

Procedimento (funil v1.3, `revarq_documento_unico_v1.3.md`), sempre nesta ordem:

1. **Lista de candidatos (descoberta R1).** Consulta à API: linguagem TypeScript ou Python, `stars >= list_min_stars` (50), não fork, `pushed >= 2023-07-01`, **sem** filtrar arquivado nem template (F-02); faixas de criação subdividem o que passa de 1.000 resultados. A lista sai **com data** em `candidatos_lista_<data>.csv` e não muda depois. A construção da lista usa as pistas (uma thread por conta) quando `jobs` é maior que 1: as faixas de um mesmo nível da divisão são contadas juntas e as faixas finais são paginadas em paralelo, uma por unidade. A lista resultante é a mesma da execução em série (mesmas requisições, mesma ordem de saída); medido em 2026-10-17 numa faixa de 700 a 1.100 estrelas (96 requisições, 6.929 candidatos): 246 s em série e 101 s com 12 threads. Com `--jobs 1` a listagem é serial. As rodadas de reserva R2 (20 a 49 estrelas) e R3 (10 a 19) são novas datas em `list_dates` com `list_min_stars` e `list_max_stars` próprios; abrir uma é decisão operacional e não altera critério. Os repositórios de `[selection] excluded_repos_file` ficam fora (H-5).
2. **Ordem global.** TypeScript e Python juntos, por `SHA-256(run.seed || repo_id)`; cada rodada nova só acrescenta o que as anteriores não tinham, então ampliar a lista nunca reordena o que já foi avaliado.
3. **Avaliar do mais barato ao mais caro**, parando no primeiro critério barato que reprova: **T1** (nem fork nem espelho; indisponível reprova), **T2** (linguagem), **T5** (`pushed_at >= 2023-07-01`), **T7** (idade mínima: `createdAt` até 2024-10-24, isto é, 2 anos em 2026-10-24, a data de corte do estudo e não a de execução; `min_age_years = 2`; sem corte de criação mais antigo; H-13), **T6** (pelo menos `min_merged_prs` = 20 PRs mesclados na janela, de qualquer autor), depois a coleta completa de PRs (**A1**: 20 autores humanos para a RQ1, 30 para RQ2 a RQ4; **A3**: pelo menos 95% dos PRs legíveis) e, só com 30 PRs mesclados ou mais (gate de clone), a estrutura do snapshot final (**S2**: cobertura de parse e arestas não resolvidas; **S1**: módulos e arestas entre módulos, por RQ). **A2** (RQ4) depende dos 14 snapshots intermediários e fica `INDETERMINADO` nesta etapa. Cada critério vale `PASSA`, `REPROVA`, `INDETERMINADO`, `FALHA` ou `FALHA_PERSISTENTE`; falha técnica nunca vira `REPROVA`.
4. **Decisão por RQ.** `candidatos_decisao_<Pn>.csv` guarda `ELEGIVEL`, `NAO_ELEGIVEL`, `INDETERMINADO` ou `NAO_DETERMINADO` para cada RQ (precedência: reprova, indeterminado, falha) e o primeiro critério reprovado da RQ1; `candidatos_avaliacao_<Pn>.csv` guarda cada critério (RQ, estado, valor e limiar). **Aprovado** é elegível à RQ4 (que implica a RQ3 e a RQ1; coleta v1.3.4).
    **Evidência bruta e versão do critério.** Tudo o que o funil observa é gravado antes da decisão em `dados/evidencia_bruta_<Pn>.csv` (chave: repositório, recurso, escopo, hash da requisição e formato; sem versão de critério): metadados, contagem de PRs mesclados (T6), a coleta de PRs e a medição de estrutura. Reavaliar (por exemplo com outro limiar ou outra `versao_criterio`) lê essas linhas e não chama a rede. Falha técnica nunca é gravada, então a retentativa mede de novo. `candidatos_avaliacao_<Pn>.csv` leva a `versao_criterio` na chave: uma versão nova acrescenta linhas e não apaga as anteriores.
    **Instrumentação (`funil_evento`).** Cada candidato grava uma linha por etapa e tentativa em `dados/funil_evento_<Pn>.csv`: `repo_id`, linguagem, etapa (`universe` = T1/T2/T5/T7, `t6`, `harvest` = A1/A3, `structure` = S2/S1), rodada de descoberta, tentativa, resultado (`PASSA`, `REPROVA`, `INDET`, `FALHA` ou `FP` para falha persistente), o motivo, o valor e o limiar do critério que decidiu, a `versao_criterio`, `t_inicio`, `t_fim`, a espera de rate limit, os pedidos GraphQL, REST e de busca que foram à rede (o cache não conta), a CPU e o `run_id`. O custo é medido por thread, então vale mesmo com `--jobs` maior que 1. Ainda não são medidos os pontos GraphQL, os bytes de git, o disco, o `token_id` e o `account_id`. O relatório do `revarq-monitor` é derivado dessas linhas e das decisões.
    **Fail-fast.** A etapa aborta (código 1, `FailFastAbort`) quando o mesmo defeito técnico se repete, para não gastar a lista nem a cota com ele; a retomada é idempotente. (a) 5 candidatos seguidos com a mesma classe de erro técnico (o tipo do erro e o começo da mensagem, sem números nem nomes de repositório). (b) 10 falhas técnicas ou mais nos últimos 50 candidatos, mesmo de classes diferentes. (c) Por repositório, mais de 5% dos PRs descartados e registrados na coleta faz a unidade falhar (`PermanentError`), e a coleta ruim **não** é gravada na evidência bruta, então a retentativa busca de novo. Há ainda a regra de saída: 5 coletas de PRs seguidas que não devolvem nada e não registram nenhum descarte abortam a etapa (o defeito da v2). Uma falha técnica nunca vira `REPROVA`: qualquer erro de rede, de consulta, de dado fora do contrato ou de descarte em excesso de **um** repositório vira `FALHA` do critério em curso, é reavaliado uma vez no passe final e, se persistir, `FALHA_PERSISTENTE`, sem derrubar a coleta; só o fail-fast acima (o mesmo defeito em vários repositórios) aborta a etapa.
    **Carimbo de execução.** Toda linha que o funil grava (`candidatos_decisao`, `candidatos_avaliacao`, `evidencia_bruta` e `funil_evento`) leva `execucao_id` (a coleta inteira: criado na primeira execução em `logs/execucao_id.txt` e relido nas seguintes), `run_id` (este processo), `commit_revarq`, `arvore_limpa` (se o `git status` estava limpo) e `hash_config` (SHA-256 do `revarq.toml`). Fora de um repositório git, o commit vira `desconhecida` e a árvore conta como não limpa. Ainda não há `token_id` nem `account_id` por linha.
    **Período e contagens.** O período é `[2023-07-01, 2026-10-24)` em UTC. O `merged:` do GitHub é inclusivo nas duas pontas e tem resolução de segundo, então T6 conta `[2023-07-01T00:00:00Z, 2026-10-23T23:59:59Z]` e a coleta de PRs filtra `(início - 1 s, 2026-10-23T23:59:59Z]`; os dois cobrem o mesmo período. T6 conta PRs de qualquer base e de qualquer autor, e a coleta traz só os PRs mesclados na **branch padrão**; por isso T6 é sempre maior ou igual ao número de PRs coletados (é um pré-filtro monotônico, não o denominador). Um repositório em que T6 viu PRs mas a coleta não trouxe nenhum fica `INDETERMINADO` em A1 e A3 (defeito da coleta, não prova de falta de autores humanos).
5. **Parada por prefixo.** A etapa avalia em lotes do tamanho do que falta e fecha no menor prefixo da ordem com `target_approved` (1.000) aprovados em que todos os candidatos estão resolvidos; terminar fora de ordem não adianta a inclusão. Antes de fechar, cada `NAO_DETERMINADO` do prefixo é reavaliado uma vez (passe final); se a falha persiste, o candidato sai sem ser aprovado. Lista esgotada antes da meta **não é erro**: a etapa registra quantos aprovados obteve. A reexecução retoma pelo checkpoint por candidato. Depois de cada lote o roster `repos_<Pn>` recebe os aprovados do **prefixo já resolvido** (até o primeiro candidato sem decisão final), então uma parada antes da meta (prazo, falha, Ctrl+C) deixa o que foi aprovado até ali; o roster definitivo sobrescreve este quando a meta é atingida.

**Divisão por integrante.** `[run] members` (padrão `["P1", "P2", "P3", "P4", "P5", "P6"]`) e `[selection] split = "round_robin"`: os aprovados, na ordem do percurso, são distribuídos um a um entre os integrantes (as duas linguagens juntas), e cada `repos_<Pn>.csv` recebe os seus. Não existe mais titular nem reserva, e a paridade da posição deixou de decidir a divisão. O restante do pipeline lê o roster de cada integrante como antes.

**Partição por hash.** Com `[selection] split = "hash"` e `partition_salt = "<sal>"` (obrigatório, diferente do sal da ordem e da atribuição de pista), cada aprovado vai para `members[SHA-256(sal | repo_id) mod nº de integrantes]` (documento v1.3, seção 8.1). A fatia de um repositório não depende dos outros: ampliar a lista não muda quem já foi atribuído, a união das fatias é a lista e a interseção é vazia. O padrão continua `round_robin`.

**Disjunção dos 46 antigos.** `Artefatos/repos_antigos.csv` (colunas `repo_id` e `linguagem`) lista os titulares do piloto e é lido por `excluded_repos_file`. O arquivo está versionado; os dados do piloto de onde ele saiu foram removidos do repositório e continuam no histórico do git.

### Desvios registrados do documento v1.3

O que o código faz de diferente do texto aprovado, aceito e registrado aqui:

- **S2 em TypeScript.** A cobertura de parse conta como total, porque o dependency-cruiser não
  informa leitura por arquivo; só o corte de arestas não resolvidas filtra (veja a medição acima).
- **Snapshot por `history(until:)`, não *first-parent* (6.2).** O 3.8 admite a variante. Um commit
  de merge cuja linha de ascendência passa por outro ramo pode dar um SHA diferente do
  *first-parent*; o SHA usado fica gravado em `snapshots`.
- **T1 `indisponivel` (3.9).** Vem do `NOT_FOUND` da consulta por `owner/name`, não de uma consulta
  por ID numérico: a lista de candidatos não guarda o ID. O GitHub segue o redirecionamento de
  repositório renomeado ou transferido, então o efeito prático é pequeno.
- **Gravação da unidade (8.2).** Avaliações, eventos e decisão são três gravações, não uma
  transação. A decisão vai por último e é o que a retomada relê; as outras são substituídas por
  chave, então uma queda no meio refaz a unidade sem decisão sem eventos nem linha repetida.
- **Lote do percurso.** O percurso espera o lote inteiro; um repositório gigante no fim segura as
  outras pistas. Não foi alterado: aumentar o lote além do que falta avaliaria candidatos fora do
  prefixo e tiraria a igualdade de decisões entre 1 e N pistas. Medir no lote curto real.

## Etapa 2: coletar as releases

**O que faz.** Para cada repositório aceito (titular ou reserva), escolhe as 6 releases estáveis mais recentes e as numera de `R0` (a mais antiga) a `R5` (a mais nova). Elas definem as janelas de PRs.

```bash
uv run revarq-collect-releases --config revarq.toml
```

**Lê.** `repos_Pn.csv` (o do `run.member`) e a API do GitHub (tags com a data do commit).

**Escreve.** `dados/releases_Pn.csv`. Colunas: `repo_id`, `release_idx` (`R0` a `R5`), `tag`, `commit_sha` (o commit da tag), `release_date` (a data desse commit, em UTC). As linhas do repositório são substituídas a cada execução.

**Regras.**

- Uma tag é estável se tem pelo menos um dígito e nenhum pedaço do nome é marcador de pré-lançamento. Os marcadores são `rc`, `cr`, `alpha`, `beta`, `snapshot`, `pre`, `preview`, `dev`, `nightly`, `canary`, `ea`, `eap`, `milestone`, `candidate`, além de `M<n>` (milestone) e formas como `1a2` e `2b1`. A comparação ignora maiúsculas e separa o nome em tokens por qualquer caractere não alfanumérico.
- Se várias tags apontam para o mesmo commit, vale a de maior nome em ordem natural (`v1.10` vem depois de `v1.9`).
- A ordem é a da data do commit da tag (UTC), com o nome em ordem natural como desempate. As 6 mais recentes viram `R0` a `R5` (`selection.releases_per_repo`).
- Com menos de 6 releases estáveis a unidade falha: `found N stable releases, need 6`.

**Janelas.** A janela `Ww` é `(R(w−1), R(w)]`: o PR com `merged_at` depois da data de `R(w−1)` e até a data de `R(w)` (inclusive). Com 6 releases há 5 janelas, `W1` a `W5` (`criteria.window_count` precisa ser `releases_per_repo − 1`; a configuração recusa valores incoerentes). PRs fora de `(R0, R5]` não entram.

**Exemplos.**

```bash
uv run revarq-collect-releases --config revarq.toml --only apache__kafka --only google__guava
```

```bash
uv run revarq-collect-releases --config revarq.toml --force
```

## Etapa de snapshots: o commit no fim de cada janela fixa

**O que faz.** Para cada repositório aceito (titular ou reserva) e cada janela da grade de 30 dias (`[study]`), grava o último commit do branch padrão com data de commit até o fim da janela (protocolo 6.6 e 7.8). É a etapa nova do Plano 10: não altera as etapas de releases, ΔI e ASI do piloto.

```bash
uv run revarq-collect-snapshots --config revarq.toml
```

Exige `study.window_end` no `revarq.toml`; sem ele o comando termina com código 2 e a mensagem `study.window_end is required by this stage`. A janela `k` cobre `(limite − (count−k+1)·days, limite − (count−k)·days]` em UTC, com `limite` igual a `window_end` mais um dia, às 00:00 UTC: aberta à esquerda e fechada à direita, então o commit exatamente no fim de uma janela pertence a ela.

**Lê.** `repos_Pn` e a API GraphQL do GitHub (`defaultBranchRef.target.history(first: 10, until: ...)`, que não depende do nome do branch padrão). Não há estratégia REST nem chave em `github.strategies`. O `until` enviado é o fim da janela mais 1 segundo e o adaptador descarta do lado do cliente o que passa do fim, porque a documentação pública do GitHub não diz se o `until` é inclusivo no instante exato. O resultado é o primeiro commit, na ordem do log do git, alcançável da ponta do branch padrão com `committedDate` até o fim da janela (vale a data de commit, não a de autoria). Se os 10 mais recentes do intervalo estão todos depois do fim da janela, a unidade falha em vez de adivinhar.

**Escreve.** `dados/snapshots_Pn.csv`. Colunas: `repo_id`, `janela` (1 a `window_count`), `data_fim` (o fim da janela, UTC), `sha`, `data_commit` e `motivo`. Repositório mais novo que a janela (nenhum commit até o fim dela) não falha: `sha` e `data_commit` ficam vazios e `motivo` explica. A unidade é `owner__name@W01` (checkpoint `collect-snapshots`), o grupo de paralelismo é o repositório, e `--only`, `--force` e `--jobs` valem como nas outras etapas. A saída é a mesma com `--jobs 1` e `--jobs 4`.

**Validação.** A regra `snapshots_cover_the_grid`: com `study.window_end` configurado e ao menos uma linha de snapshot, todo repositório aceito do roster tem uma linha por janela, com `data_fim` igual ao fim dela; sempre, por repositório, a data de commit não recua entre janelas, um SHA só se repete em janelas seguidas (repositório parado) e a janela não volta a ficar vazia depois de um commit. A consolidação e `revarq-export-csv` incluem a tabela.

## Etapa 3: checar os repositórios (C11 e C12) e promover reservas

**O que faz.** Para cada titular do integrante, tira um snapshot do código na release mais recente (`R5`) e aplica os dois últimos critérios. Quem reprova é substituído pela próxima reserva do mesmo integrante.

```bash
uv run revarq-check-repo --config revarq.toml
```

**Lê.** `repos_Pn.csv`, `releases_Pn.csv` e os clones git (a etapa clona em `work/owner__name`; não usa token). Se faltarem as releases de um repositório, a unidade falha com `run revarq-collect-releases first`.

**Escreve.** `dados/repos_Pn.csv`, regravado por inteiro a cada repositório checado.

**Regras.**

- **C11:** o repositório precisa ter pelo menos `criteria.min_modules` (5) módulos de produção em `R5`. A definição de módulo (D2) é por linguagem e está na página de [extratores](extratores.md). Módulo sem nenhum arquivo de produção não conta. Reprovou: `status = rejeitado` e `criterio_reprovado = C11`.
- **C12:** o extrator da linguagem precisa processar o snapshot de `R5` sem erro. Só roda se o C11 passou. Reprovou: `status = falha_extrator` e `criterio_reprovado = C12`. Se o checkout ou a detecção de módulos falha, o repositório reprova no C12 com `n_modulos = 0` e o motivo vai para o log.
- Quem passa recebe `n_modulos` e fica com `criterio_reprovado` vazio.
- **Promoção de reserva.** Quando um titular reprova, a reserva do mesmo integrante com a **menor `posicao_sorteio`** vira `titular` e é checada na mesma execução. A ordem é a do sorteio, não a do arquivo. O laço continua até não haver titular sem checagem. Sem reserva sobrando, o log registra `... (no reserve left): Pn cannot replace <repo>` e nada é promovido.

**Retomada.** A chave de retomada é o próprio `repos_Pn.csv`: um titular com `n_modulos` vazio ainda não foi checado. O checkpoint só registra o resultado, e a política de pular unidades `ok` não é usada. `--only` escolhe os titulares de partida, e uma reserva promovida por eles é checada mesmo fora de `--only`. `--force` refaz, na primeira rodada, os titulares atuais que já tinham sido checados.

**Exemplos.**

```bash
uv run revarq-check-repo --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-check-repo --config revarq.toml --force
```

> As etapas 4 a 7 só processam titulares já checados (com `n_modulos` preenchido). Um titular selecionado e ainda não checado é pulado, com uma linha no log: `skipped, not checked yet (run revarq-check-repo)`.

### `check-repo` nos dois modos (Plano 12)

- **`mode = "pilot"`:** como descrito acima (C11, C12 e promoção de reserva).
- **`mode = "protocol"`:** a medição de estrutura é por candidato e roda dentro do percurso da etapa 1 (`revarq-select-repos`), depois de T1 a T6, A1 e A3 e só com o gate de clone; não há reserva para promover. Quem decide é o funil v1.3 (S2 e S1, com os limiares `min_parsed_ratio`, `max_unresolved_edge_ratio`, `min_modules_rq2`, `min_modules_rq3_rq4` e `min_cross_edges_rq3_rq4`); os limiares antigos de estrutura (`min_modules`, `max_modules`, `max_module_share`, `min_cross_edge_share`, `min_retained_share`, `min_edge_coverage`, `max_unresolved_ratio`, `max_extraction_seconds`, `min_diff_agreement`) **não** reprovam mais ninguém no percurso. A sonda ainda usa o commit do fim da primeira e da última janela da grade de `[study]` e até `pilot_prs` PRs (padrão 20, espaçados por igual entre os PRs integrados que têm pai, commit de merge e lista de arquivos completa); o candidato é clonado, recebe o layout congelado do último snapshot e é extraído nos dois. As medidas alimentam S1 e S2 (**desvio documentado do S2:** a cobertura de parse de Python vem dos arquivos que o extrator informa não ter lido; o dependency-cruiser, em TypeScript, não informa leitura por arquivo, então lá a cobertura conta como total e só o corte de 50% de arestas não resolvidas filtra. O corte de não resolvidas vale para as duas linguagens; `I` por módulo só existe na etapa de acoplamento, então S1 da RQ2 usa o total de módulos como limite superior). O `npx` do dependency-cruiser e do TypeScript roda com `--prefix` numa pasta neutra do sistema, para o npm não ler os `workspaces` do repositório clonado (um monorepo com dois pacotes de mesmo nome abortava com `EDUPLICATEWORKSPACE`). Falha de clone, layout ou extração vira `FALHA` (reavaliada uma vez), nunca `REPROVA`. A medição fica em `evidencia_bruta_<Pn>.csv` (recurso `structure`) e a decisão das RQs em `candidatos_decisao_<Pn>.csv`; o percurso não grava mais `candidatos_estrutura_<Pn>.csv`. `revarq-check-repo` em si não muda neste modo.

## Etapa 4: coletar todos os PRs integrados (censo)

**O que faz.** Para cada titular checado, busca **todos** os PRs integrados na branch padrão nas 5 janelas, de qualquer autor, com ou sem revisão, calcula as métricas diretas de cada um e marca autores bot e agentes de IA em vez de descartá-los (L1, L6, D2 do protocolo). Não há amostra por repositório nem filtro de elegibilidade na coleta. A população analítica é definida depois, no cálculo. Só sorteia 3 PRs para a amostra de ΔI, e essa amostra ainda sai dos PRs que satisfazem a regra antiga de elegibilidade (abaixo).

```bash
uv run revarq-collect-prs --config revarq.toml
```

**Lê.** `repos_Pn.csv`, `releases_Pn.csv`, a API do GitHub (precisa de token) e os clones (para o layout de módulos).

**Janela fixa (Plano 10).** Com `[study]` no `revarq.toml` (`window_end` e, se quiser, `window_days` e `window_count`), a busca cobre a **união** do intervalo `(R0, R5]` das releases e da grade de janelas fixas: os dois viram uma busca só se tiverem ponto em comum ou se encostarem, e duas buscas se houver uma lacuna entre eles (a lacuna não é buscada). Um PR fica se tiver ao menos uma das janelas: `janela` (por release, como antes) ou `janela_fixa`; o que não tem nenhuma não é coletado. Os controles de qualidade somam as buscas dos dois intervalos. O PR só da grade tem `janela` vazia, usa o layout de módulos da release mais próxima (`R0` se for anterior a ela, senão a última) e fica fora da amostra de ΔI, que segue só nas janelas por release. A regra `fixed_window_matches_merge_date` da etapa 8 confere `janela_fixa`. `[study] large_pr_files` define o limite de `pr_grande`. Sem `[study]` o resultado é o do piloto, byte a byte, a menos da coluna nova e vazia `janela_fixa`.

**Escreve.** Seis tabelas por integrante, gravadas **PR a PR** (veja "Gravação atômica por PR e retomada" abaixo). `dados/pr_dados_Pn.csv` tem as colunas: `repo_id`, `pr_id`, `integrante`, `janela`, `created_at`, `merged_at`, `merge_commit_sha`, `parent_sha`, `autor_login`, `autor_e_bot`, `autor_e_agente_ia`, `n_revisores`, `teve_revisao_humana`, `n_comentarios`, `n_iteracoes`, `tempo_merge_h`, `arquivos_alterados`, `n_arquivos_producao`, `arquivos_discutidos`, `linhas_alteradas`, `tipo_pr`, `modulos_tocados`, `n_modulos_tocados`, `total_modulos`, `amostra_delta`, `titulo`, `rotulos`, `autor_associacao`, `pronto_para_revisao_em`, `primeira_revisao_em`, `mesclado_por`, `pais_do_merge`, `metodo_de_merge`, `numero_no_assunto_do_merge`, `base_ref`, `adicoes`, `delecoes`, `arquivos_alterados_total`, `n_commits`, `truncado`, `em_pilha`, `pr_grande`, `cria_ou_remove_modulo`, `janela_fixa`.

As tabelas de detalhe têm uma linha por arquivo, review, comentário e commit de cada PR, com chave natural e o texto inteiro (protocolo 7.3 a 7.7):

| Tabela (arquivo) | Chave | Colunas |
|---|---|---|
| `pr_arquivos_Pn` | `repo_id`, `pr_id`, `caminho` | `status`, `caminho_anterior`, `linhas_adicionadas`, `linhas_removidas`, `e_producao`, `modulo`, `motivo_exclusao` |
| `reviews_Pn` | `repo_id`, `pr_id`, `review_id` | `autor_login`, `autor_tipo`, `autor_associacao`, `autor_e_bot`, `autor_e_autor_pr`, `estado`, `corpo`, `enviado_em`, `commit_id` |
| `comentarios_inline_Pn` | `repo_id`, `pr_id`, `comentario_id` | `review_id`, `thread_id`, `autor_login`, `autor_tipo`, `autor_associacao`, `autor_e_bot`, `autor_e_autor_pr`, `corpo`, `caminho`, `linha`, `criado_em`, `em_resposta_a`, `desatualizado`, `resolvido`, `resolvido_por` |
| `comentarios_conversa_Pn` | `repo_id`, `pr_id`, `comentario_id` | `autor_login`, `autor_tipo`, `autor_associacao`, `autor_e_bot`, `autor_e_autor_pr`, `corpo`, `criado_em` |
| `commits_pr_Pn` | `repo_id`, `pr_id`, `sha` | `posicao`, `commit_em`, `autor_login` |

O `corpo` é gravado sem truncar e sem alterar (vírgulas, aspas, quebras de linha, emoji e textos de 1 MB voltam iguais nos dois adaptadores). Uma conta removida aparece com `autor_login = ghost` e `autor_tipo = unknown`. Uma linha que a origem entregou sem `id` (nunca acontece no GitHub) recebe o id sintético `<pr>:<tipo>:<posição>`.

**Coleta.** Busca (GraphQL) os PRs integrados na branch padrão com `merged_at` em `(R0, R5]`. A busca é dividida em intervalos de tempo para ficar abaixo do teto de 1.000 resultados por consulta. Todos os PRs do intervalo vêm completos (reviews, comentários, commits e arquivos) e todos são gravados. Ficam de fora só os que não pertencem ao censo: não integrados, de outra base, sem o commit de merge ou o pai (não dá para extrair o código deles) e fora das janelas.

**Elegibilidade (só para a amostra de ΔI e para o C9).** A coleta não usa mais estas regras. Elas continuam definindo de quais PRs sai a amostra de ΔI (para o cálculo do piloto seguir funcionando; a remoção do ΔI e do ASI do piloto ainda não foi feita e fica para um plano de limpeza posterior) e o critério C9 da seleção. Valem nesta ordem, e a primeira que reprova tira o PR:

1. Integrado na branch padrão, com o commit de merge e o commit pai conhecidos.
2. O autor não é bot.
3. Pelo menos um revisor humano diferente do autor.
4. Pelo menos um arquivo de produção alterado.

Arquivo de produção, por linguagem:

| Linguagem | É produção |
|---|---|
| TypeScript | `.ts`, `.tsx`, `.mts` e `.cts`, exceto declarações (`.d.ts`), `*.config.ts`, arquivos com `.test.` ou `.spec.` no nome e pastas `__tests__`, `__mocks__`, `test`, `tests`, `e2e` e `fixtures` |
| Python | `.py`, exceto pastas `tests`, `test`, `testing`, `docs`, `examples` e `benchmarks`, e arquivos `conftest.py`, `setup.py`, `noxfile.py`, `tests.py`, `test.py`, `test_*.py`, `*_test.py` e `*_tests.py` |

**Amostra de ΔI.** Entre os PRs coletados que satisfazem a regra de elegibilidade acima e têm `n_modulos_tocados` maior ou igual a 1, sorteia 3 (`selection.delta_sample_size`, sorteador derivado com o rótulo `delta:<repo_id>`). Eles recebem `amostra_delta = 1`; os outros, `0`. Com menos de 3 candidatos, o log registra `only N eligible pull requests for the delta sample (expected 3; ...)` e a etapa grava os que há. O sorteio de 20 PRs por repositório (`selection.prs_per_repo`) deixou de existir; a chave no `revarq.toml` é recusada.

**Colunas calculadas.**

| Coluna | Como é calculada |
|---|---|
| `janela` | `W1` a `W5`, pela data de `merged_at` e as datas das releases; vazia para o PR que só pertence à grade fixa (veja `janela_fixa`) |
| `parent_sha` | Primeiro pai do commit de merge |
| `autor_login` | Login do autor do PR; `ghost` quando a conta foi removida |
| `autor_e_bot` | `1` se o autor é bot (tipo `Bot`, login terminado em `[bot]`, `bots.extra_logins` ou agente de IA) |
| `autor_e_agente_ia` | `1` se o login do autor está na lista de agentes de IA: a lista padrão (`copilot-swe-agent`, `devin-ai-integration[bot]`, `chatgpt-codex-connector[bot]`) somada a `bots.ai_agent_logins` |
| `teve_revisao_humana` | `1` se houve review ou comentário inline de humano que não é o autor (`n_revisores` maior ou igual a 1) (mesma ressalva de `n_revisores` abaixo: definição do piloto, não a do v1.3) |
| `n_revisores` | Humanos distintos com review ou comentário de revisão, sem o autor, bots e contas removidas **Não é o "review humano válido" do documento v1.3 (6.2).** Estes dois campos são do contrato do piloto: contam também reviews enviados depois do merge, `COMMENTED` sem corpo nem comentário inline e `DISMISSED`. As métricas v1.3 (DR, TI, AR, NR, SAR) não os usam: `revarq-compute-study-metrics` refaz cada PR dos reviews brutos e aplica a regra v1.3. Conferido na rodada de 5 repositórios (2026-10-17): 52 de 2.603 PRs diferem entre o campo e a regra v1.3, e as métricas por repositório recalculadas à parte coincidem com `repository_metrics` nos 30 valores comparados. |
| `n_comentarios` | Comentários de revisão inline mais comentários da conversa de humanos que **não são o autor do PR** (login comparado sem diferenciar maiúsculas); bots e contas removidas ficam de fora, e o texto de um review não é contado (L5 do protocolo; ver [o que mudou em relação ao piloto](#o-que-mudou-em-relacao-ao-piloto)) |
| `n_iteracoes` | Commits do PR com data posterior ao primeiro review de um humano que não é o autor (D4). Sem review, 0 |
| `tempo_merge_h` | Horas entre `created_at` e `merged_at` |
| `arquivos_alterados` | Total de arquivos do PR (todos, inclusive teste e documentação) |
| `n_arquivos_producao` | Arquivos alterados que são código de produção da linguagem do repositório (tabela acima); é o denominador de `dr` e de `ar` |
| `arquivos_discutidos` | Arquivos de produção distintos do PR com pelo menos um comentário inline de humano que não é o autor |
| `linhas_alteradas` | Linhas adicionadas mais removidas |
| `tipo_pr` | `feat`, `fix`, `refactor`, `chore` ou `other` (D5): primeiro pelo prefixo do título, depois pelas labels; sem correspondência, `other`. A tabela é a de `tipo_pr.example.toml`, ou a do arquivo apontado por `run.pr_type_table` |
| `modulos_tocados` | Módulos com pelo menos um arquivo de produção alterado, no layout da release que fecha a janela do PR |
| `n_modulos_tocados`, `total_modulos` | Tamanho dessa lista e número de módulos de produção nesse layout |
| `amostra_delta` | `1` se está entre os 3 do ΔI. É calculada no fim, sobre todos os PRs gravados do repositório (os de execuções anteriores e os novos), e só reescreve `pr_dados` se alguma marca mudou |
| `titulo`, `rotulos` | Título e rótulos do PR. `rotulos` é uma lista JSON (um rótulo pode ter `;` ou aspas) |
| `autor_associacao`, `mesclado_por` | `authorAssociation` do autor e login de quem integrou; vazios se o GitHub não informou |
| `pronto_para_revisao_em` | Instante em que o PR ficou pronto para revisão (`created_at` se nunca foi rascunho; vazio se ainda é rascunho ou a fonte não informou) |
| `primeira_revisao_em` | O menor instante entre os reviews e os comentários inline de **humanos que não são o autor** (bots, contas removidas e o autor ficam de fora, como em `n_revisores`); comentário de conversa não conta. Vazio sem nenhum sinal |
| `pais_do_merge`, `metodo_de_merge`, `numero_no_assunto_do_merge` | Pais do commit de merge (separados por `;`); método inferido (`merge` com 2 ou mais pais, `squash` com 1 pai e `(#N)` do próprio PR no fim do assunto, senão `unknown`; `rebase` nunca é inferido); número de PR citado no assunto (`(#N)` no fim ou `Merge pull request #N`) |
| `base_ref`, `em_pilha` | Branch base do PR e `1` se não é o branch padrão (no censo, sempre `0`) |
| `adicoes`, `delecoes`, `arquivos_alterados_total`, `n_commits` | Totais informados pelo GitHub (podem passar das linhas gravadas se o PR foi truncado); vazios se a fonte não informou |
| `truncado`, `pr_grande` | `1` se alguma conexão do PR ficou incompleta; `1` com 100 arquivos ou mais |
| `cria_ou_remove_modulo` | Preenchida por `extract-pr-edges` (veja a seção dela); vazia até a etapa rodar e nos PRs cuja extração falhou |
| `janela_fixa` | Número de 1 a `study.window_count` da janela fixa de 30 dias que contém `merged_at`, ou vazio fora da grade ou sem `[study]` (veja "Janela fixa" abaixo) |

**Gravação atômica por PR e retomada.** Cada PR é gravado com todas as suas linhas de detalhe de uma vez (`PullRequestStore.save`), e a garantia é: **uma linha em `pr_dados` significa que todos os filhos do PR estão gravados**. No SQLite é uma transação nas seis tabelas (nada aparece pela metade). No CSV não há transação entre arquivos: os filhos são gravados primeiro e a linha do PR por último, então uma queda no meio pode deixar linhas filhas sem a linha do PR, e esse PR é refeito (as linhas filhas do PR são sempre trocadas, nunca acumuladas). Veja [resiliência](resiliencia.md#gravação-de-um-pr-e-retomada-da-coleta).

A retomada consulta o **armazenamento**, não o checkpoint: os PRs que já estão em `pr_dados` não são completados nem montados de novo (a fonte recebe os números como `known`), e a unidade só fica `ok` depois do último PR e da marca da amostra de ΔI. `--force` apaga os PRs do repositório (nas seis tabelas) e coleta tudo de novo.

**Controle de qualidade da coleta (protocolo 7.12).** Ao concluir cada repositório, a etapa grava uma linha em `logs/qc_coleta_Pn.csv` (um CSV de log, também com `storage.adapter = "sqlite"`), com as colunas `repo_id`, `prs_no_armazenamento`, `soma_das_buscas`, `sobreposicoes_nas_bordas`, `buscas_no_teto_de_1000`, `prs_truncados`, `prs_anomalos` e `ok`:

| Coluna | Significado |
|---|---|
| `prs_no_armazenamento` | PRs com linha em `pr_dados` para o repositório (os de execuções anteriores e os novos) |
| `soma_das_buscas` | Soma do `issueCount` de cada subintervalo de busca (`NA` se a fonte não registrou as buscas) |
| `sobreposicoes_nas_bordas` | PRs contados em duas buscas, ou na borda inicial: o qualificador `merged:` é inclusivo nas duas pontas, e a janela é `(início, fim]`. Só PRs integrados exatamente numa borda de subintervalo contam aqui; qualquer outro PR repetido ou fora da janela é anomalia |
| `buscas_no_teto_de_1000` | Buscas cujo total chegou a 1.000 (deve ser 0). Um subintervalo com exatamente 1.000 resultados também é dividido |
| `prs_truncados` | PRs marcados `truncado = 1` |
| `prs_anomalos` | PRs que a busca devolveu e a coleta descartou (dado ruim, fora da janela, repetido fora das bordas) |
| `ok` | `1` só se `prs_no_armazenamento = soma_das_buscas - sobreposicoes_nas_bordas`, `buscas_no_teto_de_1000 = 0` e `prs_truncados = 0`; senão `0` |

A soma não depende da retomada: a busca é refeita inteira a cada execução (os `issueCount` incluem os PRs que já estavam gravados, que só deixam de ser completados), então uma coleta retomada continua comparável com o total gravado. Se o repositório ganhar PRs entre duas execuções, a soma passa do armazenamento e o controle reprova; use `--force` para recoletar. Uma unidade que falha não grava linha. A etapa de validação (8) relê a contagem de PRs e de truncados do armazenamento, regrava a linha e **falha (código 1)**, citando cada repositório, quando `ok` é falso ou quando um repositório com PRs não tem linha.

**Falhas.** Dado ruim de um repositório (violação do contrato) falha só a unidade dele; os PRs gravados antes da falha ficam e a próxima execução continua do que falta. Falhas de rede ou rate limit esgotado também falham a unidade.

**Exemplos.**

```bash
uv run revarq-collect-prs --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-collect-prs --config revarq.toml --only apache__kafka --force
```

> **Consumo:** todos os PRs integrados em 5 janelas, com reviews, comentários, commits e arquivos, para cada titular. É uma etapa cara em rate limit, mas as respostas ficam em `brutos/` e uma nova execução as reaproveita.
>
> **Consulta com o texto (Plano 9):** a consulta de PRs agora também pede o texto de reviews, comentários inline e de conversa, os ids, o estado dos reviews, o tipo de conta, `authorAssociation`, quem integrou, os pais e o assunto do merge commit, `additions`/`deletions`/`changedFiles`, o autor de cada commit, o status de cada arquivo e o instante de "pronto para revisão". Como a consulta mudou, a chave de `brutos/` também mudou: **a primeira execução refaz todas as requisições** e os arquivos antigos de `brutos/` deixam de ser usados (podem ser apagados). Custo por chamada, no pior caso (todas as conexões cheias): 1.473 nós por PR, ou 36.825 nós com a página padrão de 25 PRs e 147.300 com a página máxima de 100, contra o limite de 500.000 nós do GitHub. O GraphQL não informa o caminho anterior de um arquivo renomeado, então `previous_path` fica vazio (as etapas `extract-pr-edges` e `validate-diff-local` obtêm o par de caminhos do git quando precisam; a tabela não é regravada). Um PR cuja conexão o GitHub não entrega por inteiro (a contagem informada de commits, de arquivos ou de pais do merge passa dos itens recebidos, ou ainda sobra página) é mantido e marcado com `truncado = 1`.

## Etapa 5: extrair as arestas de dependência

**O que faz.** Para cada commit que interessa, faz o checkout, roda o extrator da linguagem (dependency-cruiser ou grimp) e grava as dependências entre arquivos de produção do repositório.

```bash
uv run revarq-extract-edges --config revarq.toml
```

**Lê.** `repos_Pn.csv` (só titulares checados), `releases_Pn.csv`, `pr_dados_Pn.csv` e os clones. Não usa token.

**Escreve.** `dados/arestas_Pn.csv`. Colunas: `repo_id`, `commit_sha`, `arquivo_origem`, `arquivo_destino`, `extrator`. Os caminhos são relativos à raiz do repositório e `arquivo_origem` é o arquivo que importa. O `extrator` guarda a ferramenta e a versão, por exemplo `dependency-cruiser 18.5.0 (typescript 5.9.3)` ou `grimp <versão>`.

**Unidade: um commit.** A unidade é `owner__name@<sha>`. Os commits de cada repositório são os 6 das releases (`R0` a `R5`) e, para cada PR com `amostra_delta = 1`, o `parent_sha` e o `merge_commit_sha`, sem repetição. Cada unidade substitui as linhas daquele par repositório e commit.

**Filtro.** O extrator devolve as arestas brutas. O pipeline mantém só as arestas entre arquivos rastreados pelo git e classificados como de produção (as mesmas regras da etapa 4), remove arestas de um arquivo para ele mesmo e duplicatas. Bibliotecas externas e testes ficam de fora. Imports internos que o extrator reconhece mas não consegue ligar a um arquivo ficam de fora e são contados no log (`<unidade>: N unresolved imports`).

**"Extraído sem arestas" × "não extraído".** Um commit sem nenhuma linha em `arestas_Pn.csv` pode ser as duas coisas. Quem separa os casos é o checkpoint: unidade `ok` na etapa `extract-edges` significa que o commit foi extraído e, se não há linhas, o resultado tem zero arestas. Sem a unidade `ok`, o commit não foi extraído. As etapas 6 e 7 dependem dessa distinção. Por isso não edite `arestas_Pn.csv` nem `logs/progresso_Pn.csv` à mão.

**Falhas.** Erro da ferramenta (saída inválida, tempo limite, código de saída diferente de zero) ou do checkout falha só aquela unidade, com o motivo no checkpoint. Executável ausente (por exemplo, `npx`) é erro de configuração e encerra o comando com código 2. Se não for possível listar os commits de um repositório (releases inconsistentes), aparece uma unidade `owner__name@unlisted` com falha e a orientação `fix releases_Pn.csv`.

**Exemplos.**

```bash
uv run revarq-extract-edges --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-extract-edges --config revarq.toml --only apache__kafka --force
```

> A instalação do dependency-cruiser e do grimp, e as limitações de cada um, estão na página de [extratores](extratores.md). O clone é parcial (`--filter=blob:none`): o checkout de um commit novo busca os arquivos sob demanda e por isso usa a rede.

## Etapa 6: agregar o acoplamento por módulo

**O que faz.** Para cada release, calcula Ca, Ce e a instabilidade I de cada módulo, a partir das arestas da etapa 5.

```bash
uv run revarq-aggregate-coupling --config revarq.toml
```

**Lê.** `repos_Pn.csv` (titulares checados), `releases_Pn.csv`, `arestas_Pn.csv`, o checkpoint da etapa 5 e os clones (para o layout de módulos do commit da release).

**Escreve.** `dados/acoplamento_Pn.csv`. Colunas: `repo_id`, `release_idx`, `commit_sha`, `modulo`, `ca`, `ce`, `i`, `extrator`. Substitui as linhas da release.

**Unidade: uma release** (`owner__name@R<n>`), 6 por repositório.

**Cálculo.** Cada arquivo é mapeado para o seu módulo (layout D2 daquele commit, só com módulos de produção). Arestas dentro do mesmo módulo e arestas com ponta fora dos módulos são ignoradas.

- `ca`: número de módulos **distintos** que dependem deste módulo.
- `ce`: número de módulos **distintos** dos quais este módulo depende.
- `i = ce / (ca + ce)`, vazio quando `ca + ce = 0` (o módulo fica fora das médias).

Conta-se módulos vizinhos, não linhas de import. Todo módulo do layout aparece no arquivo, mesmo sem arestas.

**Extraído sem arestas × não extraído.**

- Commit extraído com zero arestas: todos os módulos saem com `ca = 0`, `ce = 0` e `i` vazio. Como não há linha de aresta para dizer qual extrator foi usado, a coluna `extrator` vem de qualquer outra linha do mesmo repositório (o menor nome). Se o repositório não tem nenhuma aresta em nenhum commit, a unidade falha (`no extractor name for ...`).
- Commit que a etapa 5 não extraiu: a unidade falha com `edges not extracted for ...; run revarq-extract-edges` e será refeita na próxima execução, depois de rodar a etapa 5.

**Exemplos.**

```bash
uv run revarq-aggregate-coupling --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-aggregate-coupling --config revarq.toml --force
```

## Etapa 7: calcular o ΔI de cada PR da amostra

**O que faz.** Para cada PR com `amostra_delta = 1`, compara a instabilidade dos módulos tocados antes e depois do merge.

```bash
uv run revarq-compute-delta --config revarq.toml
```

**Lê.** `repos_Pn.csv` (titulares checados), `pr_dados_Pn.csv`, `arestas_Pn.csv`, o checkpoint da etapa 5 e os clones.

**Escreve.** `dados/delta_pr_Pn.csv`. Colunas: `repo_id`, `pr_id`, `sha_pre`, `sha_pos`, `asi_pre`, `asi_pos`, `delta_i`, `delta_relativo`, `status_calculo` (`ok` ou `falha`). Substitui a linha do PR.

**Unidade: um PR** (`owner__name#<pr_id>`). `sha_pre` é o `parent_sha` e `sha_pos` é o `merge_commit_sha`. Os dois commits precisam ter sido extraídos na etapa 5.

**A regra do ΔI, lado a lado.** Em cada lado (antes e depois), o pipeline agrega o acoplamento do sistema inteiro naquele commit, com o layout de módulos daquele commit. Depois:

- `asi_pre` é a média de `i` dos módulos tocados pelo PR que **existem no layout do commit pai** e têm `i` definido.
- `asi_pos` é a média de `i` dos módulos tocados que **existem no layout do commit de merge** e têm `i` definido.
- `delta_i = asi_pos − asi_pre` e `delta_relativo = |delta_i| / n_modulos_tocados`.

Cada lado tem a sua média, então as duas podem ter populações diferentes. O caso típico é um módulo que o PR cria: ele só entra na média do lado em que existe, e o ΔI mistura a mudança de acoplamento com a mudança do conjunto de módulos. Módulos tocados que faltam no layout de um lado vão para o log (`touched modules missing from the layout`).

**Quando o ΔI falha.**

- Se um dos lados fica sem nenhum módulo tocado com `i` definido, o resultado é `status_calculo = falha` com os campos numéricos vazios. Isso é dado, não erro: o motivo (`no instability defined for the touched modules at <lado> commit`) vai para o log e a unidade conclui como `ok`. As etapas 10 e 11 ignoram o ΔI desses PRs.
- Se um dos commits não foi extraído, a linha `falha` também é gravada, mas a unidade falha (`edges not extracted for ...; run revarq-extract-edges`) e é recalculada na próxima execução.
- Commit extraído sem arestas é calculado normalmente. Como todos os `i` ficam vazios, o resultado costuma ser `falha`.
- Um PR repetido em `pr_dados_Pn.csv` falha a unidade (`duplicate pull request in pr_dados`).

**Exemplos.**

```bash
uv run revarq-compute-delta --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-compute-delta --config revarq.toml --force
```

## Etapa 8: validar os arquivos do integrante

**O que faz.** Confere os vinte arquivos `_Pn` do integrante (os seis do contrato, `snapshots`, as cinco tabelas de detalhe do PR, as duas do layout de módulos, as três do grafo por snapshot, `pr_arestas`, `modulo_janela` e `diff_local`) contra as regras da seção 3.9 do plano piloto e as do censo, e grava o relatório. Cada integrante roda antes de entregar os arquivos.

```bash
uv run revarq-validate --config revarq.toml
```

**Lê.** Os vinte arquivos `_Pn`: `repos`, `releases`, `pr_dados`, `arestas`, `acoplamento` e `delta_pr` (os seis do contrato), `snapshots`, `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa`, `commits_pr`, `modulos`, `modulos_resumo`, `arestas_snapshot`, `nao_resolvidos`, `snapshot_modulos`, `pr_arestas`, `modulo_janela` e `diff_local`; mais `logs/qc_coleta_Pn.csv` e `logs/justificativas_Pn.txt`. Funciona com os dois backends de armazenamento (`csv` e `sqlite`): lê pela mesma porta de armazenamento. Um arquivo (ou tabela) que não existe é lido como vazio, e as regras reportam o que faltar. A validação não usa a rede e ignora `--only` e `--force`.

**Escreve.** `logs/validacao_Pn.txt`, sempre por cima do anterior, e, quando há dados de snapshot, `logs/extratibilidade_Pn.csv` (a regra `unresolved_ratio_within_limit`). Com tudo certo, o arquivo tem só a palavra `OK`. Com problemas, tem uma linha por violação, no formato `[regra] arquivo chave: mensagem`, por exemplo:

```
[minimum_pull_requests] pr_dados.csv apache__kafka: repository has 17 pull request(s), minimum is 20
```

O comando também mostra as violações como unidades que falharam e termina com **código 1** se houver alguma.

Além das regras abaixo, a validação confere o controle de qualidade da coleta de PRs (`logs/qc_coleta_Pn.csv`, descrito na etapa 4): para cada repositório em que `ok` é falso, ou que tem PRs e não tem linha de controle, o relatório traz `[collection_qc_failed] qc_coleta.csv <repo_id>: <motivo>`. A validação regrava o arquivo com a contagem atual do armazenamento.

**As regras.** São vinte e uma regras, e cada uma é uma classe de `domain/validation/`:

| Regra (código) | O que confere |
|---|---|
| `window_matches_releases` | A `janela` de cada PR é a que o `merged_at` e as releases do repositório determinam. Se as releases não formam janelas, a violação aponta `releases.csv`. |
| `instability_matches_coupling` | `i = ce / (ca + ce)` (tolerância de 0,00005) e `i` vazio se e somente se `ca + ce = 0`. |
| `edge_commits_are_known` | Todo `commit_sha` de `arestas` é commit de uma release ou `sha_pre`/`sha_pos` de um ΔI do mesmo repositório. |
| `edge_paths_are_relative` | Origem e destino das arestas são caminhos relativos: sem espaços nas pontas, sem `/` ou `\` no início, sem letra de unidade, sem `~`, sem `://` e sem segmento `..`. |
| `extractor_consistent_per_repo` | Cada repositório tem um único extrator, igual em `arestas` e `acoplamento`, e nunca vazio. |
| `starter_has_all_releases` | Todo titular tem `R0` a `R5` em `releases` e em `acoplamento`, o `commit_sha` do acoplamento é o da release e não há índice além de `R5`. |
| `minimum_pull_requests` | Todo titular tem pelo menos 20 PRs coletados (o total do censo, não uma amostra), salvo justificativa. |
| `child_row_without_pull_request` | Toda linha de `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr` tem o seu PR em `pr_dados` (sobra de uma gravação interrompida no CSV). |
| `comment_count_matches_rows` | `n_comentarios` do PR é o número de linhas de comentário (inline e de conversa) de humanos que não são o autor, bots nem contas removidas. |
| `file_count_matches_rows` | `arquivos_alterados` do PR é o número de linhas de `pr_arquivos` dele. |
| `fixed_window_matches_merge_date` | `janela_fixa` de cada PR é a janela da grade que contém `merged_at` (vazia fora dela); só confere com `study.window_end` configurado, e então um PR sem `janela` nem `janela_fixa` também é violação. |
| `snapshots_cover_the_grid` | Cobertura e coerência de `snapshots` (veja a etapa de snapshots): uma linha por janela e repositório do roster quando `[study]` tem `window_end`, datas de commit que não recuam e SHA que só se repete em janelas seguidas. |
| `truncated_pull_request_unmarked` | Nenhum PR tem menos linhas de arquivo ou de commit do que `arquivos_alterados_total` ou `n_commits` sem estar marcado `truncado`. |
| `modules_cover_the_layout` | Para cada repositório com `modulos_resumo`: nenhum arquivo de produção do escopo das regras de módulo fica sem dono (`n_arquivos_sem_dono = 0`), os `n_arquivos` dos módulos somam `n_arquivos_producao` e `n_modulos` é o número de linhas de `modulos`. Linhas de `modulos` sem resumo também são violação. |
| `no_container_module` | A `raiz` de um módulo não contém a `raiz` de outro, salvo no módulo `core` (regras `python_core` e `ts_src_core`), que só possui o que os submódulos não possuem. |
| `unresolved_ratio_within_limit` | Para cada repositório com dados de snapshot: todo snapshot com arestas ou módulos tem o registro de `nao_resolvidos` completo (uma linha por tipo, L14) e a razão `(workspace + alias) / arestas medidas`, agregada nos snapshots, não passa de `[study] unresolved_ratio_max` (veja a etapa `extract-snapshot-edges`). Grava também `logs/extratibilidade_Pn.csv`. |
| `pr_edges_cover_the_census` | Todo PR com `janela_fixa` e ao menos um arquivo de produção tem uma linha em `pr_arestas` (veja a etapa `extract-pr-edges`). Acusa os PRs sem linha. |
| `pr_edges_consistency` | `churn_total = churn_entre + churn_intra`, `|delta_fronteira| <= churn_entre`, versões por arquivo e marcas coerentes com `pr_dados` e `pr_arquivos`. |
| `module_window_complete` | Para cada repositório com `snapshot_modulos`: `modulo_janela` tem uma linha para cada par (módulo de `modulos`, janela de `snapshot_modulos`), e nenhuma a mais (veja a etapa `aggregate-module-windows`). Acusa um par por violação. |
| `diff_local_gate` | Só confere quando `diff_local` tem linhas (veja `validate-diff-local`). Reprova se a concordância média de uma linguagem fica abaixo de `[study] diff_local_min_agreement`, se um PR tem aresta alterada com a origem fora dos arquivos do PR (uma violação por PR) ou se, num repositório, a lista do `git diff --name-only` coincide com a de `pr_arquivos` em menos de 90% dos PRs sorteados. |
| `delta_sample_consistency` | `amostra_delta = 1` se e somente se há linha em `delta_pr`, não há `delta_pr` sem PR e cada titular tem exatamente 3 PRs na amostra, e cada PR da amostra cumpre a regra de elegibilidade (autor que não é bot nem `ghost`, revisão humana e arquivo de produção). |

Os limites das regras (6 releases, 20 PRs e 3 PRs de ΔI) são os padrões do código e não mudam com `[selection]`.

Duas violações vêm da leitura, não de regras:

- `format`: o arquivo não pôde ser lido (cabeçalho com colunas faltando, sobrando ou fora de ordem; número de células errado; valor fora do formato, como SHA que não tem 40 caracteres, data fora de UTC, `NA` ou `-` no lugar de vazio; ou registro que quebra uma invariante, como `merged_at` antes de `created_at`, `arquivos_discutidos` maior que `n_arquivos_producao`, ou este maior que `arquivos_alterados` ou `i` fora de [0, 1]). A leitura descarta o arquivo inteiro, então as regras seguintes o veem vazio. Corrija o `format` primeiro.
- `duplicate_key`: a mesma chave aparece mais de uma vez no arquivo (vale para as vinte tabelas).

**Justificativas.** Um titular com menos de 20 PRs coletados só passa se estiver em `logs/justificativas_Pn.txt`, uma linha por repositório no formato `<repo_id>: <motivo>`. Linhas vazias e linhas que começam com `#` são ignoradas. A justificativa vale só para a regra `minimum_pull_requests`. Uma linha mal formada (sem `:`, motivo vazio ou `repo_id` inválido) é erro de configuração, com o número da linha, e o comando termina com código 2. Exemplo do arquivo:

```
# repositórios com menos de 20 PRs integrados nas janelas
apache__kafka: só 18 PRs integrados nas cinco janelas
```

## Etapa 9: consolidar os arquivos dos integrantes

**O que faz.** Junta os arquivos dos seis integrantes em arquivos únicos e gera a lista final de titulares.

```bash
uv run revarq-consolidate --config revarq.toml
```

**Lê.** Os arquivos `_P1` a `_P6` de `releases`, `snapshots`, `pr_dados`, `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa`, `commits_pr`, `arestas`, `acoplamento`, `delta_pr`, `modulos`, `modulos_resumo`, `arestas_snapshot`, `nao_resolvidos`, `snapshot_modulos`, `pr_arestas`, `modulo_janela`, `diff_local` e `repos`, todos em `dados/` (o `diff_local`, em `validacao/`). Arquivo de integrante ausente conta como vazio. A consolidação não valida; rode a etapa 8 de cada integrante antes.

**Conferência do prefixo global (`revarq-check-prefix`).** Antes de gravar qualquer coisa, a consolidação roda a conferência da seção 4.5 do documento v1.3 (e o comando `uv run revarq-check-prefix --config revarq.toml` a roda sozinha): une `candidatos_decisao_Pn` dos integrantes, tira o repositório repetido por `databaseId` (vale o de menor posição) e confere que todas as máquinas avaliaram e resolveram a sua fatia até a posição do aprovado de número `selection.target_approved`. Uma máquina que parou antes recusa o conjunto (código 1), dizendo qual. Sem decisões do funil (coleta do piloto), não faz nada. Veja [coleta em grupo](coleta_em_grupo.md).

**Escreve.**

- `dados/repos_consolidado.csv`: todas as linhas de `repos` dos seis integrantes (titulares, reservas e rejeitados).
- `dados/repos_final.csv`: só os repositórios `titular`. É a lista congelada do estudo.
- `dados/releases_consolidado.csv`, `snapshots_consolidado.csv`, `pr_dados_consolidado.csv`, `pr_arquivos_consolidado.csv`, `reviews_consolidado.csv`, `comentarios_inline_consolidado.csv`, `comentarios_conversa_consolidado.csv`, `commits_pr_consolidado.csv`, `arestas_consolidado.csv`, `acoplamento_consolidado.csv`, `delta_pr_consolidado.csv`, `modulos_consolidado.csv`, `modulos_resumo_consolidado.csv`, `arestas_snapshot_consolidado.csv`, `nao_resolvidos_consolidado.csv`, `snapshot_modulos_consolidado.csv`, `pr_arestas_consolidado.csv`, `modulo_janela_consolidado.csv` e `diff_local_consolidado.csv` (este em `validacao/`): só as linhas dos repositórios de `repos_final.csv`.

As colunas são as dos arquivos `_Pn`.

**Conflito entre integrantes.** Se a mesma chave aparece em arquivos de integrantes diferentes (mesmo em um repositório descartado), a etapa aborta com `ContractViolation` (`<arquivo>: key <chave> appears in members P1, P2`) e código 1, antes de gravar qualquer arquivo. O arquivo volta ao dono para correção. As gravações são feitas por inteiro (`overwrite`): rodar de novo reconstrói os consolidados, e uma falha no meio de uma rodada se resolve rodando de novo.

## Etapa 10: calcular as métricas

**O que faz.** Calcula as métricas de cada PR e de cada release sobre os consolidados.

```bash
uv run revarq-compute-metrics --config revarq.toml
```

**Lê.** Para as métricas do piloto: `dados/pr_dados_consolidado.csv`, `delta_pr_consolidado.csv`, `acoplamento_consolidado.csv` e `releases_consolidado.csv`. Para as tabelas do protocolo (só com `[study].window_end`): também `repos_consolidado.csv` (a linguagem dos titulares), `reviews_consolidado.csv`, `comentarios_inline_consolidado.csv`, `comentarios_conversa_consolidado.csv`, `pr_arestas_consolidado.csv` e `modulo_janela_consolidado.csv`. Com os consolidados de PRs ou de releases vazios ou ausentes, a etapa aborta com `run revarq-consolidate first; run revarq-validate` e código 1 (a exigência de releases vale mesmo para a parte nova). Ignora `--only` e `--force`; aceita `--jobs` e o ignora.

**Escreve** (por inteiro a cada execução):

- `metricas/metricas_pr_consolidado.csv`. Colunas: `repo_id`, `pr_id`, `dr`, `ti`, `ar`, `sar`, `delta_i`, `delta_relativo`, `linhas_alteradas`, `modulos_prop`, `tipo_pr`.
- `metricas/metricas_release_consolidado.csv`. Colunas: `repo_id`, `release_idx`, `asi`, `delta_i_release`, `sar_medio_periodo`.
- Com `[study].window_end`: `metricas/metricas_pr_sar_consolidado.csv` e `metricas/metricas_modulo_janela_consolidado.csv` (as tabelas do protocolo, descritas abaixo). Com `sqlite`, as quatro são tabelas de `revarq_consolidado.sqlite`.

**Fórmulas por PR.**

| Métrica | Fórmula |
|---|---|
| `dr` (densidade de revisão) | `n_comentarios / n_arquivos_producao` |
| `ti` (taxa de iteração) | `n_iteracoes / dias_abertos`, com `dias_abertos = max(tempo_merge_h / 24, 1)` (D6) |
| `ar` (abrangência relativa) | `arquivos_discutidos / n_arquivos_producao` |
| `sar` (score de atividade de revisão) | `0,25 × norm(dr) + 0,25 × norm(ti) + 0,25 × norm(ar) + 0,25 × norm(n_revisores)` (D1) |
| `modulos_prop` | `n_modulos_tocados / total_modulos` (com `total_modulos` menor que 1 a etapa aborta) |
| `delta_i`, `delta_relativo` | Os de `delta_pr_consolidado.csv`, só para PRs com `status_calculo = ok`; vazios nos demais |
| `linhas_alteradas`, `tipo_pr` | Copiados de `pr_dados` |

`norm` é a normalização min-max `(x − mínimo) / (máximo − mínimo)`, ajustada sobre **todos** os PRs consolidados com `n_arquivos_producao` maior ou igual a 1 (um PR só de testes ou documentação não tem DR nem AR e fica sem linha em `metricas_pr`). Uma coluna constante contribui 0 ao SAR.

**População das métricas do piloto.** O cálculo de `metricas_pr` não filtra nada além de `n_arquivos_producao ≥ 1`: PRs de bot, de agente de IA e sem revisão entram nas métricas e no ajuste do min-max (para PRs sem revisão humana, `dr`, `ar` e `n_revisores` valem 0). As fórmulas acima são as do piloto (min-max), só que com o DR sem o autor. O SAR por ranks, o residual e o encolhido do protocolo estão nas tabelas novas, abaixo, e usam a população principal.

**Fórmulas por release.**

| Métrica | Fórmula |
|---|---|
| `asi` | Média de `i` dos módulos da release com `i` preenchido; vazio se nenhum tem |
| `delta_i_release` | `asi(r) − asi(r−1)`; vazio em `R0` e quando um dos dois `asi` falta |
| `sar_medio_periodo` | Média do `sar` dos PRs da janela que fecha na release `r`; vazio em `R0` e sem PRs |

Um delta repetido, um delta de PR desconhecido, um acoplamento de release desconhecida ou um PR sem métrica abortam a etapa com `ContractViolation` e a sugestão de rodar `revarq-validate`.

**Tabelas novas do protocolo v2 (Plano 11).** As saídas acima são o piloto, mantido como análise exploratória e inalterado. Com `[study].window_end` configurado, a etapa grava também:

- `metricas/metricas_pr_sar_consolidado.csv`, uma linha por PR da **população principal**: PRs integrados do censo dos repositórios titulares, com `janela_fixa` definida e `n_arquivos_producao ≥ 1`. PRs sem revisão, de bot e de agente de IA **ficam**, marcados (saem só nas sensibilidades da etapa 11). O nome tem o sufixo `_sar` porque `metricas_pr` é o arquivo legado. Colunas: `repo_id`, `pr_id`, `linguagem`, `janela_fixa`, os componentes `dr`, `ti`, `ar`, `nr` (número de revisores, inclui 0), `n_aprovacoes`, `n_changes_requested` (reviews de humanos que não são o autor), `horas_ate_primeira_revisao` (da data de "pronto para revisão", ou da criação, até a primeira revisão humana; vazio sem revisão), `n_comentarios_conversa` (de humanos que não são o autor), `fracao_comentarios_autor` (fração dos comentários inline e de conversa de contas não-bot e não-ghost que é do autor; vazio sem comentários), os índices `sar`, `sar_minmax`, `sar_winsor`, `sar_residual`, os controles `linhas_alteradas`, `arquivos_alterados`, `n_modulos_tocados`, `tipo_pr`, e as marcas `e_bot`, `e_agente_ia`, `teve_revisao_humana`, `cria_ou_remove_modulo` (vazia enquanto `extract-pr-edges` não a preencheu) e `pr_grande`.
- `metricas/metricas_modulo_janela_consolidado.csv`, uma linha por linha de `modulo_janela` dos titulares: `repo_id`, `modulo`, `janela`, `linguagem`, `n_prs`, `sar_medio`, `sar_encolhido`, `b`, `b_anterior`, `crescimento_relativo`, `crescimento_absoluto`, `crescimento_por_30_dias` (os cinco últimos vêm de `modulo_janela`, sem alteração). Não há mínimo de PRs por unidade: a tabela guarda `n_prs`, e o corte é da etapa 11.

| Índice | Definição |
|---|---|
| `sar` (principal) | Média simples dos ranks percentis de `dr`, `ti`, `ar` e `nr`, ajustados na população principal inteira, todas as linguagens juntas (um único conjunto). Rank percentil `(r − 1) / (n − 1)`, com a média dos ranks nos empates; coluna constante dá 0,5. O PR sem nenhuma revisão ocupa os menores ranks de `nr` e `ar` |
| `sar_minmax` | Sensibilidade: média dos quatro componentes com min-max, ajustado na mesma população principal (o `sar` do piloto, em `metricas_pr`, é ajustado sobre todos os PRs com arquivo de produção) |
| `sar_winsor` | Sensibilidade: como o min-max, depois de cortar cada componente em p1 e p99 (interpolação linear) |
| `sar_residual` | Resíduo do `sar` num OLS sobre `log1p(linhas_alteradas)`, `log1p(arquivos_alterados)`, `n_modulos_tocados`, o tipo do PR e o repositório (dummies de efeito fixo). Vazio nos PRs de um repositório que tem um só PR na população (ele não tem variação interna) |
| `sar_encolhido` | Para cada módulo × janela, a média do `sar` dos PRs da população principal com `pr_arestas` `ok` que tocaram o módulo na janela fixa do PR, encolhida em direção à média global (de todas as observações PR × módulo, cada uma com peso 1) por `n / (n + k)`, com `k = σ²dentro / τ²entre` estimado pelo método dos momentos (ANOVA de efeitos aleatórios, sem iteração). Um PR que toca dois módulos entra nas duas unidades |

Casos de borda do `sar_encolhido`: unidade sem PR fica vazia; unidade com 1 PR é encolhida como qualquer outra; se `τ²entre` estimado é 0 (nenhuma variação além do ruído), toda unidade recebe a média global; se `σ²dentro` é 0 com `τ²entre` positivo, ninguém é encolhido; se só uma unidade tem PR, ela fica com a própria média; se nenhuma unidade tem 2 ou mais PRs, `σ²dentro` não é estimável e nenhuma recebe estimativa (tudo vazio). `sar_medio` é a média simples, sem encolhimento. Os valores são limitados a [0, 1] para tirar erro de ponto flutuante.

Sem `[study].window_end`, ou sem PRs com janela fixa, a parte nova é pulada com um aviso (`modulo_janela` ou `pr_arestas` vazios pulam só a segunda tabela).

## Métricas v1.3 (`compute-study-metrics`)

**O que faz.** Calcula, sobre os PRs que o funil já gravou, as métricas do documento v1.3 (seções 6.3 e 7.2): DR, TI, AR e NR do repositório (RQ1), o nível de atividade de revisão (SAR, de 0 a 1) de cada PR, a exposição `x_k` do repositório em cada janela de 90 dias (RQ4) e a confiabilidade dessa exposição. Não usa releases nem a grade de 30 dias das etapas anteriores: o calendário é o `STUDY_CALENDAR` (13 janelas `[início, fim)` de 90 dias a partir de 2023-07-01 mais o resto de 41 dias, corte *as-of* em 2026-10-24T00:00Z).

```bash
uv run revarq-compute-study-metrics --config revarq.toml
```

**Lê.** Os consolidados `repos`, `pr_dados`, `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr` (rode `revarq-consolidate` antes) e `candidatos_decisao_Pn` de cada integrante, para saber quem é elegível a RQ2, RQ3 ou RQ4. Sem PRs consolidados ou sem decisões, aborta (`ContractViolation`): sem as decisões a população de ajuste dos ranks não existe e adivinhá-la mudaria o SAR. Ignora `--only` e `--force`.

**Escreve** (por inteiro a cada execução; as mesmas entradas dão os mesmos bytes):

| Tabela | Uma linha por | Colunas principais |
|---|---|---|
| `metricas_repositorio` | repositório titular | `n_prs_humanos`, `n_prs_revisados`, `dr`, `ti_horas`, `ar`, `nr` e as características da RQ1: `linhas_producao` (snapshot final), `idade_anos` (em 2026-10-24), `tem_ci` e `n_autores_prs` (autores humanos de PR no período, o proxy de contribuidores; vazias sem a evidência) |
| `metricas_pr_v13` | PR da população de ajuste | `janela` (vazia no resto de 41 dias), `c_pr`, `i_pr`, `a_pr`, `n_pr`, `n_reviews_validos`, `rank_c/i/a/n`, `sar`, `sar_igual`, `sar_residual` |
| `metricas_repo_janela` | repositório e janela (1 a 13) | `n_prs`, `n_prs_revisados`, `x_k` (vazio abaixo de `n_min` PRs revisados), `elegivel_rq4` |
| `metricas_modulo_total` | módulo do layout (RQ2) | `n_prs`, `sar_medio`, `sar_encolhido` (período inteiro, 3 PRs ou mais), `i_final`, `b_final`, `n_arquivos_final` (snapshot final, vazios se ele não vale) |
| `metricas_confiabilidade_v13` | escopo (`rq4`) | `n_unidades`, `n_observacoes`, `icc`, `tamanho_mediano`, `confiabilidade`, `veredito` |

**Repositório (período inteiro, PRs de autor humano mesclados em `[2023-07-01, 2026-10-24)`).** `DR` = PRs com ao menos um review válido ÷ PRs; `TI` = mediana, em horas, de `createdAt` ao primeiro review válido; `AR` = reviews válidos ÷ PRs revisados; `NR` = revisores humanos distintos. Denominador zero é vazio (`NA`), nunca 0. **Review válido:** de humano que não é o autor, nem bot, agente de IA ou `ghost`, com `submittedAt` até o merge e antes do corte; `APPROVED` e `CHANGES_REQUESTED` sempre contam, `COMMENTED` conta com corpo ou comentário inline, `DISMISSED` e `PENDING` não.

**Os quatro fatores do PR** (só PRs de autor humano com ao menos um arquivo de produção; arquivo de produção é o gravado em `pr_arquivos.producao`):

| Fator | Definição |
|---|---|
| `c_pr` (comentários) | comentários humanos que não são do autor (inline, corpo de review válido e conversa), até o merge, ÷ arquivos de produção alterados |
| `i_pr` (iterações) | commits depois do primeiro review válido ÷ `max(dias abertos, 1)`; 0 sem review válido |
| `a_pr` (abrangência) | arquivos de produção com comentário inline humano ÷ arquivos de produção; um comentário no caminho antigo de um arquivo renomeado cobre o novo |
| `n_pr` (revisores) | revisores humanos distintos nos reviews válidos |

**SAR: média ponderada, com peso e justificativa por fator.** Cada fator vira rank percentil `(r − 1) / (n − 1)` (empate = média dos ranks) sobre a **população de ajuste**: PRs humanos mesclados no período, com ao menos um arquivo de produção, dos repositórios elegíveis a RQ2, RQ3 ou RQ4. O SAR do PR é `Σ peso × rank`, em [0, 1]. Os pesos ficam em `[study.sar]` do `revarq.toml` e **cada um traz a sua justificativa** (a seção é tudo ou nada; pesos sem justificativa ou que não somam 1 recusam a configuração). Os valores declarados no documento:

| Fator | Peso | Por quê |
|---|---|---|
| comentários | 0,30 | o vestígio mais direto de exame da mudança, mas é o que mais acontece e o mais fácil de inflar (revisor prolixo, conversa de ida e volta): não passa de 0,30 |
| abrangência | 0,30 | amplitude do exame; limitada a [0, 1] e não cresce com a quantidade de comentários nem com rebase |
| revisores | 0,25 | olhares independentes; em repositório pequeno reflete mais o tamanho da equipe, e quase todo PR tem 0 ou 1 |
| iterações | 0,15 | mostra que a revisão mexeu no código, mas é o mais ruidoso (o autor também empurra commits, o rebase reescreve `committed_at`) e é zero na maioria dos PRs |

O rank já tira a escala dos fatores; o peso é a forma explícita e auditável de dizer que o que acontece mais (comentários) não deve sobressair ao que acontece menos. `sar_igual` é a média simples (0,25 cada), a sensibilidade pré-declarada. `sar_residual` é o resíduo do OLS de `sar` sobre `log1p(linhas alteradas)`, `log1p(arquivos de produção)`, nº de módulos tocados e efeito fixo de repositório (o tipo do PR só entra como sensibilidade); repositório com um só PR na população fica sem resíduo.

**Janela e RQ4.** `x_k` é a média do `sar_residual` dos PRs mesclados na janela `k`; só vale com ao menos `n_min` (10) PRs revisados na janela. A confiabilidade (7.2) é o ICC(1) do `sar` dentro de repositório e janela, centrado por repositório, e `R = n·ICC / (1 + (n−1)·ICC)` com `n` a mediana dos PRs das unidades válidas: `R ≥ 0,5` confirmatória, `0,3 ≤ R < 0,5` confirmatória com atenuação, `R < 0,3` exploratória.

### Estrutura por módulo e par de snapshots (RQ3) e crescimento (RQ4)

Com `[study] snapshot_grid = "calendar"`, `revarq-collect-snapshots` grava 15 snapshots em vez da grade de 30 dias: a janela `w` da tabela é o `S_{w-1}`, ou seja, `S_0` a `S_13` (a cada 90 dias a partir de 2023-07-01) e o final `S_14`; cada um é o último commit **estritamente anterior** a `T_k`. `revarq-define-modules` congela o layout no `S_14` e `revarq-extract-snapshot-edges` grava, por snapshot, as arestas, os arquivos por módulo e a nova tabela `snapshot_cobertura` (arquivos de produção e arquivos que o extrator não leu). Um snapshot com cobertura de parse abaixo de 90% vale `NA`.

Com essas tabelas consolidadas, `revarq-compute-study-metrics` grava também:

| Tabela | Uma linha por | Colunas principais |
|---|---|---|
| `metricas_modulo_par` | módulo do layout e par `p` de 1 a 14 | `n_prs`, `sar_medio`, `sar_encolhido`, `sar_residual` (todos vazios com menos de 3 PRs), `n_arquivos_anterior`, `churn_entre`, `churn_total`, `i_anterior`, `i_posterior`, `motivo_na` |

O par `p` (1 a 13) vai de `S_{p-1}` a `S_p` e usa os PRs mesclados na janela `p`; o par 14 é o final de 41 dias (`S_13` a `S_14`), só sensibilidade. Só entram os repositórios elegíveis à RQ3.

- **`churn_entre(m)`** é o tamanho da diferença simétrica das arestas entre módulos que saem de arquivos de `m`, depois de mapear as renomeações do `git diff -M` (50%). **`churn_total`** soma as arestas dentro de `m`. A instabilidade `I = Ce / (Ca + Ce)` conta módulos distintos; `ΔI = i_posterior − i_anterior`, vazio se `Ca + Ce = 0` em um dos dois.
- **`NA`, nunca 0:** módulo sem arquivo de produção em um dos snapshots (`modulo_ausente`) ou snapshot ausente ou com cobertura abaixo de 90% (`snapshot_indisponivel`).
- **SAR encolhido por repositório:** cada observação perde a média do próprio repositório, `τ²` e `σ²` saem dos resíduos de todos os repositórios (ANOVA, sem iteração) e a média do repositório volta no fim. A unidade é puxada para o seu repositório, não para a média geral.
- **`metricas_repo_janela`** passa a trazer `arestas_entre` (`E_k`, do `S_k` ao fim da janela) e `crescimento` (`g_{k+1}`) para qualquer repositório com snapshots gravados, com a mesma regra de cobertura; sem snapshots, valem os insumos da evidência do funil (só para quem chegou ao A2).

O módulo de cada arquivo de PR vem do layout congelado (`modulos`), o mesmo que atribui o módulo às arestas. A grade antiga ainda é o padrão (`snapshot_grid = "legacy"`) e é a do `piloto_*`. No modo `calendar`, `revarq-aggregate-module-windows` continua valendo e conta, na linha do snapshot `w` (o `S_{w-1}`), os PRs da janela `w - 1`, o fim da qual o snapshot foi tirado (a linha do `S_0` não tem PRs), e `revarq-validate` confere a `janela_fixa` de cada PR contra o calendário de 90 dias: o PR dos 41 dias finais, depois da janela 13, fica sem janela e não é violação (não há janela por release).

### Os 14 snapshots intermediários e o A2

O A2 (RQ4: ao menos `k_min` = 4 pares `(x_k, g_{k+1})` válidos) deixou de ser sempre `INDETERMINADO`. No funil, depois do snapshot final, `IntermediateSnapshots` mede `S_0` a `S_13` (`T_k = 2023-07-01 + 90·k` dias; último commit **estritamente anterior** a `T_k`) com o layout congelado do snapshot final. Só roda para o repositório que já passou em A1, A3, S1 e S2 da RQ4: nos demais o custo (até 14 extrações) não mudaria a decisão. Cada snapshot com cobertura de parse abaixo de 90% vale `NA`; repositório mais novo que o snapshot também. Falha permanente de clone ou extração vira `FALHA` só do A2 (reavaliada no passe final), nunca `REPROVA`.

A evidência bruta guarda os insumos, não só a contagem: os PRs revisados de cada janela e o `E_k` de cada snapshot. Com eles, as sensibilidades `n_min = 8` e `k_min = 3` (7.3) saem sem nova extração.

## Etapa 11: analisar (RQ1 a RQ4)

**O que faz.** Responde às perguntas de pesquisa com tabelas e gráficos, a partir dos arquivos consolidados e das métricas.

```bash
uv run revarq-analyze --config revarq.toml
```

**Lê.** Para as análises do piloto: `metricas/metricas_pr_consolidado.csv`, `metricas/metricas_release_consolidado.csv`, `dados/pr_dados_consolidado.csv` e `dados/repos_consolidado.csv` (só os titulares). Para as do protocolo (só com `[study] window_end`): `metricas/metricas_pr_sar_consolidado.csv`, `metricas/metricas_modulo_janela_consolidado.csv` e `dados/pr_arestas_consolidado.csv`. Sem `[study] window_end`, qualquer arquivo do piloto ausente ou vazio aborta a etapa com `run revarq-compute-metrics first` e código 1, antes de qualquer análise. Com `window_end`, a falta dos dados do piloto (comum numa coleta nova, sem `delta_pr`) só pula as análises do piloto, com um aviso. Ignora `--only` e `--force`.

**RQ3 e RQ4 do documento v1.3 (`*_v13`).** Quando `revarq-compute-study-metrics` já rodou, a etapa também analisa as tabelas `metricas_modulo_par` e `metricas_repo_janela`; sem elas, essas análises são puladas e o resto não muda. O resultado vai para `analise/`:

| Arquivo | Conteúdo |
|---|---|
| `rq1_v13_descritivas` / `rq1_v13_associacoes` | RQ1 (descritiva e exploratória): descritivas de DR, TI, AR, NR, `nr_por_100_prs` e da fração de PRs sem revisão (`sem_revisao_por_repo`, `sem_revisao_agregada`); Spearman de cada métrica com `log(linhas)`, `log(autores de PR)`, idade, linguagem e CI, com IC por *bootstrap* de repositórios e `q_bh` (Benjamini-Hochberg dentro de cada conjunto); a sensibilidade `a1_30` fica só com repositórios de 30 ou mais PRs humanos |
| `rq2_v13_por_repositorio` / `rq2_v13_meta` | RQ2-A (exploratória): Spearman entre o SAR encolhido do módulo e `I` por repositório com 8 ou mais módulos válidos, e a meta-análise de efeitos aleatórios (DerSimonian-Laird, z de Fisher), com `I²` e um estrato por linguagem. Sensibilidades: `fronteira_b` e `instabilidade_i_parcial` (Spearman parcial por `log(arquivos)` e `log(PRs)` do módulo, sem p por repositório) |
| `rq2_v13_evolucao_e_k` | RQ2-D (descritiva): Mann-Kendall de `E_k` por repositório com 8 ou mais snapshots válidos, `tau`, `p` e `q_bh` |
| `rq3_v13_principal` | C1, parte A: logística de `churn_entre > 0` sobre o SAR residual do módulo, `log(arquivos em S_{k-1})` e linguagem, erro padrão agrupado por repositório; com menos de 50 repositórios, uma linha extra `parte_a_wild_bootstrap` traz o p do *wild cluster bootstrap* de escore (é ele que entra em Holm). O modelo leva também `log(PRs do módulo na janela)`, porque o churn cresce com o volume de mudança |
| `rq3_v13_prevalencia` | a guarda de viabilidade da logística: prevalência de `churn_entre > 0` (e de `churn_adicionado > 0`), eventos por parâmetro e `guarda` (`ok` com prevalência entre 10% e 90% e ao menos 10 eventos por parâmetro) |
| `rq3_v13_secundarias` | parte B (OLS de `log churn_entre` entre os pares com churn), ΔI, `churn_total` e as arestas adicionadas (`arestas_adicionadas_logit` e `_magnitude`) |
| `rq3_v13_robustez` | SAR encolhido, exposição defasada, par final de 41 dias e sem cada linguagem |
| `rq4_v13_principal` | C2: modelo misto `g_{k+1} ~ x_k + log E_k + log(nº PRs)_k + linguagem + (1\|repo)`, `g` truncado em p1/p99 |
| `rq4_v13_secundarias` / `rq4_v13_robustez` | sem truncar, p5/p95, `log(E_{k+1}/E_k)`, `exposicao_contemporanea` (`x_{k+1}` × `g_{k+1}`), `controle_crescimento_anterior` (`g_k` como controle) e sem cada linguagem |
| `rq4_v13_ols_agrupado` | o modelo principal em OLS com erro padrão agrupado por repositório (CR1): a referência quando há menos de 50 repositórios |
| `confirmatorias_v13` | estimativa e IC na escala do SESOI, `p` e `p_holm` (Holm entre C1 e C2) e o rótulo: apoiada, contrária, nulo informativo ou inconclusiva |
| `poder_v13` | n efetivo, rho mínimo detectável e confiabilidade, como em `poder` |

O efeito de C1 é a razão de chances por +1 DP de SAR residual (em log; SESOI `OR ≤ 0,83` ou `≥ 1,20`) e o de C2 é o β padronizado (SESOI `|β| ≥ 0,10`). Preveem-se efeitos **negativos** (H3, H4). O resultado é "inconclusiva" sempre que o efeito mínimo detectável (80%) passa do dobro do SESOI, com o n efetivo do delineamento `N_eff = n / (1 + (m − 1)·ICC)` (ICC do desfecho medido nos dados, nunca abaixo do nº de repositórios); em C1 o efeito é o log da razão de chances por DP, em C2 o rho. Se a confiabilidade da exposição (seção 7.2) rebaixa a RQ4 (`R < 0,3`, ou não estimável), C2 sai de Holm, sai sem rótulo e a classe das tabelas dele é `exploratoria`. O teste de C1 usa erro padrão agrupado e o bootstrap de repositórios das demais análises; o *wild cluster bootstrap* do documento (menos de 50 repositórios) ainda não existe.

**Escreve.** Em `analise/`, as análises do protocolo: `rq1_descritivas.csv`, `rq1_concentracao.csv`, `rq2_arestas_por_janela.csv`, `rq2_modelos.csv`, `rq2_comparacao.csv`, `rq2_tendencia_por_repo.csv`, `rq2_resumo_linguagem.csv`, `rq3_principal.csv`, `rq3_secundarias.csv`, `rq3_robustez.csv`, `rq4_principal.csv`, `rq4_secundarias.csv`, `rq4_robustez.csv`, `poder.csv` e `confiabilidade_sar.csv`; e as do piloto, exploratórias e com o mesmo cálculo de antes: `piloto_rq1_descritivas.csv`, `piloto_rq1_concentracao.csv`, `piloto_rq2_asi_por_release.csv`, `piloto_rq2_tendencia_por_repo.csv`, `piloto_rq2_resumo_linguagem.csv`, `piloto_rq3_correlacao.csv`, `piloto_rq3_regressao.csv`, `piloto_rq4_correlacao.csv` e `piloto_rq4_regressao.csv`. Em `graficos/`: `rq1_hist_*.png`, `rq2_arestas_linhas.png`, `rq3_sar_residual_churn.png`, `rq4_sar_encolhido_crescimento.png` e os `piloto_rq*` equivalentes aos de antes.

As análises rodam de forma independente: se uma falha, as outras ainda rodam e, no fim, a etapa termina com código 1 e `analyses failed: rq3` (por exemplo, ou `piloto_rq3` para o piloto). Um modelo que não pode ser estimado (poucos dados, colinearidade, cluster único) grava uma linha com o `status` (e a `mensagem`), sem derrubar a análise e com código de saída 0. Todas as tabelas do protocolo e do piloto têm a coluna `classe` (`principal`, `exploratoria` ou `exploratoria_piloto`); só RQ3 e RQ4 têm linhas `principal`. Com os mesmos consolidados e a mesma semente, duas execuções (inclusive em `csv` e `sqlite`) gravam os mesmos bytes em `analise/`. `poder.csv` e `confiabilidade_sar.csv` só são gravados se ao menos uma análise principal rodou. Os parâmetros ficam em `[analysis]` do `revarq.toml` (`bootstrap_replicates`, `reliability_min`, `mde_target`, `min_prs_per_unit`, `growth_clip_percentiles`); a semente do bootstrap é `run.seed`. O significado de cada coluna e como interpretar os números estão na página de [análise](analise.md).

## Exportar os dados como CSV

**O que faz.** Grava os dados coletados como arquivos CSV em `exportacao/`, com o armazenamento que estiver configurado (`csv` ou `sqlite`). É o que se entrega ao grupo quando a coleta é feita em SQLite. Não é uma das 11 etapas: não tem unidades nem checkpoint, e pode rodar a qualquer momento depois da coleta.

```bash
uv run revarq-export-csv --config revarq.toml
uv run revarq-export-csv --config revarq.toml --only reviews --only comentarios_conversa
```

**Lê.** Pelo armazenamento configurado, todos os esquemas coletados: `selecao_candidatos`, `repos`, `releases`, `snapshots`, `pr_dados`, `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa`, `commits_pr`, `arestas`, `acoplamento`, `delta_pr`, `modulos`, `modulos_resumo`, `arestas_snapshot`, `nao_resolvidos`, `snapshot_modulos`, `pr_arestas`, `modulo_janela` e `diff_local` de cada integrante (`_P1` a `_P6`), os mesmos consolidados (`_consolidado`), `metricas_pr_consolidado`, `metricas_release_consolidado`, `metricas_pr_sar_consolidado`, `metricas_modulo_janela_consolidado` e `repos_final`. O checkpoint (`progresso`) não é dado coletado e não entra.

**Escreve.** `exportacao/<esquema>_<sufixo>.csv`, com os mesmos cabeçalhos em português do contrato. Os arquivos do integrante configurado (`[run] member`) saem sempre, só com o cabeçalho se a tabela estiver vazia. Os dos outros integrantes, os consolidados e `repos_final` só saem quando têm linhas.

**Formato.** UTF-8 sem BOM, fim de linha `\n`, aspas só onde o CSV exige (vírgula, aspas, quebra de linha ou `\r` no texto, que é preservado por inteiro, inclusive emoji e corpos de 1 MB), linhas ordenadas pela chave do esquema (ordem textual). A gravação é atômica por arquivo (temporário e renomeação). O resultado depende só dos registros: duas exportações dos mesmos dados são idênticas byte a byte, e `sqlite` e `csv` geram os mesmos bytes para os mesmos dados.

**Com `adapter = "csv"`.** O comando avisa que os dados já são CSV e mesmo assim grava as cópias canônicas em `exportacao/`, passando pelo leitor e pelo escritor, então o resultado é igual ao de uma execução em SQLite.

**Memória.** Cada tabela é lida uma vez; as linhas são codificadas e gravadas em lotes de 500, sem montar o arquivo inteiro como texto, e só a ordem das chaves é guardada à parte. Uma tabela de PRs com texto grande não existe duas vezes na memória.

**Opções e saída.** `--config` e `--only ESQUEMA` (repetível; aqui `--only` é o nome de um esquema, como `reviews`, e não um repositório). Código 0 sem falhas; 1 se algum arquivo falhou (por exemplo, um arquivo de origem com o cabeçalho trocado: o arquivo é listado como `failed <arquivo>: <motivo>` e os outros continuam) ou a etapa abortou; 2 para configuração inválida ou nome de esquema desconhecido (`configuration error: unknown schema 'x'; available: ...`), sem gravar nada.

## Medição nova (Plano 10): ordem de execução

As seis primeiras linhas da tabela formam a medição do protocolo v2 (a primeira, `collect-snapshots`, está descrita antes da etapa 3). Não fazem parte das 11 etapas do piloto, que continuam como estão. Todas aceitam `--config`, `--only`, `--force` e `--jobs`. Cada integrante as roda depois de `revarq-collect-prs` (e das demais etapas do piloto, se quiser o ΔI), **nesta ordem**, e antes de `revarq-validate`:

| # | Comando | Seção |
|---|---|---|
| 1 | `revarq-collect-snapshots` | [Etapa de snapshots](#etapa-de-snapshots-o-commit-no-fim-de-cada-janela-fixa) |
| 2 | `revarq-define-modules` | [define-modules](#definir-os-módulos-define-modules) |
| 3 | `revarq-extract-snapshot-edges` | [extract-snapshot-edges](#extrair-as-arestas-de-cada-snapshot-extract-snapshot-edges) |
| 4 | `revarq-extract-pr-edges` | [extract-pr-edges](#respostas-de-acoplamento-por-pr-extract-pr-edges) |
| 5 | `revarq-aggregate-module-windows` | [aggregate-module-windows](#fronteira-por-módulo-e-janela-aggregate-module-windows) |
| 6 | `revarq-validate-diff-local` | [validate-diff-local](#gate-da-extração-local-ao-diff-validate-diff-local) |
| 7 | `revarq-validate` | [Etapa 8](#etapa-8-validar-os-arquivos-do-integrante) (confere as tabelas novas) |
| 8 | `revarq-export-csv` | [Exportar](#exportar-os-dados-como-csv) |

A etapa 1 (`collect-snapshots`) exige `[study] window_end`; `define-modules` precisa dos snapshots; `extract-pr-edges` precisa de `collect-prs` e `define-modules`; `aggregate-module-windows` precisa de `extract-snapshot-edges` e `extract-pr-edges`. Se `define-modules` for refeito com outro resultado, refaça com `--force` as etapas seguintes que usam o layout. A etapa 8 confere as tabelas novas com as regras `snapshots_cover_the_grid`, `modules_cover_the_layout`, `no_container_module`, `unresolved_ratio_within_limit` (gate G4), `pr_edges_cover_the_census`, `pr_edges_consistency`, `module_window_complete` e `diff_local_gate` (gates G2, G5 e G6). Os scripts `scripts/run_pipeline.sh` e `.fish` incluem as etapas 1 a 6 em cada cadeia, antes de `revarq-validate`, quando `[study] window_end` está configurado, e terminam com `revarq-export-csv`. O resumo do que mudou, dos limites e do que não foi verificado está em [mudanças da coleta](mudancas_da_coleta.md#medição-nova-plano-10).

## Definir os módulos (`define-modules`)

**O que faz.** Congela o layout de módulos de cada repositório no **último snapshot** (protocolo 6.1, D4) e o grava. Cada arquivo de produção tem um único módulo dono, e o mesmo layout vale, por caminho, para todos os commits anteriores. Não faz parte das 11 etapas do piloto: roda depois da etapa `collect-snapshots` e antes de qualquer etapa que atribua arestas a módulos.

```bash
uv run revarq-define-modules --config revarq.toml
uv run revarq-define-modules --config revarq.toml --only apache__kafka --force --jobs 4
```

**Lê.** `repos_Pn.csv` (titulares e reservas), a tabela `snapshots` (`repo_id`, `janela`, `data_fim`, `sha`; vale a maior janela de cada repositório) e o checkout desse commit em `work/`. Do checkout só entram os caminhos rastreados e os manifestos (`package.json`, `pnpm-workspace.yaml`, `lerna.json`).

**Regras dos módulos.** Só conta arquivo de produção (`classify_file`: teste, documentação, exemplo, CI, script, vendorizado e gerado ficam sem módulo e fora das arestas).

| Linguagem | Módulo | Regra gravada |
|---|---|---|
| Python | cada subpacote direto do pacote raiz, nomeado `pacote.sub` (`src/pacote/sub/` ou `pacote/sub/`); um subpacote aninhado pertence ao de primeiro nível | `python_subpacote` |
| Python | `core`: os arquivos do pacote raiz fora dos subpacotes (com vários pacotes raiz, o módulo desses arquivos tem o nome do pacote) | `python_core` |
| TypeScript | cada pacote de workspace de primeiro nível (`package.json`, `pnpm-workspace.yaml`, `lerna.json`), nomeado pelo caminho; pacote aninhado pertence ao externo | `ts_pacote_workspace` |
| TypeScript, pacote único | cada pasta de primeiro nível sob `src/`, nomeada `src/pasta` | `ts_diretorio_src` |
| TypeScript, sem workspace e sem `src/` | cada pasta de primeiro nível sob `projects/`, nomeada `projects/pasta` | `ts_diretorio_projects` |
| TypeScript, pacote único | `core`: os arquivos soltos de `src/` | `ts_src_core` |

Sem o módulo único `<root>` do piloto: um repositório TypeScript sem workspace e sem `src/` fica com zero módulos (aparece em `modulos_resumo` com `n_modulos = 0`). Módulo sem nenhum arquivo de produção não existe. O dono é sempre o módulo de raiz mais específica, então `core` só possui o que os submódulos não possuem.

**Escreve.**

- `dados/modulos_Pn`. Colunas: `repo_id`, `modulo`, `raiz`, `n_arquivos`, `regra`. Chave: `repo_id`, `modulo`.
- `dados/modulos_resumo_Pn`. Colunas: `repo_id`, `janela`, `sha`, `n_modulos`, `n_arquivos_producao`, `n_arquivos_sem_dono`, `fracao_maior_modulo`. Uma linha por repositório. `n_arquivos_producao` conta os arquivos de produção dentro do escopo das regras (pacotes raiz, pacotes de workspace ou `src/`), e `fracao_maior_modulo` é a fração deles que está no maior módulo (vazia sem arquivos). Servem à seleção futura (número de módulos e concentração).
- `modulos/<owner__name>/modules.json`, no `run.data_dir`, versionável: `repositorio`, `linguagem`, `snapshot` (`janela`, `sha`), `modulos` (ordenados por nome, com `modulo`, `raiz`, `regra`, `n_arquivos`) e `estatisticas`. O conteúdo é determinístico: as mesmas entradas geram os mesmos bytes, com `--jobs` 1 ou 4 e com `csv` ou `sqlite`.

**Unidade: um repositório** (`owner__name`, checkpoint `define-modules`). Substitui as linhas do repositório nas duas tabelas e regrava o `modules.json`. Repositório sem snapshot, ou com `package.json` inválido, falha só a sua unidade. `--only`, `--force` e `--jobs` funcionam como nas demais etapas.

**Detecção de PR que cria ou remove módulo.** `creates_or_removes_modules(layout, arquivos_antes, arquivos_depois)` (em `domain/rules/module_set_change.py`) compara os módulos com ao menos um arquivo de produção nas árvores do commit pai e do commit de merge, sempre com o layout congelado. A etapa `extract-pr-edges` (adiante) usa os mesmos módulos presentes (`modules_present`, a base dessa função) e preenche a marca `cria_ou_remove_modulo`.

## Extrair as arestas de cada snapshot (`extract-snapshot-edges`)

**O que faz.** Para cada snapshot com commit, extrai o grafo arquivo a arquivo do código inteiro, atribui o módulo (layout congelado de `define-modules`) às duas pontas de cada aresta e grava o registro obrigatório dos imports que não viraram aresta (protocolo 6.2, 7.8, L13, L14, L29). Não faz parte das 11 etapas do piloto, que continuam como estão. Roda depois de `collect-snapshots` e `define-modules`.

```bash
uv run revarq-extract-snapshot-edges --config revarq.toml
uv run revarq-extract-snapshot-edges --config revarq.toml --only apache__kafka --force --jobs 4
```

**Lê.** `repos_Pn` (titulares e reservas), `snapshots` (janelas com `sha`; janela sem commit não gera unidade), `modulos` e o checkout do SHA de cada snapshot (cadeia de checkout do Plano 8, com o portão de rede). O layout é o do **último** snapshot, aplicado por caminho a todos; nunca é recalculado por commit. Se `define-modules` rodar de novo com outro resultado, refaça esta etapa com `--force`.

**Escreve.**

- `arestas_snapshot_Pn`: `repo_id`, `janela`, `arquivo_origem`, `arquivo_destino`, `modulo_origem`, `modulo_destino`, `tipo`, `extrator`. Só arestas entre arquivos rastreados e de produção (`classify_file`), sem auto-aresta nem duplicata. `tipo` é `intra` (mesmo módulo), `entre` (módulos diferentes) ou `ignorada` (uma ponta de produção sem módulo, com o módulo vazio).
- `nao_resolvidos_Pn`: `repo_id`, `janela`, `tipo` (`workspace`, `alias`, `externo`), `quantidade`, `exemplos` (lista JSON de até 5 especificadores). Sempre as **três** linhas por snapshot, mesmo com zero: elas são o registro de que o log foi gerado. A quantidade conta pares distintos (arquivo de origem, especificador) de arquivos que têm módulo. Uma extração que não produz o registro faz a unidade falhar, e o grafo não é gravado.
- `snapshot_modulos_Pn`: `repo_id`, `janela`, `modulo`, `n_arquivos`. Uma linha por módulo do layout em cada snapshot, com zero quando o módulo ainda não existia.

**Unidade: um snapshot** (`owner__name@W01`, checkpoint `extract-snapshot-edges`; grupo de paralelismo: o repositório). As três tabelas são trocadas juntas (uma transação no SQLite; no CSV, um arquivo por vez com o registro por último). `jobs=1` e `jobs=4`, e os dois backends, geram os mesmos dados.

**Extratores.** São os mesmos do piloto para as arestas: grimp (Python) e dependency-cruiser (TypeScript).

- Python: as arestas são as do grimp. O registro dos não resolvidos vem do `PythonImportResolver` (o mesmo da extração local ao diff), que lê os módulos dos pacotes raiz e registra como `workspace` o import de pacote do repositório que não leva a um arquivo (por exemplo, relativo que sobe além do pacote). Biblioteca padrão e terceiros não são registrados, então `externo` é sempre 0 em Python.
- TypeScript: o dependency-cruiser aceita um único `--ts-config` por execução, então **não é possível** configurá-lo por pacote. A execução continua única (com o `tsconfig.json` da raiz) e tudo o que ele devolve como `couldNotResolve` é resolvido de novo pelo `TsImportResolver` compartilhado: `tsconfig` mais próximo do arquivo (`paths`, `baseUrl`, `extends`), `package.json` `imports` (`#alias`) e `exports`, e nomes de pacote de workspace sem `node_modules`. Assim, alias, `#imports` e pacotes do workspace viram aresta; o que continua sem arquivo vira `workspace` (casou nome de pacote), `alias` (casou `paths`/`imports` ou tem forma `@/x`, `~/x`, `#x`) ou `externo` (npm, relativo inexistente). O que o dependency-cruiser **resolveu** é aceito como veio; se o `tsconfig` da raiz apontar para outro arquivo que o mais próximo apontaria, a divergência fica (essa divergência não foi medida em repositórios reais).

**Extratibilidade (`unresolved_ratio_within_limit`, `logs/extratibilidade_Pn.csv`).** A razão de um repositório é `(workspace + alias) / arestas medidas`, somada em todos os seus snapshots, e deve ficar em `[study] unresolved_ratio_max` (padrão 0,3, **[calibrar]**, "a confirmar pelo piloto"). Decisões:

- *Arestas medidas* são as `intra` e `entre`: as que alimentam as respostas de acoplamento. `ignorada` não conta.
- O tipo `externo` **não entra** na razão. Ele reúne pacotes npm legítimos (`react`) e alvos relativos inexistentes, e incluí-lo reprovaria qualquer repositório TypeScript sem que o extrator tenha falhado. A preocupação de L13 são imports de workspace e de alias que deveriam resolver e não resolvem; `externo` continua gravado e aparece no relatório.
- Só entram imports de arquivos que têm módulo, os mesmos que podem gerar uma aresta medida.
- Sem aresta medida e com não resolvidos, a razão é infinita e reprova; sem nada a medir, não há violação.

O relatório (`logs/extratibilidade_Pn.csv`, escrito pela etapa `validate` quando há dados de snapshot) tem: `repo_id`, `linguagem`, `snapshots`, `arestas_medidas`, `workspace`, `alias`, `externo`, `nao_resolvidos`, `razao` (`NA` sem nada a medir, `inf` sem arestas), `limite`, `dentro_do_limite`.

**Não verificado com as ferramentas reais.** Node, dependency-cruiser e grimp não estavam disponíveis: os testes usam extratores falsos nos limites e repositórios git reais, com os resolvedores puros no lugar das ferramentas. Não foi verificado que o `module` de uma dependência `couldNotResolve` do dependency-cruiser é sempre o especificador escrito no código, nem a divergência entre o alvo da ferramenta e o do `tsconfig` mais próximo em repositórios reais.

## Respostas de acoplamento por PR (`extract-pr-edges`)

**O que faz.** Para cada PR de `pr_dados` com `janela_fixa` calcula as respostas de acoplamento em camadas (protocolo 6.3, 7.9) por **extração local ao diff** (`GitDiffImportExtractor`, veja [extratores](extratores.md#extração-local-ao-diff)), sem checkout por PR. Roda depois de `collect-prs` e `define-modules`.

```bash
uv run revarq-extract-pr-edges --config revarq.toml
uv run revarq-extract-pr-edges --config revarq.toml --only apache__kafka --force --jobs 4
```

**Lê.** `repos_Pn`, `pr_dados` (`janela_fixa`, `parent_sha`, `merge_commit_sha`, `pr_grande`), `pr_arquivos` (só as linhas com `e_producao`), a tabela `snapshots` e o clone em `work/`. O layout congelado é reconstruído do último snapshot, como em `define-modules`; o pai é o primeiro pai do merge, exatamente como `pr_dados` o grava (em rebase-merge o diff pai a merge cobre só o último commit, veja `metodo_de_merge`).

**Definições.**

- Conjunto de arestas de um commit = arestas de **saída** dos arquivos de produção **alterados pelo PR** (decisão 5); arestas que chegam a eles vindas de arquivos não alterados não entram (limite da extração local ao diff). Aresta = par (arquivo de origem, arquivo de destino).
- `intra` (mesmo módulo), `entre` (módulos diferentes) ou `ignorada` (uma ponta sem módulo, pelo layout congelado aplicado ao caminho). A `ignorada` não entra em nenhuma resposta.
- `churn_total = |E_merge △ E_pai|` (só `entre` + `intra`), `churn_entre`, `churn_intra`, `delta_fronteira = entre adicionadas - entre removidas`. Cada aresta conta **uma vez**, no par (módulo de origem, módulo de destino): uma aresta entre dois módulos dá `delta_fronteira = 1`, e não 2 (ce de um mais ca do outro, como no piloto).
- **Por arquivo:** cada resposta dividida pelo número de arquivos de produção alterados do PR (`n_arquivos_producao`, as linhas de `pr_arquivos` com `e_producao`; pode diferir da coluna de mesmo nome de `pr_dados`, que usa a regra dos extratores).
- **Renomeação:** conta como caminho antigo removido mais caminho novo adicionado (o GraphQL não traz o caminho anterior, então para cada arquivo `renamed` sem `caminho_anterior` a etapa pergunta o par ao git, `git diff -M --name-status -z pai merge`, e usa o caminho antigo só em memória, sem regravar `pr_arquivos`; se o git não responde ou não detecta a renomeação, o arquivo conta como adicionado e o log traz uma nota com o motivo; o limiar de semelhança é o padrão do git, 50%); um renomear sem mudança de import dá `churn_total` igual ao dobro das arestas de saída do arquivo (e `delta_fronteira` 0), e importadores do arquivo não entram. Cópia: só o arquivo novo (a origem não mudou). Arquivo que deixa de ser de produção ao ser renomeado não entra.
- `status`: `ok`; `sem_arquivos_de_producao` (respostas zero, sem versões por arquivo, nenhuma leitura do git); `falha` com `motivo` e respostas vazias (commit pai ou de merge ausente do clone ou história truncada, arquivo alterado ilegível como erro de sintaxe ou blob maior que 2 MiB, falha ao listar a árvore). Uma falha nunca derruba o repositório nem a etapa.
- `modulos_tocados`: módulos congelados dos arquivos de produção alterados. `nao_resolvidos`: imports sem arquivo nos arquivos alterados do commit de merge (soma de `Unresolved`). `pr_grande`: copiado de `pr_dados` (mesmo limite `[study] large_pr_files`). `tempo_ms`: tempo do lote dividido pelos PRs do lote, mais o do cálculo do PR (não determinístico; fora das comparações de `--jobs`).
- `cria_ou_remove_modulo` (também em `pr_dados`): o conjunto de módulos com arquivo de produção difere entre as árvores do pai e do merge. Só as linhas de `pr_dados` cujo valor muda são regravadas. Em `falha` a marca fica vazia.

**Escreve.** `dados/pr_arestas_Pn` (colunas: `repo_id`, `pr_id`, `status`, `motivo`, `churn_total`, `churn_entre`, `churn_intra`, `delta_fronteira`, as quatro `*_por_arquivo`, `n_arquivos_producao`, `modulos_tocados`, `cria_ou_remove_modulo`, `pr_grande`, `nao_resolvidos`, `tempo_ms`; chave `repo_id`, `pr_id`) e a coluna `cria_ou_remove_modulo` de `pr_dados`.

**Unidade e lotes.** Unidade = PR (`owner__name#número`), grupo de paralelismo = repositório. Os PRs de um repositório vão em lotes de 50 na ordem do merge: um pedido de extração por lote (um processo `git cat-file` por lote), `pr_arestas` e depois `pr_dados` gravados por lote (cada gravação é atômica; não há transação entre as duas tabelas, e a ordem mais o checkpoint por PR tornam a repetição segura). Se o pedido do lote falha, cada PR é refeito sozinho. A retomada pula os PRs `ok`; os `falha` são refeitos. Com `--jobs` maior que 1 os repositórios rodam em paralelo e o resultado é o mesmo (menos `tempo_ms`).

**Validação.** `pr_edges_cover_the_census` (todo PR com `janela_fixa` e arquivo de produção tem linha) e `pr_edges_consistency` (`churn_total = churn_entre + churn_intra`, `|delta_fronteira| <= churn_entre`, versões por arquivo, contagem de arquivos e marcas contra `pr_dados`/`pr_arquivos`). Até a etapa rodar, a primeira regra acusa os PRs sem linha.

## Fronteira por módulo e janela (`aggregate-module-windows`)

**O que faz.** Conta, para cada módulo do layout congelado e cada janela com snapshot, as arestas de fronteira (protocolo 6.3, RQ4) e o crescimento delas de uma janela com snapshot para a seguinte. Só lê tabelas já gravadas; não usa git nem rede. Roda depois de `extract-snapshot-edges` e `extract-pr-edges`.

```bash
uv run revarq-aggregate-module-windows --config revarq.toml
uv run revarq-aggregate-module-windows --config revarq.toml --only apache__kafka --force --jobs 4
```

**Lê.** `repos_Pn` (titulares e reservas), `snapshots` (o fim de cada janela), `modulos` (o layout), `snapshot_modulos` (as janelas com snapshot extraído e os arquivos de cada módulo), `arestas_snapshot`, `pr_dados` (`janela_fixa`) e `pr_arestas` (`status` e `modulos_tocados`).

**Definições.**

- **Janela com snapshot** = janela que tem linhas em `snapshot_modulos` (o snapshot foi extraído por inteiro). Janela sem snapshot, ou só com arestas soltas de uma gravação interrompida, não gera linha.
- **`b`** = número de arestas `entre` do snapshot que entram no módulo ou saem dele. Cada aresta (par de arquivos) é contada **uma vez** no par (módulo de origem, módulo de destino): uma aresta de A para B soma 1 a `b(A)` e 1 a `b(B)`, nunca 2 a um só módulo. Duas arestas entre o mesmo par de módulos (arquivos diferentes) contam as duas. `intra` e `ignorada` não contam. Um módulo sem arestas tem `b = 0`.
- **`b_anterior`** = `b` da janela anterior **com snapshot**; janelas sem snapshot são puladas. A primeira janela com snapshot não tem anterior, e então `janela_anterior`, `b_anterior` e os três crescimentos ficam vazios. Um módulo que só passa a existir depois tem `n_arquivos = 0` e `b = 0` nas janelas anteriores (o layout é congelado), então `b_anterior = 0`.
- **`crescimento_absoluto`** = `b - b_anterior`. **`crescimento_relativo`** = `(b - b_anterior) / b_anterior`, vazio se `b_anterior = 0`. Com uma lacuna de janelas sem snapshot, os dois cobrem o intervalo inteiro entre as duas janelas com snapshot.
- **`crescimento_por_30_dias`** = `crescimento_absoluto` dividido pelos dias entre os fins das duas janelas (`data_fim` de `snapshots`) vezes 30; com a grade de 30 dias é `crescimento_absoluto / (janela - janela_anterior)`, então a lacuna é normalizada. Os valores reais saem com 4 casas.
- **`n_prs_que_tocaram`** = PRs de `pr_dados` com `janela_fixa` igual à janela, com `status` `ok` em `pr_arestas`, cujos `modulos_tocados` incluem o módulo. `n_prs_total_da_janela` = todos os PRs de `pr_dados` com aquela `janela_fixa`, de qualquer `status` ou sem linha em `pr_arestas`; `n_prs_ok_da_janela` = os que têm `status` `ok`.
- **Valores brutos.** Nenhuma winsorização em [p1, p99] e nenhum mínimo de PRs por unidade: ambos são da análise: o corte em [p1, p99] (`growth_clip_percentiles`) e o mínimo de PRs por unidade (`min_prs_per_unit`) são aplicados pela etapa 11 (`rq4_*`), e `metricas_modulo_janela` guarda `n_prs`.

**Escreve.** `dados/modulo_janela_Pn` (colunas: `repo_id`, `modulo`, `janela`, `n_arquivos`, `janela_anterior`, `b`, `b_anterior`, `crescimento_relativo`, `crescimento_absoluto`, `crescimento_por_30_dias`, `n_prs_que_tocaram`, `n_prs_total_da_janela`, `n_prs_ok_da_janela`; chave `repo_id`, `modulo`, `janela`), com uma linha por módulo do layout e por janela com snapshot.

**Unidade.** Um repositório (`owner__name`, checkpoint `aggregate-module-windows`), que substitui as linhas dele. Repositório sem `snapshot_modulos` não tem unidade (registrado como pulado). Um módulo do layout sem contagem em algum snapshot (o `define-modules` foi refeito depois do `extract-snapshot-edges`) falha só a unidade, com a dica de rodar as duas etapas de novo. As tabelas são lidas uma vez por execução, então `--jobs` não muda o resultado.

**Validação.** `module_window_complete`.

## Gate da extração local ao diff (`validate-diff-local`)

**O que faz.** Mede se a extração local ao diff de `extract-pr-edges` concorda com a extração **completa** do pai e do merge (protocolo 7.9, gates G5 e G6) e se o diff do git tem os mesmos arquivos do PR (G2 e 5.4). Roda depois de `extract-pr-edges`; não faz parte das 11 etapas do piloto.

```bash
uv run revarq-validate-diff-local --config revarq.toml
uv run revarq-validate-diff-local --config revarq.toml --only apache__kafka --force --jobs 4
```

**Lê.** `repos_Pn`, `pr_dados` (`janela_fixa`, `linhas_alteradas`, SHAs, `metodo_de_merge`), `pr_arquivos`, `pr_arestas` (só as linhas `ok` entram no sorteio), `modulos` (o layout congelado) e o clone em `work/`, pela cadeia de checkout do Plano 8.

**Sorteio.** Por linguagem, `[study] diff_local_gate_prs` PRs (padrão 100), semente `run.seed` (42), estratificados por janela fixa e faixa de tamanho (`pequeno` até 50 linhas alteradas, `medio` até 500, `grande` acima; os cortes são uma escolha desta implementação): cada estrato é embaralhado com uma semente derivada e o sorteio tira um PR de cada estrato por rodada. O sorteio é global e `--only` só escolhe quais repositórios rodar, então a amostra de um repositório não depende dos outros pedidos. Mudar `pr_arestas` ou `pr_dados` entre execuções muda a amostra: use `--force`.

**Comparação.** Para cada PR sorteado: checkout do pai e do merge, extração completa com a ferramenta real da linguagem (grimp ou dependency-cruiser, as mesmas de `extract-snapshot-edges`), filtro de arestas medidas e layout congelado (a aresta `ignorada` sai). As arestas **locais** não vêm de `pr_arestas` (que guarda só contagens): são recalculadas aqui com o mesmo `DiffImportExtractor`, para os poucos PRs sorteados. As arestas comparadas levam o lado de onde vieram (pai ou merge):

- `arestas_locais`, `arestas_completas`: as de cada extração, as completas restritas às origens que são arquivos de produção alterados pelo PR (o caminho antigo no pai, o novo no merge);
- `so_local`, `so_completa`: arestas de um lado só; `concordancia`: arestas dos dois lados dividido pela união (1 quando as duas listas são vazias);
- `churn_local`, `churn_completo`: `|E_merge △ E_pai|` de cada lado;
- `aresta_fora_do_diff`: arestas que a extração completa viu mudar, em **qualquer** origem, com a origem fora dos arquivos alterados do PR (a falha do Java no piloto). Um PR que remove ou renomeia um arquivo importado por outro arquivo não alterado conta aqui, e é uma limitação real da extração local ao diff;
- `arquivos_diff`, `arquivos_pr`, `lista_confere`: a lista de `git diff --name-only --no-renames pai merge` contra a de `pr_arquivos` (caminho novo e, nas renomeações, o antigo, que vem de `caminho_anterior` ou, se estiver vazio, do `git diff -M` do mesmo PR; se o git não responde, o PR vira `falha`);
- `faixa_tamanho`, `janela_fixa`, `linguagem` e `metodo_de_merge` (o inferido de `pr_dados`).

**Escreve.** `validacao/diff_local_Pn.csv` (tabela `diff_local` no SQLite; chave `repo_id`, `pr_id`; linhas `falha` só com `motivo`) e, com todas as linhas guardadas, `validacao/diff_local_resumo_Pn.csv`: uma linha por linguagem (PRs sorteados, medidos, com falha, concordância média e mínima, PRs e arestas fora do diff) e uma por repositório (PRs medidos, `lista_confere`, concordância da lista), mais a contagem por método de merge nas duas. As linhas saem em ordem determinística.

**Unidade.** Um repositório (`owner__name`), que também é o grupo de paralelismo. Repositório sem PR sorteado não é unidade e nada falha por ele. Um PR que falha (commit ausente, arquivo ilegível) vira linha `falha`, o repositório fica `falha` no checkpoint e as demais linhas ficam gravadas; a retomada pula os repositórios `ok`. O resultado é o mesmo com `--jobs` maior que 1.

**Validação.** A regra `diff_local_gate` (veja a etapa 8) reprova se a concordância média de uma linguagem fica abaixo de `[study] diff_local_min_agreement` (G6, padrão 0,95), se algum PR tem `aresta_fora_do_diff` (G5) ou se a lista do diff coincide com a do PR em menos de 90% dos PRs medidos de um repositório (G2). Sem linhas em `diff_local` a regra não confere nada.

## O que mudou em relação ao piloto

O Plano 9 corrige a coleta do piloto no próprio pipeline. Os dados do piloto passam a ser **exploratórios**: os números abaixo não são comparáveis com os dele, e a nova coleta usa um `data_dir` novo. Cada correção lista o que muda nos números.

### DR sem os comentários do autor (L5)

- `n_comentarios` deixa de contar comentários do próprio autor do PR. No piloto, 34,9% dos comentários contados eram do autor, e um PR sem nenhuma revisão podia ter DR maior que zero. Agora um PR cujos únicos comentários são do autor tem `dr = 0`.
- O texto de um review (o corpo enviado junto da aprovação ou do pedido de mudanças) deixa de entrar em `n_comentarios`; contam só os comentários inline e os de conversa de humanos que não são o autor. Contas removidas (`ghost`) também ficam de fora, como em `n_revisores` e `arquivos_discutidos`, porque não há como saber se eram o autor.
- `dr` e `ar` passam a dividir por `n_arquivos_producao` (nova coluna de `pr_dados`), e não mais por todos os arquivos do PR (protocolo 6.4). `arquivos_discutidos` conta só arquivos de produção, para `ar` continuar em [0, 1].
- Efeito esperado: DR e AR menores ou iguais aos do piloto no numerador (menos comentários) e maiores no quociente de PRs com muitos arquivos de teste ou documentação (denominador menor). `n_revisores` e `n_iteracoes` não mudam.
- Compatibilidade: um `pr_dados_Pn.csv` sem a coluna `n_arquivos_producao` é recusado na leitura (`format`); recolete com um `data_dir` novo.

### Texto e tabelas de detalhe por PR (L7, D5)

- `pr_dados` ganha 18 colunas do protocolo 7.2 (título, rótulos, datas de "pronto" e da primeira revisão, quem integrou, pais e método de merge, base, totais, `truncado`, `em_pilha`, `pr_grande`), e nascem as tabelas `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr`, com o texto de todos os comentários. As métricas (`dr`, `ti`, `ar`, `sar`) continuam saindo do mesmo agregado e não mudam; o texto agora está disponível sem refazer a coleta.
- `e_producao` e `motivo_exclusao` de `pr_arquivos` seguem a classificação do protocolo 6.1 (também exclui código vendorizado, gerado, de CI e scripts), que pode ser mais estrita que a de `n_arquivos_producao` (que continua usando a regra dos extratores). Por isso a soma de `e_producao` pode ser menor que `n_arquivos_producao`; a validação não compara as duas.
- Um `pr_dados_Pn.csv` sem as colunas novas é recusado na leitura; recolete com um `data_dir` novo. A gravação PR a PR com retomada pelo armazenamento está em [resiliência](resiliencia.md#gravação-de-um-pr-e-retomada-da-coleta).

### Java removido (L15/D1)

- O extrator mais lento e instável do piloto saiu: `Language` tem só `typescript` e `python`, e foram removidos o extrator, o detector de módulos e a regra de arquivos de produção da linguagem, a instalação no `Dockerfile` e a verificação nos scripts.
- A cota por linguagem (`starters_per_language`, `reserves_per_language`) continua igual para as duas linguagens restantes: 20 titulares e 4 reservas cada, ou seja, 40 titulares e 8 reservas em vez de 60 e 12. P1 e P2, que recebiam a linguagem removida, ficam sem repositórios até o Plano 12.
- Um arquivo de dados com a linguagem removida é recusado na leitura com `ContractViolation` citando L15/D1. As chaves `extractors.depends_jar`, `extractors.depends_heap`, `extractors.java_executable` e `github.manifest_files.java` do `revarq.toml` são recusadas com `ConfigurationError`; apague-as do arquivo.

### Censo na coleta de PRs (L1, L6, D2)

- `prs_per_repo` e a cota de 4 PRs por janela saíram: a etapa 4 grava **todos** os PRs integrados nas janelas, de qualquer autor. No piloto eram 20 por repositório, sorteados entre os que tinham revisor humano e código de produção; agora a contagem por repositório é a do censo (de dezenas a milhares).
- Bots, agentes de IA e PRs sem revisão passam a aparecer em `pr_dados`, com `autor_e_bot`, `autor_e_agente_ia` e `teve_revisao_humana`. Os números do piloto (RQ1 a RQ4) vinham de uma população filtrada e não são comparáveis com os do censo.
- A amostra de ΔI (3 PRs por repositório) continua escolhida entre os PRs que satisfazem a regra antiga de elegibilidade, agora sorteados entre **todos** os elegíveis do repositório, e não entre os 20 da amostra: os 3 PRs escolhidos mudam em relação ao piloto, mesmo com a mesma semente. A validação confere que cada PR da amostra é elegível.
- `sar` (min-max sobre os PRs consolidados) e `sar_medio_periodo` (média por janela) passam a considerar todos os PRs com arquivo de produção, e não só a amostra: mudam de valor. PRs sem arquivo de produção ficam sem métrica.
- `minimum_pull_requests` (20) vale agora sobre o total coletado. Um arquivo `pr_dados_Pn.csv` do piloto, sem as colunas novas, é recusado na leitura; recolete com um `data_dir` novo.
