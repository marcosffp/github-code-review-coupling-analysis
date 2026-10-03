# Etapas

Esta página descreve cada uma das 11 etapas: o que faz, o comando, o que lê e escreve e as decisões do plano piloto que aplica. Tudo aqui foi conferido no código. Voltar para o [README](../README.md).

## Opções e comportamento comum

Todo comando aceita as mesmas três opções:

| Opção | Efeito |
|---|---|
| `--config CAMINHO` | Arquivo TOML de configuração. Padrão: `revarq.toml` no diretório atual. |
| `--only OWNER__NAME` | Processa só este repositório (minúsculas, `owner__name`). Pode repetir. Um identificador inválido encerra o comando com código 2. |
| `--force` | Refaz também as unidades já concluídas. |

As etapas 8 a 11 (validar, consolidar, métricas e análise) não têm unidades por repositório: elas aceitam `--only` e `--force`, mas ignoram as duas. Se você passar alguma, o comando escreve `note: --only/--force have no effect on this stage` em stderr.

**Resumo e códigos de saída.** Ao terminar, o comando imprime `<etapa>: N completed, N skipped, N failed` e uma linha `  failed <unidade>: <motivo>` para cada unidade que falhou. Código 0: sem falhas. Código 1: alguma unidade falhou ou a etapa abortou (a mensagem sai em stderr como `<etapa> aborted: ...`). Código 2: erro de configuração (`configuration error: ...`) ou argumento inválido.

**Unidades e checkpoint.** Cada etapa divide o trabalho em unidades e registra o resultado de cada uma em `logs/progresso_Pn.csv` (colunas `etapa`, `unidade`, `status`, `atualizado_em`, `motivo`). Uma nova execução pula as unidades `ok` e tenta de novo as que falharam. As gravações substituem as linhas da unidade pela chave, então rodar de novo não duplica nada. A página de resiliência explica o mecanismo. As unidades de cada etapa:

| Etapa | Nome no checkpoint | Unidade |
|---|---|---|
| 1 (avaliação) | `select-repositories` | `<linguagem>:<owner__name>`, por exemplo `java:apache__kafka` |
| 1 (sorteio) | `draw-repositories` | `sorteio` |
| 2 | `collect-releases` | `owner__name` |
| 3 | `check-repository` | `owner__name` |
| 4 | `collect-pull-requests` | `owner__name` |
| 5 | `extract-edges` | `owner__name@<sha do commit>` |
| 6 | `aggregate-coupling` | `owner__name@R<n>` |
| 7 | `compute-delta` | `owner__name#<número do PR>` |

**Arquivos por integrante.** Os arquivos do contrato se chamam `<tipo>_<Pn>.csv` e ficam em `dados/`. O sufixo `Pn` (`P1` a `P6`) é o `run.member` da configuração. Os consolidados terminam em `_consolidado` e a lista final de titulares é `repos_final.csv`. Todos os CSVs do contrato têm cabeçalho na primeira linha, colunas na ordem listada abaixo, datas em UTC (`2025-03-14T18:22:05Z`), razões com 4 casas, horas com 2 casas, listas separadas por `;`, indicadores `0` ou `1` e célula vazia para valor ausente. As linhas são gravadas ordenadas pela chave.

**Rede.** As etapas 1, 2 e 4 consultam a API do GitHub com os tokens. As etapas 3 a 7 também usam `git` (clone parcial e checkout em `work/`) e, nas etapas 3 e 5, os extratores. As etapas 8 a 11 só leem e gravam arquivos locais.

> **Aviso:** as etapas 1, 2 e 4 consomem o rate limit dos tokens, e as etapas 3 a 7 clonam repositórios. O pipeline ainda não foi executado contra o GitHub real. Antes de uma execução completa, teste com `--only` em um ou dois repositórios.

## Etapa 1: selecionar e sortear os repositórios

**O que faz.** Para cada linguagem (Java, TypeScript e Python), busca os repositórios mais estrelados, avalia os critérios C1 a C10 em cada candidato e sorteia 24 entre os aprovados: 20 titulares e 4 reservas. Depois divide os sorteados entre os dois integrantes da linguagem.

```bash
uv run revarq-select-repos --config revarq.toml
```

**Lê.** A API do GitHub (precisa de token): busca, metadados, tags e PRs integrados.

**Escreve.**

