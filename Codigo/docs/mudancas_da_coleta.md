# Mudanças da coleta

Esta é a página para o grupo: o que a coleta corrigida (Plano 9) muda em relação ao piloto, como começar uma coleta nova, o que fazer com o rate limit e com os tokens, o que o grupo ainda precisa decidir e o que ainda **não** está pronto. As siglas L1 a L30 e D1 a D9 são as lições e as decisões do protocolo da nova coleta. Voltar para o [README](../README.md). Os detalhes de cada etapa estão em [etapas](etapas.md).

> Tudo o que está aqui foi conferido no código e nos testes (que usam fakes, sem rede). A coleta corrigida **ainda não foi executada contra o GitHub real**: a consulta nova de PRs, o custo em requisições e o adaptador SQLite com dados reais não foram observados.

## O que mudou em relação ao piloto

Os dados do piloto passam a ser **exploratórios**. Os números dele não são comparáveis com os da coleta nova.

| Assunto | Piloto | Coleta corrigida |
|---|---|---|
| Amostragem de PRs (L1) | 20 PRs por repositório, sorteados entre os elegíveis (`selection.prs_per_repo`, cota por janela) | **Censo**: todos os PRs integrados na branch padrão com `merged_at` nas janelas, de qualquer autor. A chave `prs_per_repo` é recusada com `ConfigurationError` |
| Elegibilidade (L6) | Só PRs com revisor humano, autor que não é bot e arquivo de produção | Nada é filtrado na coleta. Bots e agentes de IA são **marcados** (`autor_e_bot`, `autor_e_agente_ia`), PRs sem revisão ficam (`teve_revisao_humana = 0`). A regra antiga só escolhe a amostra de ΔI (3 PRs por repositório) e o critério C9 da seleção |
| Texto dos comentários (L7, D5) | Só autor e data | Corpo de reviews, comentários inline e comentários de conversa, **sem truncar**, com id, tipo de conta, `autor_associacao`, `autor_e_bot` e `autor_e_autor_pr` |
| DR (L5) | Contava comentários do próprio autor (34,9% dos contados) | `n_comentarios` não conta o autor, bots nem contas removidas (`ghost`); o texto de um review também não entra. `dr` e `ar` dividem por `n_arquivos_producao` |
| Java (L15, D1) | Incluído (extrator Depends) | **Removido**. Só Python e TypeScript. Dados com `java` e as chaves `extractors.depends_jar`, `depends_heap`, `java_executable` e `github.manifest_files.java` são recusados |
| Armazenamento (L16) | Um CSV por tipo e por integrante, reescrito inteiro a cada gravação; checkpoint reescrito a cada marca | Adaptador **SQLite** (`storage.adapter = "sqlite"`) atrás das mesmas portas; checkpoint de custo constante também no CSV; cada PR gravado de uma vez com os filhos; retomada sem rebuscar os PRs já gravados |
| Tabelas novas | Só `pr_dados` | `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr` (por integrante, com consolidados) |
| Colunas novas de `pr_dados` | | Entre elas `autor_e_agente_ia`, `teve_revisao_humana`, `n_arquivos_producao` e as 18 do protocolo 7.2 (`titulo`, `rotulos`, `autor_associacao`, `pronto_para_revisao_em`, `primeira_revisao_em`, `mesclado_por`, `pais_do_merge`, `metodo_de_merge`, `numero_no_assunto_do_merge`, `base_ref`, `adicoes`, `delecoes`, `arquivos_alterados_total`, `n_commits`, `truncado`, `em_pilha`, `pr_grande`, `cria_ou_remove_modulo`). A lista completa está na etapa 4 de [etapas](etapas.md) |
| Controle de qualidade (protocolo 7.12) | Não havia | `logs/qc_coleta_Pn.csv`, uma linha por repositório; a etapa 8 reprova se alguma não fecha |
| Metadados de execução (7.11) | Não havia | `logs/metadados_Pn.json` (data, hash do código, versões das ferramentas, semente, nome da variável do token, esperas por rate limit, unidades com falha) |
| Entrega dos CSVs | Os próprios arquivos do pipeline | `revarq-export-csv` grava `exportacao/<esquema>_<sufixo>.csv`, determinístico: o SQLite e o CSV geram os mesmos bytes |
| Agentes de IA | Não existiam | Lista padrão (`copilot-swe-agent`, `devin-ai-integration[bot]`, `chatgpt-codex-connector[bot]`) somada a `bots.ai_agent_logins`; um agente de IA também conta como bot |
| Validação | Seis arquivos | Onze arquivos, com as regras novas de contagem de comentários e arquivos, de PR truncado, de linhas filhas sem PR e o controle de qualidade; funciona com `csv` e `sqlite` |
| Mínimo de PRs (`minimum_pull_requests`, 20) | Sobre a amostra | Sobre o total coletado |
| Padrão do `revarq.example.toml` | `storage.adapter = "csv"`, `data_dir = "../dados"` | `storage.adapter = "sqlite"`, `data_dir = "../dados_coleta"` |

