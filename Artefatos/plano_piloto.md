# Documento do Piloto

Esta versão incorpora as decisões D1 a D8. Nenhuma decisão está pendente.

## 1. Piloto

**Objetivo:** executar os 7 passos da metodologia em um conjunto reduzido de repositórios e obter resultado preliminar para as métricas de RQ1, RQ2, RQ3 e RQ4.

### 1.1 Escopo

| Item | Valor |
|---|---|
| Unidade de execução | 1 repositório |
| Repositórios | 60 (20 Java, 20 TypeScript, 20 Python) |
| Reservas | 4 por linguagem (12 no total) |
| Releases estáveis consecutivas por repo | 6 (R0 a R5), formando 5 janelas de PRs (W1 a W5) |
| Snapshots de acoplamento | 360 (60 × 6) |
| PRs por repo | 20, sorteados entre os elegíveis (1.200 no total) |
| PRs com ΔI por PR (RQ3) | 3 por repo (180 no total) |

As quantidades por repositório (6 releases, 20 PRs, 3 PRs de ΔI) são parâmetros do piloto, e não vêm do GQM.

### 1.2 O que é executado em cada repositório

1. Verificar os critérios de aceite (1.3).
2. Coletar os PRs das 5 janelas, aplicar os filtros (1.4) e sortear 20.
3. Registrar as métricas diretas de cada PR.
4. Extrair as dependências entre arquivos nas 6 releases e agregar Ca e Ce por módulo.
5. Calcular o ΔI por PR nos 3 PRs sorteados.

DR, TI, AR, SAR, I, ASI e ΔI por release são calculados depois pelo P4, sobre os dados consolidados.

### 1.3 Critérios de aceite do repositório

Todos são eliminatórios.

| # | Critério | Fundamento | Regra |
|---|---|---|---|
| C1 | Linguagem | Decisão do grupo | Linguagem principal no GitHub é Java, TypeScript ou Python |
| C2 | Projeto de software | Passo 1 | Não é fork, arquivado, espelho, tutorial ou lista. Tem arquivo de build ou manifesto |
| C3 | Grande | Passo 1 | ≥ 1.000 estrelas e ≥ 500 PRs mergeados no total |
| C4 | Ativo | Passo 1 | Commit nos últimos 6 meses e ≥ 100 PRs mergeados nos últimos 24 meses |
| C5 | Várias versões | Passo 4, RQ2, RQ4 | ≥ 6 releases estáveis (sem rc, alpha, beta, snapshot) |
| C6 | Várias pessoas revisando | Passo 1 | ≥ 5 revisores humanos distintos nos PRs mergeados nas 5 janelas |
| C7 | Revisão real | Passo 2 | ≥ 50% dos PRs mergeados nas 5 janelas têm revisão ou comentário humano (≥ 1 review, comentário de revisão ou comentário de conversa de um humano que não é o autor) |
| C8 | Bots não dominam | Passo 2 | PRs de bots < 50% dos mergeados nas 5 janelas |
| C9 | PRs suficientes | RQ1, RQ3, RQ4 | ≥ 20 PRs elegíveis (1.4) nas 5 janelas, com ≥ 2 por janela. Conta os PRs elegíveis dentro da população das 5 janelas |
| C10 | `merged_at` preenchido | Janelas e ΔI | ≥ 80% dos PRs mergeados nas 5 janelas têm `merged_at` |
| C11 | Módulos | RQ2 | ≥ 5 módulos de produção pela definição de módulo (seção 4, D2) |
| C12 | Extrator funciona | Passo 4 | A ferramenta da linguagem (D8) extrai as dependências da release mais recente, sem compilar o projeto e sem erro |

C6, C7, C8, C9 e C10 são medidos sobre a mesma população: os PRs integrados nas 5 janelas. Com a busca de PRs mergeados do GitHub, todo PR dentro das janelas tem `merged_at`, então a razão de C10 é 1,0 por construção. Nenhuma outra fonte é usada para ela.

