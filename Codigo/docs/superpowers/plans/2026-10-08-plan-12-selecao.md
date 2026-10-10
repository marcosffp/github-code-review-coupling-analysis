# Plano 12: seleção nova dos repositórios conforme o protocolo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** refazer a etapa 1 (`select-repos`) e a checagem por candidato (`check-repo`) para seguir a seção 5 do protocolo: lista de candidatos pela API com os filtros de universo e de atividade, funil de filtros baratos (cultura de revisão, método de merge), lista **embaralhada com semente 42** percorrida em ordem até **25 TypeScript e 25 Python**, `candidatos_rejeitados.csv` com o motivo de cada rejeição, disjunção dos 46 repositórios do piloto, estrutura de módulos e extratibilidade por candidato, e divisão dos aceitos entre os integrantes por repositório.

**Por que:** o piloto escolhia por estrelas (sem embaralhar), com 24 por linguagem e Java, dividia entre seis membros fixos (P1 a P6) por paridade da posição e não registrava as rejeições (lições L12 a L15, D6, 5.1 a 5.7). Sem Java, P1 e P2 ficaram sem repositórios.

**Architecture:** no pipeline existente. A avaliação de candidatos continua sendo uma cadeia de critérios (`domain/criteria/*`, `CriteriaEvaluator`) avaliada de forma preguiçosa e memoizada, agora com os critérios do protocolo; o sorteio por posição vira percurso ordenado de uma lista embaralhada; o roster por integrante passa a ser a divisão dos aceitos em partes (`[run] members` configurável). O que depende de extração (módulos, extratibilidade) usa as peças dos Planos 10 e 11 (`FrozenLayout`, extratores, resolvedores). Cortes marcados **[calibrar]** no protocolo viram opções de `[selection]` com a proposta do protocolo como padrão.

**Base:** `master` (Planos 8 a 11 mergeados).

## Decisões deste plano (já tomadas; não perguntar)

1. **Universo (5.1):** linguagem principal TS ou Python com ≥ 70% do código de produção (a partir de `languages` do GitHub, em bytes), não fork/espelho/arquivado, não lista/documentação/dados/tutorial/template/"awesome" (palavras em nome, tópicos e descrição, lista configurável), licença aberta (`licenseInfo.spdxId` não vazio e diferente de `NOASSERTION`/`OTHER`), **disjunto dos 46 antigos** (arquivo `Artefatos/repos_antigos.csv` com a lista, gerado a partir de `dados/dados/repos_P*.csv`; a seleção lê o caminho de `[selection] excluded_repos_file`), sem submódulos git essenciais nem código vendorizado dominante (aproximação documentada: `.gitmodules` presente e `vendor/`/`third_party/` com > 30% dos arquivos).
2. **Atividade (5.2):** histórico ≥ 36 meses, commit nos últimos 6 meses, **≥ 1.000 e ≤ 8.000 PRs integrados** na janela de estudo (`[study]`, 24 meses), e **mediana ≥ 20 PRs revisados por janela de 30 dias com no máximo 10% das janelas abaixo de 8** [calibrar]. A janela de estudo vem da grade `[study]`.
3. **Cultura de revisão (5.3):** ≥ 60% dos PRs integrados com autor humano têm review ou comentário de humano diferente do autor; bots e agentes de IA < 20%; commits sem PR < 30% dos commits [calibrar]; entre os PRs revisados, 20% a 80% têm ≥ 1 comentário inline [calibrar]. Todas as contagens do funil são **gravadas** (`candidatos_funil`), aceitando ou rejeitando.
4. **Método de merge (5.4):** ≥ 80% dos PRs por squash ou merge commit; rebase-merge e PRs em pilha ≤ 20%. Como o método `rebase` não é inferível pelos dados baratos (ver Plano 9), a regra usa `merge` + `squash` inferidos ≥ 80% e trata `unknown` como não conforme só quando passar de 20%; a verificação `git diff` × lista de arquivos (≥ 90% em 30 PRs) fica no piloto por candidato (decisão 5).
5. **Estrutura e extratibilidade (5.5, 5.6), por candidato, no piloto de 1 snapshot e 20 PRs:** módulos entre 8 e 60 no último snapshot, nenhum módulo com mais de 40% dos arquivos de produção, ≥ 20% das arestas cruzam fronteira de módulo [calibrar], ≥ 80% dos módulos do último snapshot já têm arquivos no primeiro; Python: ≥ 90% dos arquivos de produção com import interno têm ≥ 1 aresta de saída; TypeScript: razão de não resolvidos/medidas ≤ 0,3; tempo de extração ≤ 60 s por commit; `git diff --name-only pai merge` coincide com a lista de arquivos do PR em ≥ 90% dos 20 PRs do piloto.
6. **Procedimento (5.7):** (1) consulta à API com os filtros 5.1 e 5.2 gera a lista de candidatos, **salva com data** em `candidatos_lista_<data>.csv`; (2) embaralhar com **semente 42** (`SeededSampler`); (3) percorrer em ordem aplicando 5.3 a 5.6 e parar em **25 TS e 25 Python**; (4) gravar `candidatos_rejeitados.csv` com o motivo de cada rejeição; (5) **proibido substituir à mão**: se a lista acabar antes da meta, a etapa termina com `exit 1` e orienta ampliar a consulta (nova versão, com data) e continuar em ordem, sem reiniciar o embaralhamento do que já foi avaliado.
7. **Divisão por integrante:** `[run] members` (lista de nomes, padrão `["P1", "P2", "P3", "P4", "P5", "P6"]`) e `[selection] split = "round_robin"`: os aceitos, na ordem do percurso, são distribuídos um a um entre os integrantes, separadamente por linguagem; titular vs. reserva deixa de existir (a meta é 50 e o mínimo aceitável 40). O restante do pipeline lê o roster de cada integrante como antes.
8. **Convenções do projeto:** código em inglês; docstrings, documentação e cabeçalhos de CSV em português; funções pequenas; teste de arquitetura; um commit por tarefa, título exato, **sem `Co-Authored-By`**; token só em `GITHUB_TOKENS`.