Chaves de configuração removidas: `selection.prs_per_repo`, `extractors.depends_jar`, `extractors.depends_heap`, `extractors.java_executable` e `github.manifest_files.java`. Chave nova: `bots.ai_agent_logins`. Efeitos nos números (DR, AR, SAR, amostra de ΔI) estão em "O que mudou em relação ao piloto" no fim de [etapas](etapas.md).

## Como começar uma coleta nova

1. Copie `revarq.example.toml` para `revarq.toml` e ajuste `run.member`. O exemplo usa a pasta nova `../dados_coleta` e o adaptador `sqlite`.
2. **Use uma pasta de dados nova e vazia.** Os arquivos do piloto (`../dados`, versionados no repositório) não são lidos: um `pr_dados_Pn.csv` sem as colunas novas, ou com `java`, é recusado na leitura com uma mensagem que aponta a causa. Também não reaproveite um `brutos/` antigo: a consulta de PRs mudou e a chave do cache mudou com ela, então a primeira execução refaz todas as requisições.
3. Remova do seu `revarq.toml` antigo as chaves removidas (acima), se você partiu de uma cópia antiga.
4. Defina o token só na variável de ambiente (veja abaixo) e teste com `--only owner__name` em um repositório antes de rodar tudo.
5. Rode as etapas na ordem (ou `scripts/run_pipeline.sh`; o orquestrador não roda a exportação).
6. Ao final, rode `uv run revarq-export-csv --config revarq.toml` para gerar os CSVs em `exportacao/`.

Não troque `storage.adapter` no meio de uma coleta: os dados não são migrados entre adaptadores. Não rode dois comandos ao mesmo tempo na mesma pasta de dados e no mesmo integrante. Os arquivos `work/`, `brutos/` e os bancos são grandes; o `.gitignore` ignora `brutos/`, `dados_coleta/work/` e `dados_coleta/**/*.sqlite*`. O que entra no git é decisão do grupo.

## Qual adaptador usar

- **`sqlite` (padrão)**: use para o censo. Cada PR é gravado numa transação, sem reescrever arquivos.
- **`csv`**: funciona em todas as etapas e é igual em resultado, mas cada gravação de PR reescreve os arquivos inteiros, então o custo total cresce com o quadrado do número de PRs (O(N²)) e não serve para a escala do censo. Fica para repositórios pequenos e testes.

Verificado: o teste de ponta a ponta `tests/e2e/test_storage_adapters.py` roda as etapas 2 a 10 (releases até métricas, com a validação) com os dois adaptadores e compara os registros; o sorteio da etapa 1 grava pelas mesmas portas de armazenamento, mas com o SQLite só foi exercitado até a avaliação (o sorteio é substituído no teste). A análise (etapa 11) e a exportação também rodaram com `sqlite` num teste descartável feito para esta documentação, sem erro. Os CSVs que o grupo entrega saem de `revarq-export-csv`.

## Rate limit e tokens