Os limiares numéricos de C3, C4, C6, C7 e C8 são parâmetros do grupo. O GQM diz apenas "grandes, ativos, com bastante histórico e várias pessoas revisando".

**Processo:** o P6 busca, por linguagem, os 1.000 repositórios mais estrelados (`fork:false archived:false`) e aplica C1 a C10 a todos. Os aprovados de cada linguagem são ordenados por `repo_id` e sorteados em 24 posições (semente 42, derivada de `repos:<linguagem>`). As 20 primeiras são titulares e as 4 últimas, reservas. Cada integrante testa C11 e C12 nos seus repos. Quem falha é substituído pela próxima reserva. Ao fim do dia 1, a lista fica congelada em `repos_final.csv`, gerado pela consolidação (etapa 9) a partir dos `repos_Pn.csv`, depois de C11, C12 e das promoções de reserva. O arquivo contém só os titulares aceitos.

Cada repositório registra só o **primeiro critério reprovado**: a avaliação para no primeiro que falha (curto-circuito).

### 1.4 Regras de seleção de PRs

Aplicadas nesta ordem:

1. PR mergeado na branch principal, com `merged_at` dentro da janela (R(w−1) exclusive, R(w) inclusive; datas dos commits das tags, em UTC).
2. Autor não é bot.
3. Pelo menos 1 revisor humano diferente do autor.
4. Pelo menos 1 arquivo de código de produção alterado (exclui PRs só de docs, testes ou build).
5. Sortear 20 PRs por repo, cerca de 4 por janela (semente 42). Se uma janela tiver menos, o restante vem das outras.
6. Dos 20, sortear 3 com `n_modulos_tocados ≥ 1` para `amostra_delta = 1`.

### 1.5 Dados coletados e onde são usados

| Dado | Usado em |
|---|---|
| Nº de revisores, comentários, iterações, tempo até merge, arquivos discutidos e alterados | RQ1 e SAR |
| Dependências entre arquivos, agregadas em Ca e Ce por módulo e release | RQ2 |
| Módulos tocados, linhas alteradas, tipo de PR, total de módulos | RQ3 (controles) |
| ASI antes e depois de cada PR | RQ3 |
| Datas de merge e de release | Janelas da RQ4 |

Nenhum dado fora desta tabela é coletado.

---

## 2. Divisão entre integrantes

### 2.1 Repositórios

| Integrante | Linguagem | Titulares | Reservas |
|---|---|---|---|
| P1 | Java | 10 | 2 |
| P2 | Java | 10 | 2 |
| P3 | TypeScript | 10 | 2 |
| P4 | TypeScript | 10 | 2 |
| P5 | Python | 10 | 2 |
| P6 | Python | 10 | 2 |

Cada integrante roda o pipeline completo nos seus 10 repos: **200 PRs, 60 snapshots e 30 PRs de ΔI**. Em cada linguagem, os 20 repos são divididos pela ordem do sorteio: posições ímpares para o primeiro da dupla, pares para o segundo.

### 2.2 Responsabilidades

| Integrante | Entrega para o grupo |
|---|---|
| **P1** | Script de coleta de PRs (API do GitHub) com os filtros de 1.4. Consolida os arquivos `_Pn` em `*_consolidado.csv` e gera `repos_final.csv` |
| **P2** | Extrator de arestas Java (Depends) e script de ΔI por PR |
| **P3** | Extrator de arestas TypeScript (dependency-cruiser) e **script de agregação de Ca e Ce** |
| **P4** | Script de métricas (DR, TI, AR, SAR, I, ASI, ΔI) e `validar_dados.py` |
| **P5** | Extrator de arestas Python (grimp) e análise estatística (RQ1 a RQ4) |
| **P6** | Script de seleção de repositórios, tabela de `tipo_pr`, slides e PDF |

**Responsabilidades de todos:** rodar o pipeline nos seus repos e rodar `validar_dados.py` antes de entregar.
**Quem valida:** P4 (regras de validação) e P1 (consolidação). Arquivo reprovado volta ao dono.

---

