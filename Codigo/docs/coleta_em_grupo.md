# Coleta em grupo (v1.3, etapa 2)

Como cada integrante minera na própria máquina sem repetir trabalho, sem gastar cota à toa e sem
precisar vigiar o computador. Voltar para o [README](../README.md).

## O que a coleta grava (auditoria da etapa 2)

O funil busca cada PR **uma só vez** e grava o PR inteiro na hora (`ArchivingPullRequestSource`).
Antes, o funil só guardava contagens (`total`, `readable`, `human_authored`) e descartava o resto,
e a etapa 4 antiga buscava tudo de novo (cota em dobro, e ainda exigia releases e checkout).

| Dado que as métricas pedem (seção 6) | Onde fica |
|---|---|
| PR: `createdAt`, `mergedAt`, autor, bot/IA, base, SHAs de merge, título, rótulos, adições/remoções, pronto para revisão, primeira revisão, método de merge | `pr_dados` |
| Arquivos alterados, com caminho, `changeType`, adições, remoções, produção/teste e motivo de exclusão | `pr_arquivos` |
| Reviews: autor, `state`, corpo, `submittedAt`, commit, associação | `reviews` |
| Comentários inline: autor, corpo, caminho, linha, thread, resolvido, desatualizado, resposta a | `comentarios_inline` |
| Comentários da conversa: autor, corpo, data | `comentarios_conversa` |
| Commits do PR: SHA, `committedDate`, autor | `commits_pr` |
| Controle de qualidade por repositório (protocolo 7.12) | `logs/qc_coleta_<Pn>.csv` |
| Metadados: estrelas, linguagem, `createdAt`, `pushedAt`, arquivado, template, licença, `share_lang`, tamanho em disco, **presença de CI** | `evidencia_bruta` (`repository_metadata`) |
| Estrutura do snapshot final: arquivos de produção, módulos, arestas, **LOC de produção** | `evidencia_bruta` (`structure`) |

Nada é filtrado: PR de bot, de agente de IA e sem revisão ficam, marcados. Review pós-merge é
gravado com a data; o filtro *as-of* (`< 2026-10-24T00:00Z`) e a regra de review válido são
aplicados depois, nas métricas. `janela` (por release) fica vazia e os módulos tocados são
atribuídos depois, pelo layout congelado (`extract-pr-edges`).

**Número de contribuidores** (característica da RQ1) não precisa de pedido extra: sai dos dados
gravados (autores humanos distintos dos PRs e dos commits do período).

## Uma thread dedicada por token

Regra: cada conta ativa tem **a sua thread**, e a thread só usa o token da sua pista. Quem
coordena é o `LaneScheduler`: uma fila, cada unidade (candidato) em um único trabalhador por vez. Por padrão são 2 threads por conta (`threads_per_token`), ambas presas ao mesmo token, para que a extração local de um candidato não pare a API; o gate por conta mantém 1 requisição em voo.

- **Pista = conta.** Tokens da mesma conta dividem a cota (a API conta por conta), então valem
  como uma pista só; o segundo token é reserva dentro da pista. Enquanto não se prova que a cota
  é independente, ele **não** conta como capacidade extra.
- **Sem troca silenciosa.** O cliente HTTP da thread nunca escolhe outro token. Se o token não
  pode atender, o pedido nem é feito: levanta `TokenUnavailable`, a unidade volta ao início da
  fila e outro trabalhador a assume. A thread dorme até a cota voltar (em fatias de 30 s, sem
  tentar nada, sem CPU).
- **O que cada resposta significa:**

  | Resposta | Estado do token | O que acontece |
  |---|---|---|
  | `remaining` abaixo do piso ou 403/429 com `remaining = 0` | esfria até o `reset` | pontos (GraphQL) e requisições (REST, busca) são baldes separados |
  | limite secundário / `retry-after` | esfria o tempo informado; sem `retry-after`, 1, 2, 4 ... min (até 15) | |
  | `RATE_LIMITED` num 200 sem cabeçalhos | esfria 1 min (reset desconhecido) | nada de presumir a cota |
  | 401 | **desabilitado** (não volta nesta execução) | a pista se aposenta; uma reserva assume |
  | 403 sem cabeçalho de limite (permissão) | 3 seguidos desabilitam | o erro vai para a unidade; **não** se troca de conta para contornar |
  | 5xx, rede, timeout | não é do token | retentativa e espera por queda de rede (abaixo) |