- `dados/selecao_candidatos_Pn.csv`, arquivo interno com um resultado por candidato. Colunas: `repo_id`, `linguagem`, `aceito` (`0` ou `1`), `criterio_reprovado`, `n_releases_estaveis`, `n_prs_merged_total`, `pct_prs_com_revisao`, `pct_prs_bot`. As métricas só vêm preenchidas quando a avaliação chegou a calculá-las.
- Os seis arquivos `dados/repos_P1.csv` a `dados/repos_P6.csv`, com os aprovados sorteados. Colunas: `repo_id`, `integrante`, `linguagem`, `n_releases_estaveis`, `n_prs_merged_total`, `pct_prs_com_revisao`, `pct_prs_bot`, `n_modulos`, `status`, `criterio_reprovado`, `posicao_sorteio`. Aqui `status` é `titular` ou `reserva`; `n_modulos` fica vazio até a etapa 3.
- Em `logs/execucao_Pn.log`, uma linha por linguagem com a ordem do sorteio (`draw java: 1 owner__repo, 2 ...`).

Como o sorteio grava os arquivos dos seis integrantes, a etapa roda uma vez para o grupo. O `Pn` do arquivo de candidatos, do log e do checkpoint é o `run.member` de quem rodou.

### A busca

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
4. A divisão entre os integrantes segue a posição: ímpares para o primeiro da dupla e pares para o segundo (Java: P1 e P2; TypeScript: P3 e P4; Python: P5 e P6). Cada integrante fica com 10 titulares e 2 reservas.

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

> **Consumo:** até 3.000 candidatos (1.000 por linguagem). Quem passa por C1 a C5 ainda exige as tags e todos os PRs integrados nas janelas, com reviews, comentários, commits e arquivos, em várias páginas. É a etapa mais cara em rate limit. Veja a resiliência.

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

## Etapa 3: checar os repositórios (C11 e C12) e promover reservas

**O que faz.** Para cada titular do integrante, tira um snapshot do código na release mais recente (`R5`) e aplica os dois últimos critérios. Quem reprova é substituído pela próxima reserva do mesmo integrante.

```bash
uv run revarq-check-repo --config revarq.toml
```

**Lê.** `repos_Pn.csv`, `releases_Pn.csv` e os clones git (a etapa clona em `work/owner__name`; não usa token). Se faltarem as releases de um repositório, a unidade falha com `run revarq-collect-releases first`.

**Escreve.** `dados/repos_Pn.csv`, regravado por inteiro a cada repositório checado.

**Regras.**

- **C11:** o repositório precisa ter pelo menos `criteria.min_modules` (5) módulos de produção em `R5`. A definição de módulo (D2) é por linguagem e está na página de extratores. Módulo sem nenhum arquivo de produção não conta. Reprovou: `status = rejeitado` e `criterio_reprovado = C11`.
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

## Etapa 4: coletar e amostrar os PRs

**O que faz.** Para cada titular checado, busca os PRs integrados nas 5 janelas, aplica as regras de elegibilidade, sorteia 20 PRs (cerca de 4 por janela), calcula as métricas diretas de cada um e sorteia 3 para a amostra de ΔI.

```bash
uv run revarq-collect-prs --config revarq.toml
```

**Lê.** `repos_Pn.csv`, `releases_Pn.csv`, a API do GitHub (precisa de token) e os clones (para o layout de módulos).

**Escreve.** `dados/pr_dados_Pn.csv`, substituindo as linhas do repositório. Colunas: `repo_id`, `pr_id`, `integrante`, `janela`, `created_at`, `merged_at`, `merge_commit_sha`, `parent_sha`, `n_revisores`, `n_comentarios`, `n_iteracoes`, `tempo_merge_h`, `arquivos_alterados`, `arquivos_discutidos`, `linhas_alteradas`, `tipo_pr`, `modulos_tocados`, `n_modulos_tocados`, `total_modulos`, `amostra_delta`.

**Coleta.** Busca (GraphQL) os PRs integrados na branch padrão com `merged_at` em `(R0, R5]`. A busca é dividida em intervalos de tempo para ficar abaixo do teto de 1.000 resultados por consulta. Todos os PRs do intervalo vêm completos (reviews, comentários, commits e arquivos), não só os sorteados.

**Elegibilidade.** As regras valem nesta ordem, e a primeira que reprova tira o PR:

1. Integrado na branch padrão, com o commit de merge e o commit pai conhecidos.
2. O autor não é bot.
3. Pelo menos um revisor humano diferente do autor.
4. Pelo menos um arquivo de produção alterado.

Arquivo de produção, por linguagem:

| Linguagem | É produção |
|---|---|
| Java | `.java`, exceto nomes terminados em `Test.java`, `Tests.java`, `TestCase.java` ou `IT.java` (quando a letra antes de `IT` não é maiúscula), pastas de raiz `test`, `tests` e `buildSrc`, e `src/<conjunto>/` com `test`, `it`, `integrationTest`, `testFixtures`, `androidTest` ou `jmh` |
| TypeScript | `.ts`, `.tsx`, `.mts` e `.cts`, exceto declarações (`.d.ts`), `*.config.ts`, arquivos com `.test.` ou `.spec.` no nome e pastas `__tests__`, `__mocks__`, `test`, `tests`, `e2e` e `fixtures` |
| Python | `.py`, exceto pastas `tests`, `test`, `testing`, `docs`, `examples` e `benchmarks`, e arquivos `conftest.py`, `setup.py`, `noxfile.py`, `tests.py`, `test.py`, `test_*.py`, `*_test.py` e `*_tests.py` |

**Sorteio dos 20.** O sorteador é derivado da semente com o rótulo `prs:<repo_id>`. A cota é `20 ÷ 5 janelas = 4` por janela, sorteada entre os elegíveis de cada janela. Uma janela com menos de 4 elegíveis entrega o que tem, e as vagas que sobram são sorteadas entre os elegíveis restantes de todas as janelas. O resultado sai ordenado pelo número do PR. Se houver menos de 20 elegíveis, o log registra `only N eligible pull requests (expected 20)` e a etapa grava os que há. A validação (etapa 8) vai exigir 20 por repositório, salvo justificativa.

**Amostra de ΔI.** Entre os PRs sorteados com `n_modulos_tocados` maior ou igual a 1, sorteia 3 (`selection.delta_sample_size`, sorteador derivado com o rótulo `delta:<repo_id>`). Eles recebem `amostra_delta = 1`; os outros, `0`.

**Colunas calculadas.**

| Coluna | Como é calculada |
|---|---|
| `janela` | `W1` a `W5`, pela data de `merged_at` e as datas das releases |
| `parent_sha` | Primeiro pai do commit de merge |
| `n_revisores` | Humanos distintos com review ou comentário de revisão, sem o autor, bots e contas removidas |
| `n_comentarios` | Comentários de revisão inline, mais reviews com texto, mais comentários da conversa, sem os de bots (D3). Comentários do próprio autor contam |
| `n_iteracoes` | Commits do PR com data posterior ao primeiro review de um humano que não é o autor (D4). Sem review, 0 |
| `tempo_merge_h` | Horas entre `created_at` e `merged_at` |
| `arquivos_alterados` | Total de arquivos do PR |
| `arquivos_discutidos` | Arquivos distintos do PR com pelo menos um comentário inline de humano que não é o autor |
| `linhas_alteradas` | Linhas adicionadas mais removidas |
| `tipo_pr` | `feat`, `fix`, `refactor`, `chore` ou `other` (D5): primeiro pelo prefixo do título, depois pelas labels; sem correspondência, `other`. A tabela é a de `tipo_pr.example.toml`, ou a do arquivo apontado por `run.pr_type_table` |
| `modulos_tocados` | Módulos com pelo menos um arquivo de produção alterado, no layout da release que fecha a janela do PR |
| `n_modulos_tocados`, `total_modulos` | Tamanho dessa lista e número de módulos de produção nesse layout |
| `amostra_delta` | `1` se está entre os 3 do ΔI |

**Falhas.** Dado ruim de um repositório (violação do contrato) falha só a unidade dele e nada é gravado dele. Falhas de rede ou rate limit esgotado também falham a unidade.

**Exemplos.**

```bash
uv run revarq-collect-prs --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-collect-prs --config revarq.toml --only apache__kafka --force
```

> **Consumo:** todos os PRs integrados em 5 janelas, com reviews, comentários, commits e arquivos, para cada titular. É uma etapa cara em rate limit, mas as respostas ficam em `brutos/` e uma nova execução as reaproveita.