## 3. Contrato de dados

### 3.1 Regras gerais

| Regra | Padrão |
|---|---|
| Formato | CSV, UTF-8, separador `,`, cabeçalho na linha 1, colunas em `snake_case`, na ordem definida abaixo |
| Chave do repo | `repo_id = owner__name`, minúsculo |
| Datas | UTC, ISO 8601 (`2025-03-14T18:22:05Z`) |
| Números | Ponto decimal. Razões com 4 casas. Duração em horas com 2 casas. Sem arredondar antes do cálculo final |
| Ausente | Célula vazia. Nunca `0`, `NA` ou `-` |
| Listas | Separadas por `;` |
| SHAs | 40 caracteres |
| Arquivos | `<tipo>_Pn.csv`. Cada integrante escreve só nos seus |
| Pastas | `brutos/` (JSON da API, nunca editar), `dados/`, `metricas/`, `graficos/`, `logs/` |
| Sorteios | Semente 42, registrada em `logs/` |

### 3.2 `repos_Pn.csv` (dono: cada integrante). Chave: `repo_id`

| Coluna | Tipo / valores | Regra |
|---|---|---|
| `repo_id` | texto | |
| `integrante` | P1 a P6 | |
| `linguagem` | `java`, `typescript`, `python` | |
| `n_releases_estaveis` | int | Só tags estáveis |
| `n_prs_merged_total` | int | |
| `pct_prs_com_revisao` | float 0 a 1 | Nas 5 janelas |
| `pct_prs_bot` | float 0 a 1 | |
| `n_modulos` | int | Pela definição de módulo (D2) |
| `status` | `titular`, `reserva`, `rejeitado`, `falha_extrator` | |
| `criterio_reprovado` | texto | Primeiro critério reprovado. Ex.: `C7`. Vazio se aceito |
| `posicao_sorteio` | int | Posição no sorteio da linguagem (1 a 24); define a ordem das reservas |

### 3.3 `releases_Pn.csv`. Chave: `repo_id` + `release_idx`

| Coluna | Tipo | Regra |
|---|---|---|
| `repo_id` | texto | |
| `release_idx` | `R0` a `R5` | Consecutivas, em ordem cronológica |
| `tag` | texto | |
| `commit_sha` | texto | Commit da tag |
| `release_date` | datetime UTC | Data do commit da tag |

### 3.4 `pr_dados_Pn.csv`. Chave: `repo_id` + `pr_id`

| Coluna | Tipo | Definição |
|---|---|---|
| `repo_id`, `pr_id` | texto, int | |
| `integrante` | P1 a P6 | |
| `janela` | `W1` a `W5` | Janela do `merged_at` |
| `created_at`, `merged_at` | datetime UTC | |
| `merge_commit_sha` | texto | |
| `parent_sha` | texto | Primeiro pai do commit de merge |
| `n_revisores` | int | Humanos distintos que enviaram review ou comentário de revisão, sem autor e sem bots |
| `n_comentarios` | int | Comentários de revisão inline + reviews com texto + comentários da conversa do PR, sem bots |
| `n_iteracoes` | int | Commits do PR com data posterior ao primeiro review enviado |
| `tempo_merge_h` | float, horas | `merged_at − created_at` |
| `arquivos_alterados` | int | Total de arquivos do PR |
| `arquivos_discutidos` | int | Arquivos distintos com ≥ 1 comentário humano (≤ `arquivos_alterados`) |
| `linhas_alteradas` | int | additions + deletions |
| `tipo_pr` | `feat`, `fix`, `refactor`, `chore`, `other` | Pela tabela de `tipo_pr` (D5) |
| `modulos_tocados` | lista | Módulos com ≥ 1 arquivo de produção alterado |
| `n_modulos_tocados` | int | Tamanho da lista |
| `total_modulos` | int | Módulos do sistema na release que fecha a janela |
| `amostra_delta` | 0 ou 1 | 1 se está entre os 3 do ΔI |