- O censo traz todos os PRs integrados de cada repositório, com reviews, comentários, commits e arquivos. O custo por página de busca no pior caso é de 1.473 nós por PR (36.825 nós com a página padrão de 25 PRs, contra o limite de 500.000 do GitHub). O número real de requisições com dados reais é desconhecido; observe a linha `http: ... requests ...` que as etapas 1, 2 e 4 imprimem e `logs/metadados_Pn.json`.
- O limite é **por token** (5.000 por hora no GraphQL); mais threads (`--jobs`) não aumentam o orçamento. Com mais tokens em `GITHUB_TOKENS` (separados por vírgula) o orçamento cresce. O pipeline espera o reset sozinho, o que pode levar até uma hora por espera.
- As respostas ficam em `brutos/`: repetir a execução quase não gasta cota. O cache não expira.
- **O token só vai na variável de ambiente** (`GITHUB_TOKENS`). Nunca em conversa, em arquivo versionado, em log, em teste ou em mensagem de commit. Se um token vazou, revogue-o. O pipeline não grava o valor do token em `brutos/`, nos metadados nem nas mensagens de erro (só o **nome** da variável vai para `metadados_Pn.json`).

## O que o grupo ainda precisa decidir ou corrigir

Itens do protocolo marcados **[calibrar]** (cortes propostos que um piloto deve confirmar ou ajustar **antes** da coleta completa, registrando o ajuste):

- Mediana de pelo menos 20 PRs revisados por janela de 30 dias, e no máximo 10% das janelas com menos de 8 (seção 5.2).
- Commits sem PR abaixo de 30% dos commits (5.3).
- Entre os PRs revisados, 20% a 80% com pelo menos um comentário inline (5.3).
- Pelo menos 20% das arestas de arquivo cruzando fronteira de módulo (5.5).

Outros pontos que dependem do grupo ou do código atual:

- **Lista padrão de agentes de IA.** Os três logins acima são um ponto de partida curto e precisam ser **confirmados pelo grupo**; o que faltar entra em `bots.ai_agent_logins`. A comparação ignora maiúsculas e minúsculas.
- **Divisão do sorteio.** Sem Java, as linguagens são TypeScript (P3 e P4) e Python (P5 e P6): **P1 e P2 não recebem repositórios**. A divisão entre os seis integrantes precisa ser refeita (hoje são 20 titulares e 4 reservas por linguagem, 10 e 2 por integrante da dupla).
- **`caminho_anterior` fica vazio** em `pr_arquivos`, porque o GraphQL não informa o caminho anterior de um arquivo renomeado.
- **`metodo_de_merge` nunca vale `rebase`**: `merge` (2 ou mais pais), `squash` (1 pai e `(#N)` do próprio PR no fim do assunto) ou `unknown`. Confirmar rebase exige comparar com a lista de arquivos do PR.
- **`primeira_revisao_em`** conta só atividade de humanos que não são o autor (reviews e comentários inline); comentário de conversa não conta.
- **`em_pilha` é sempre 0** no censo (só entram PRs com base no branch padrão) e **`cria_ou_remove_modulo` fica vazio**. A coluna `janela_fixa` (Plano 10) só é preenchida com `[study]` configurado; `janela` passa a poder ficar vazia, para o PR que só pertence à grade fixa.
- **PRs truncados** (`truncado = 1`) ficam no armazenamento e fazem o controle de qualidade da coleta reprovar; é preciso decidir o que fazer com eles (a contagem deve ser reportada).
- **Critério C9 e amostra de ΔI** ainda usam a regra antiga de elegibilidade.

## O que ainda não está pronto (Plano 10)

Nada disto existe no código; as etapas 5 a 11 continuam as do piloto:

- Janelas fixas de 30 dias (hoje as janelas são por release).
- Layout de módulos congelado no último snapshot, dono único por arquivo.
- Respostas de acoplamento em camadas (churn total, entre e intra módulos, delta de fronteira, por arquivo).
- Extração local ao diff das arestas de cada PR e os gates de extratibilidade (razão de imports não resolvidos, resolução de aliases do TypeScript).
- Nova seleção de 50 repositórios, disjunta dos 46 do piloto.
- SAR por ranks percentis, SAR residual e SAR encolhido (hoje é o min-max do piloto, ajustado sobre todos os PRs com arquivo de produção, inclusive bots e PRs sem revisão).
- Definição da população analítica e das sensibilidades; análise com erros padrão agrupados por repositório, modelos mistos, bootstrap de repositórios e cálculo de poder. A análise da etapa 11 continua a do piloto.
- Classificador de qualidade da revisão e rotulagem de comentários.