## Convenções

Uma branch `pipeline/NNN-slug` por tarefa, um commit, título exato. TDD. Cada agente roda lint, tipos e **só os testes das áreas que mexeu**; a suíte completa roda uma vez no fim. Nenhum teste toca rede ou token.

## Tarefas

### Task 600: lista de candidatos e funil barato
Branch `pipeline/600-candidate-funnel` · Título `feat(selection): build the dated candidate list and record the cheap-filter funnel`
Resumo: 5.1, 5.2, 5.3 e 5.4 por GraphQL, com todas as contagens gravadas.
- Fonte de busca e informação em `adapters/github/` (reaproveite `RepositorySearch`, `RepositoryInfoSource` e os modelos de PR do censo): consulta com os filtros da decisão 1 e da primeira parte da decisão 2, paginada abaixo do teto de 1.000 (divida a busca por faixas de estrelas ou de data de criação), gravando `candidatos_lista_<data>.csv`. Funil por candidato (contagens de PRs integrados na janela, % com revisão humana, % de bots, % de commits sem PR, % de PRs revisados com comentário inline, distribuição do método de merge, mediana de PRs revisados por janela e fração de janelas com menos de 8): novos critérios em `domain/criteria/` (um por regra, com limiares em `[selection]` e as marcas [calibrar]) e `candidatos_funil` com todas as contagens, aceitando ou rejeitando. Os critérios C1 a C12 do piloto continuam existindo para o modo legado, escolhidos por `[selection] mode = "protocol" | "pilot"` (padrão `protocol` quando `[study]` está configurado).
- Testes: fontes falsas, cada critério com tabelas de borda, funil gravado também para rejeitados, ambos os adaptadores.

### Task 601: percurso embaralhado e rejeições
Branch `pipeline/601-shuffled-walk` · Título `feat(selection): walk the shuffled list to 25 per language and record every rejection`
Resumo: 5.7 e a divisão por integrante.
- `EvaluateCandidates`/`SelectRepositories` e `draw`: no modo `protocol`, embaralha a lista com `SeededSampler.derive("candidates:<lang>")`, percorre em ordem aplicando os critérios (preguiçosos, parando no primeiro que reprova), para em `target_per_language` (padrão 25) aceitos por linguagem, grava `candidatos_rejeitados.csv` (repo, linguagem, critério, valor, limiar, posição no percurso) e distribui os aceitos entre `[run] members` em rodízio por linguagem, gravando `repos_<Pn>.csv`. Disjunção dos antigos e `exit 1` com orientação se a lista acabar antes da meta; reexecução retoma sem reembaralhar nem reavaliar (checkpoint por candidato).
- O sorteio antigo por posição e a paridade ficam atrás de `mode = "pilot"`. `Member` deixa de ser um enum fixo de seis valores quando `[run] members` é configurado (validação dos nomes); o resto do código que usa `Member.P1..P6` continua funcionando com o padrão.
- Testes: percurso determinístico com a semente, parada em 25 por linguagem, rejeições com motivo, lista que acaba antes da meta, retomada, divisão em rodízio com membros 2, 3 e 6, disjunção dos antigos, mesmo resultado com `jobs=1`/`jobs=4`.

### Task 602: estrutura e extratibilidade por candidato
Branch `pipeline/602-candidate-structure-gate` · Título `feat(stages): gate candidates on module structure and extractability`
Resumo: 5.5 e 5.6.
- Em `check-repo` (modo `protocol`): para cada candidato aceito pelo funil, clona (portão de rede e retry do Plano 8), usa o último snapshot, aplica o layout congelado (`FrozenLayoutFactory`) e os extratores de snapshot (grimp, dependency-cruiser com a re-resolução do Plano 10) e mede o que a decisão 5 pede, mais o tempo de extração por commit e a verificação `git diff` × lista de arquivos em 20 PRs. Resultado em `candidatos_estrutura` e no funil; o candidato que reprova vai para `candidatos_rejeitados.csv` com o critério, e o percurso continua até 25 por linguagem (a avaliação estrutural entra no percurso da tarefa 601 como último critério da cadeia).
- Testes: repositórios criados em `tmp_path`, extratores falsos para a medição e git local, cada limite de 5.5/5.6 com caso de borda, tempo medido com relógio injetado.

### Task 603: lista dos 46 repositórios antigos e documentação
Branch `pipeline/603-selection-docs` · Título `docs: document the protocol selection and add the old repository list`
Resumo: disjunção e guia.
- `Artefatos/repos_antigos.csv` gerado a partir de `dados/dados/repos_P*.csv` (só `repo_id`, `linguagem`), com um script de uma linha documentado; `docs/etapas.md` (etapa 1 e `check-repo` nos dois modos), `docs/mudancas_da_coleta.md` (seção do Plano 12, o que continua [calibrar], o que mudou na divisão entre integrantes), `README.md`, `revarq.example.toml` (`[selection]` com `mode`, `target_per_language`, `excluded_repos_file` e os limiares) e os scripts de orquestração se a ordem das etapas mudar. Teste de documentação verde.