### 3.5 `arestas_Pn.csv` (saída do extrator). Chave: `repo_id` + `commit_sha` + `arquivo_origem` + `arquivo_destino`

| Coluna | Tipo | Regra |
|---|---|---|
| `repo_id` | texto | |
| `commit_sha` | texto | Commit das 6 releases, e `sha_pre` e `sha_pos` dos PRs de ΔI |
| `arquivo_origem` | texto | Caminho relativo à raiz do repo. Arquivo que importa |
| `arquivo_destino` | texto | Caminho relativo à raiz do repo. Arquivo importado |
| `extrator` | texto | Ferramenta e versão (D8) |

Só entram arestas entre arquivos de produção internos ao repo. Bibliotecas externas e testes ficam de fora. Arestas duplicadas são removidas.

### 3.6 `acoplamento_Pn.csv` (saída do script de agregação). Chave: `repo_id` + `release_idx` + `modulo`

| Coluna | Tipo | Regra |
|---|---|---|
| `repo_id`, `release_idx`, `commit_sha` | | Iguais a `releases_Pn.csv` |
| `modulo` | texto | Nome pela definição de módulo (D2) |
| `ca` | int | Nº de módulos internos distintos que dependem deste |
| `ce` | int | Nº de módulos internos distintos dos quais este depende |
| `i` | float [0, 1] | `ce / (ca + ce)`. Vazio se `ca + ce = 0` (módulo fora do ASI) |
| `extrator` | texto | Mesma ferramenta de `arestas_Pn.csv` |

Conta-se módulos, não linhas de import. Arestas dentro do mesmo módulo são ignoradas.

### 3.7 `delta_pr_Pn.csv`. Chave: `repo_id` + `pr_id`

| Coluna | Regra |
|---|---|
| `repo_id`, `pr_id` | Só PRs com `amostra_delta = 1` |
| `sha_pre`, `sha_pos` | `parent_sha` e `merge_commit_sha` |
| `asi_pre`, `asi_pos` | Média do `i` dos módulos tocados pelo PR, com Ca e Ce calculados sobre o grafo do sistema inteiro em cada commit |
| `delta_i` | `asi_pos − asi_pre` |
| `delta_relativo` | `abs(delta_i) / n_modulos_tocados` |
| `status_calculo` | `ok` ou `falha`. Motivo em `logs/` |

### 3.8 Arquivos calculados pelo P4 (sobre o consolidado)

**`metricas_pr.csv`**. Chave: `repo_id` + `pr_id`

Colunas: `repo_id, pr_id, dr, ti, ar, sar, delta_i, delta_relativo, linhas_alteradas, modulos_prop, tipo_pr`

- `dr = n_comentarios / arquivos_alterados`
- `ti = n_iteracoes / dias_abertos`, com `dias_abertos = max(tempo_merge_h / 24, 1)`
- `ar = arquivos_discutidos / arquivos_alterados`
- `sar = 0,25 × norm(dr) + 0,25 × norm(ti) + 0,25 × norm(ar) + 0,25 × norm(n_revisores)`, onde `norm` é min-max calculada sobre os 1.200 PRs do piloto
- `modulos_prop = n_modulos_tocados / total_modulos`
- `delta_i` e `delta_relativo` só existem para os PRs da subamostra.

**`metricas_release.csv`**. Chave: `repo_id` + `release_idx`

Colunas: `repo_id, release_idx, asi, delta_i_release, sar_medio_periodo`

- `asi` = média de `i` dos módulos com `i` preenchido.
- `delta_i_release = asi_r − asi_(r−1)`. Vazio em R0.
- `sar_medio_periodo` = média do SAR dos PRs mergeados entre R(r−1) e R(r). Vazio em R0.

### 3.9 Validação (`validar_dados.py`, rodado por todos antes de entregar)

O arquivo é reprovado se tiver:

- coluna faltando, sobrando ou fora de ordem;
- chave duplicada;
- `arquivos_discutidos > arquivos_alterados`;
- SHA com tamanho diferente de 40;
- data fora do formato UTC ou `merged_at < created_at`;
- `janela` inconsistente com `merged_at` e `releases_Pn.csv`;
- `i` fora de [0, 1] ou diferente de `ce / (ca + ce)`;
- aresta em `arestas_Pn.csv` com origem ou destino fora do repo, ou com `commit_sha` que não está em `releases_Pn.csv` nem em `delta_pr_Pn.csv`;
- `extrator` diferente entre `arestas_Pn.csv` e `acoplamento_Pn.csv` para o mesmo repo;
- repo `titular` sem as 6 releases em `releases_Pn.csv` e `acoplamento_Pn.csv`;
- repo com menos de 20 PRs, exceto se justificado em `logs/justificativas_Pn.txt` (formato abaixo);
- `amostra_delta = 1` sem linha em `delta_pr_Pn.csv`, ou diferente de 3 por repo;
- ausente representado como `0`, `NA` ou `-`.

**Justificativa de repo com menos de 20 PRs.** O arquivo `logs/justificativas_Pn.txt` tem uma linha por repo, no formato `<repo_id>: <motivo>`. A etapa de validação aceita o repo se ele estiver listado.

Chave duplicada é checada na leitura para a validação e de novo na consolidação. Na consolidação, uma chave repetida entre integrantes aborta a etapa e o arquivo volta ao dono.

---

## 4. Decisões fechadas

| # | Decisão | Regra definida |
|---|---|---|
| **D1** | Pesos e normalização do SAR | Min-max sobre os 1.200 PRs, pesos iguais (0,25 para DR, TI, AR e `n_revisores`) |
| **D2** | Definição de módulo | Java: subprojeto com arquivo de build (`pom.xml`, `build.gradle(.kts)` ou, havendo `settings.gradle(.kts)` na raiz, qualquer `*.gradle(.kts)`) e código em `src/main/java`, em qualquer nível; agregadores sem código e `buildSrc` ficam de fora. TypeScript: pacote de workspace (Lerna e globs de workspace). Python: com pacote único, o pacote e seus subpacotes diretos; senão, pacote de 1º nível. Módulo sem código de produção não conta. Repo com um único módulo não passa em C11 |
| **D3** | O que é comentário | Comentários de revisão inline + reviews com texto + comentários da conversa do PR, sem bots |
| **D4** | O que é iteração pós-review | Commits do PR com data posterior ao primeiro review enviado |
| **D5** | Regra de `tipo_pr` | Prefixo do título ou label. Sem correspondência: `other`. O P6 escreve a tabela única de mapeamento, e o título tem precedência sobre o label |
| **D6** | TI com `dias_abertos < 1` | Usar `dias_abertos = 1` |
| **D7** | Unidade estatística da RQ4 | Pares (repo, janela), cerca de 300, reportando também por linguagem |
| **D8** | Extração de dependências | Depends (Java, granularidade de arquivo), dependency-cruiser (TypeScript, saída JSON) e grimp (Python), todos sobre o código-fonte, sem compilar. Cada um gera só `arestas_Pn.csv`. Ca, Ce e I são calculados exclusivamente pelo script de agregação, igual para as três linguagens |

**Ferramentas descartadas:** JDepend e jdeps (exigem bytecode, ou seja, compilar, o que viola C12) e ferramentas que calculam o próprio Ca/Ce com definições distintas.

**Limitações registradas:**
- `n_iteracoes` perde precisão se o PR teve force-push.
- Os extratores diferem entre linguagens, então a análise de acoplamento (RQ2, RQ3 e RQ4) é reportada também por linguagem.

**A validar no teste de fumaça (C12):**
- TypeScript: se os imports entre pacotes do workspace são resolvidos como arquivos internos. Caso contrário, o P3 mapeia o nome do pacote para a pasta do workspace antes de gerar as arestas.
- Java: se o Depends roda nos repos grandes com a memória disponível (ele aceita ajuste de heap, como `-Xmx4g`).
- Python: se o grimp encontra os pacotes a partir da raiz do repo sem instalar as dependências.