- **Reserva e retomada.** `max_lanes` limita as contas que trabalham ao mesmo tempo; as outras
  ficam de reserva e entram quando uma conta cai. O token volta sozinho quando o `reset` passa.
  Se todos esfriam, todos dormem até o primeiro `reset`; se todos são recusados, a etapa para com
  um erro claro (nada de tentar para sempre).
- **Configuração, sem mexer no código:** adicionar/trocar token = editar `GITHUB_TOKENS`;
  desabilitar = `[github] disabled_tokens = ["<token_id>"]` (o `token_id` aparece no Preflight e
  nos logs, nunca o token).
- **Observabilidade:** o log marca cada operação com `lane tk-<id>`; o relatório de
  monitoramento (a cada 50 candidatos ou 1 h) traz uma linha por token (pedidos, unidades,
  espera, cota conhecida, erros) e `logs/tokens_<Pn>.json` é regravado ao fim. Cota desconhecida
  aparece como `quota unknown`.
- **Idempotência.** O progresso só é gravado quando a unidade termina; PRs, evidência e
  decisões são trocados pela chave, e as respostas já buscadas ficam em `brutos/`. Reexecutar a
  unidade devolvida (ou retomar depois de uma queda) não repete cota nem linha.

```toml
[run]
jobs = 0                # automático: threads_per_token x tokens habilitados
# threads_per_token = 2 # padrão: 2 threads por conta, cada uma presa ao token da sua pista, para sobrepor clone/extração à API (1 = estrito)
# local_workers = 0     # clones/extrações simultâneos: min(núcleos - 2, 4)
[github]
# max_lanes = 0         # contas ao mesmo tempo (0 = todas); o resto é reserva
# disabled_tokens = []
```

Com `--jobs 1` o percurso é serial e usa o caminho antigo (referência de determinismo).

## Várias máquinas sem repetir candidato

Cada integrante usa o **mesmo** `seed`, `members`, `partition_salt` e lista datada, e o seu `member`:

```toml
[run]
member  = "P3"
members = ["P1", "P2", "P3", "P4", "P5"]

[selection]
split            = "hash"
partition_salt   = "<o mesmo sal em todas as máquinas>"
own_partition    = true
partition_margin = 0.25   # meta própria = ceil(1000 / 5 x 1,25) = 250 aprovados
```

Cada máquina avalia só os candidatos da sua fatia (`SHA-256(sal | repo_id) mod 5`), na ordem
global, e as posições gravadas são as globais. O log final diz `resolved up to global position N`.
`revarq-check-prefix` (e `revarq-consolidate`, que o chama antes de gravar) une as decisões
das máquinas, tira o repositório repetido por ID (`databaseId`) e confere que **todas** cobrem o
prefixo global K (a posição do aprovado de número `target_approved` na união). Se uma ficou
aquém, recusa e diz qual: rode-a de novo com `target_approved` maior.

## Sem vigiar o computador

```bash
scripts/coletar.sh revarq.toml
```

- impede o computador de dormir (`caffeinate` no macOS, `systemd-inhibit` no Linux);
- se o comando sai com código 1 (fail-fast, falha numa unidade), espera 2 min (dobra até 30 min) e
  retoma de onde parou, até 12 reinícios **sem avanço**; o código 2 (configuração, trava da pasta,
  Preflight) não é repetido;
- a retomada não cobra a cota de novo: cada resposta fica em `brutos/` e cada PR e cada candidato
  só são gravados uma vez.

Queda de rede não derruba a coleta: sem conexão, o cliente espera 15 s, 30 s, ... até 5 min entre
tentativas, por até `[github] max_outage_seconds` (padrão 6 h; 0 desliga) e continua sozinho.

## Janela e contribuidores

`janela_fixa` dos PRs gravados é a do calendário v1.3 (13 janelas de 90 dias, `[início, fim)`,
vazia no resto de 41 dias), não a da grade antiga de `[study]`. O número de contribuidores sai
dos dados gravados (autores humanos distintos de `pr_dados` e `commits_pr`).

## Primeiro teste real

1. `revarq-preflight` (mostra os `token_id`, as contas e as cotas; o teste de fumaça usa um
   repositório e PRs reais).
2. `uv run revarq-select-repos --only <owner__name>` num repositório pequeno e confira
   `pr_dados`, `reviews`, `qc_coleta_<Pn>.csv` e `logs/tokens_<Pn>.json`.
3. `scripts/coletar.sh`.
