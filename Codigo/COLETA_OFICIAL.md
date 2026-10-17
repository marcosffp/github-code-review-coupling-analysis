# Coleta oficial em grupo: o que cada pessoa faz

Este arquivo é o roteiro da coleta oficial do estudo (documento `revarq_documento_unico_v1.3.md`, na raiz do repositório). Ele vale para **as sete pessoas que vão minerar** e para qualquer **assistente de IA** que uma delas use (veja a seção 9). Siga na ordem e **não improvise**: o resultado só é válido se todo mundo rodar a mesma versão do código, a mesma configuração e a mesma lista de candidatos.

> **Tudo o que está aqui foi testado numa simulação** com 6 e com 7 integrantes (os 7 códigos, cada um com a sua pasta de dados e a sua conta, na mesma máquina, com 5 repositórios de 1000 a 1100 estrelas), não na coleta de verdade. A coleta em escala (milhares de repositórios, horas de execução) ainda não foi feita por ninguém; o primeiro dia é de observação (seção 7).

> **O que é "aprovado" (coleta v1.3.4, meta na RQ4).** Na coleta, **aprovado = elegível à RQ4**, e não mais só à RQ1. A RQ4 exige tudo o que a RQ3 e a RQ1 exigem, então os mesmos 1.000 repositórios valem para as **RQ1, RQ3 e RQ4**; a RQ2 só vale dentro deles, quando o repositório também é elegível a ela (`candidatos_decisao` guarda as quatro decisões de cada candidato). A meta de 1.000 e os 179 por máquina contam esses aprovados. A RQ4 é bem mais rara que a RQ1, então são avaliados **muito mais candidatos** (estimativa: cerca de 65 mil da lista, uns 40%, contra cerca de 5 mil antes) e a coleta dura mais. Os critérios, a semente, a lista e o hash da configuração **não mudaram**. O `revarq.v13.toml` traz agora `walk_batch_floor = 100` (lote mínimo do percurso, operacional, fora do hash): mantenha-o. Como a mudança é só de onde a coleta para, **use uma pasta de dados nova**: dados da coleta anterior (que parava na RQ1) não valem como amostra desta.

## 1. Visão geral

1. Existe **uma lista única** de 161.531 repositórios candidatos (TypeScript e Python, 50 estrelas ou mais). Ela já está no repositório.
2. O programa ordena essa lista por um hash fixo (semente 42) e **cada pessoa avalia só a sua fatia** (cerca de 1/7 dos candidatos). Para cada candidato ele aplica os critérios do documento, baixa os pull requests, os reviews e os comentários dos aprovados e grava tudo num banco SQLite local.
3. Quando todos terminam, o Marcos junta os 7 bancos, o programa corta no **prefixo global** (os primeiros 1.000 aprovados da ordem global), calcula as métricas e exporta os resultados.

Ninguém decide quais repositórios coletar: isso é automático e igual para todos.

## 2. Quem é quem

| Integrante | Conta no GitHub | Código (`member`) | Papel extra |
|---|---|---|---|
| Marcos | `marcosffp` | `P1` | **Consolida** no fim (seção 6) e recebe os arquivos dos outros |
| Guilherme | `GuilhermeVieira05` | `P2` | |
| Gabriela | `gabialvarenga` | `P3` | |
| Carlos | `CarlosJFigueiredo` | `P4` | |
| Bernardo | `alvimdev` | `P5` | |
| Rafael | `RafaelMouraG` | `P6` | |
| Mateus | `mateusdsoc` | `P7` | |

O código `Pn` é o que vai no `revarq.toml` e no nome do seu arquivo de dados (`revarq_P3.sqlite`). **Cada pessoa usa só o seu código.** A Joana não participa da coleta.

## 3. Como o trabalho é dividido (a "faixa" de cada um)

- A divisão é **automática e por hash**, não por faixa de estrelas nem por linguagem: cada repositório vai para a pessoa cujo número é `SHA-256(sal | nome do repositório) mod 7`. Cada um recebe cerca de **14,3% da lista** (~23.000 candidatos, misturando TypeScript e Python e todos os tamanhos).
- Dividir por faixa de estrelas, por linguagem ou por ordem alfabética **não** seria equivalente: quem pegasse as faixas mais ativas teria mais trabalho e a amostra deixaria de ser um sorteio simples.
- A **meta global** é 1.000 aprovados. Como cada máquina anda num ritmo, cada pessoa avalia até **179 aprovados** (1.000 ÷ 7 × 1,25 de folga, arredondado). O estudo usa só os 1.000 primeiros da ordem global, então no fim cada pessoa contribui com **cerca de 143** (o resto é a folga e é descartado na consolidação; isso é esperado).
- A coleta de cada pessoa termina sozinha ao chegar nos 179 aprovados.

## 4. Antes de começar

### Calendário (horário de Brasília)

| Quando | O que |
|---|---|
| **hoje** (assim que fizer os passos 1 a 7) | **Pode começar a coleta** (passo 8), em qualquer dia: hoje, amanhã, segunda... |
| **sex 23/10 às 21:00** | Corte de observação (2026-10-24 00:00 UTC): daqui para a frente o complemento (passo 9) pode rodar |
| **a partir do corte** | Cada um roda o **complemento** (passo 9), depois a medição (passo 10) |
| **sex 06/11** | Fim da coleta: passe final e fecha o prefixo resolvido |
| sex 13/11 | Fechamento: métricas e análise (Marcos) |

### Começar antes do corte: como isso fica correto

O estudo é medido **como estava no corte** (2026-10-24 00:00 UTC): só entram PRs integrados até lá. A coleta pode começar antes porque o programa trata o que foi buscado antes do corte como **provisório**: toda resposta e toda evidência que cobre a janela do estudo e foi obtida antes do corte "vence" quando o corte passa. Depois dele, o **complemento** (`scripts/complementar.sh`, passo 9) refaz a avaliação de todos os candidatos e busca de novo **só o que venceu** (a contagem de PRs, os últimos trechos da coleta de PRs, a medição de estrutura); as janelas de tempo que já tinham terminado, os PRs já integrados e os metadados vêm do cache e não gastam cota. As decisões são refeitas com os dados do corte, então um repositório recusado por pouco antes pode passar, e o prefixo global é recalculado.

- **O complemento é obrigatório.** O `fechar.sh` (Marcos) **recusa** o arquivo de quem não o rodou, dizendo quem foi.
- `medir.sh`, `fechar.sh` e `complementar.sh` **só rodam depois do corte**, porque dependem do snapshot do corte.
- O que ainda não foi medido em escala: o tempo do complemento. Ele refaz a medição de estrutura dos candidatos que chegaram a essa etapa (trabalho local, sem API), e isso pode levar horas por máquina.

### O que cada máquina precisa

- macOS ou Linux (os scripts são `bash`; no Windows, use WSL2).
- **4 núcleos ou mais** e **disco livre de 40 GB ou mais** (o Preflight exige 20 GB no mínimo; os clones dos repositórios ficam no disco).
- Internet estável; a máquina **não pode dormir** durante a coleta (o script já usa `caffeinate` no macOS), e o notebook deve ficar na tomada.
- `git`, Python 3.12, [`uv`](https://docs.astral.sh/uv/) e **Node.js 22** (`node -v` deve mostrar `v22.x`).

### Conta e token do GitHub

- Use **a sua conta pessoal** (e, se já tiver, outras suas). **Não crie contas novas só para ganhar cota** e não use a conta de outra pessoa: isso pode violar os termos do GitHub e a conta pode ser suspensa no meio da coleta.
- Crie um token em *GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens*: acesso **somente leitura a repositórios públicos**, **sem permissões extras**, validade até pelo menos **20/11**.
- O token **nunca** vai em arquivo do repositório, em mensagem de commit, em chat, em print nem em log. Só na variável de ambiente (passo 4). O programa só faz leituras.
- Mais de um token da **mesma** conta não aumenta a cota; só contas diferentes (de pessoas diferentes ou suas) contam.

## 5. Passo a passo para cada integrante

Troque `Pn` pelo seu código da seção 2. Todos os comandos são rodados na pasta `Codigo/`, exceto onde dito.

**1. Código na versão combinada.** O Marcos avisa o nome da tag (ex.: `coleta-v1.3.3`). Todos usam **exatamente** o mesmo commit:
```bash
git fetch --all --tags
git checkout coleta-v1.3.3          # a tag que o Marcos informar
git status --short                   # tem de ficar vazio (árvore limpa)
cd Codigo && uv sync --extra dev
node -v                              # v22.x
```

**2. Pastas de dados fora do repositório.** Crie uma pasta **fora** do repositório (para não sujar a árvore git), por exemplo `~/revarq_dados`:
```bash
mkdir -p ~/revarq_dados
```

**3. Configuração.** Copie o arquivo congelado e edite **só** as linhas abaixo no `revarq.toml` (ele é ignorado pelo git):
```bash
cp revarq.v13.toml revarq.toml
```
- em `[run]`: `member = "Pn"`, `data_dir = "/caminho/absoluto/para/revarq_dados"` e `jobs = 0`;
- em `[preflight]`, **descomente** e ajuste: `smoke_repo = "itsthejoker__spiderweb"` e `accounts_registry = "/caminho/absoluto/para/revarq_dados/contas.csv"`.

**Não altere mais nada.** Qualquer mudança em seleção, critérios, estudo, análise, bots ou `members` muda o hash e o Preflight recusa. Para conferir: o Preflight imprime `configuration: sha256 ... (matches the frozen hash)`.

**4. Tokens, só no ambiente.** No terminal em que for rodar (em `bash`):
```bash
export GITHUB_TOKENS="token_da_conta_1,token_da_conta_2"   # um ou mais, de contas diferentes
```
Não coloque isso em arquivo. Se fechar o terminal, exporte de novo.

**5. Registre a sua conta (só no seu computador).** O Preflight confere que a mesma conta não aparece em dois integrantes. Como cada um usa a própria conta, o arquivo é **local e de cada um**; ninguém precisa mandar nada a ninguém. Crie o arquivo só com o cabeçalho:
```bash
printf 'integrante,account_id\n' > ~/revarq_dados/contas.csv
```
No passo 7, o Preflight vai recusar e **mostrar as linhas exatas** a acrescentar (por exemplo `P3,123456789`). Cole essas linhas no `contas.csv` e rode o Preflight de novo. Se as suas contas forem de outra pessoa do grupo, ele avisa de "conta repetida": não use essa conta e fale com o Marcos.

**6. Lista oficial de candidatos.**
```bash
python3 scripts/lista_r1.py install ~/revarq_dados
python3 scripts/lista_r1.py check   ~/revarq_dados      # deve dizer "is the official list (3a3ac6ed5d34)"
```
Não monte a lista por conta própria: as posições mudariam e o prefixo global não fecharia. O `coletar.sh` recusa rodar sem ela.

**7. Preflight (verificação antes de coletar).**
```bash
uv run revarq-preflight --config revarq.toml
```
Tem de terminar com `preflight passed`. Na primeira vez ele deve falhar só por `accounts: account(s) not in the registry`: cole as linhas que ele mostra (passo 5) e rode de novo. Para qualquer outra falha a mensagem diz o que está errado (árvore suja, Node errado, disco etc.); resolva e rode de novo. O Preflight **não grava nada** nos dados.

**8. Coleta (pode começar já).** Rode e deixe:
```bash
scripts/coletar.sh revarq.toml
```
- Roda o Preflight, depois `revarq-select-repos`, e **recomeça sozinho** se cair (rede, falha de uma unidade). Código de saída 2 (configuração, trava, Preflight) ou 3 (defeito repetido) ele não repete: leia a mensagem.
- Pode interromper com Ctrl+C e rodar o mesmo comando depois: **retoma de onde parou** sem repetir requisição nem linha.
- Acompanhe, em outro terminal, sem usar a rede: `uv run revarq-monitor --config revarq.toml --hours-left 300` (ajuste as horas que faltam até 06/11). Mostra candidatos processados, aprovados, projeção de término e espera por limite de taxa.
- Termina com `collection finished (exit 0)` ao chegar nos seus 179 aprovados (ou na lista esgotada). **Antes do corte, esses aprovados são provisórios** (veja "Começar antes do corte").
- Antes do corte o script avisa `early collection: the cutoff is ...`; é só um aviso.
- Log: `~/revarq_dados/logs/coletar.log`.

**9. Complemento (depois do corte, 23/10 às 21:00 em Brasília).** Refaz com os dados do corte o que foi coletado antes dele:
```bash
scripts/complementar.sh revarq.toml
```
Roda `revarq-select-repos --force`, retoma sozinho se cair, e termina com `complement completed`. Se você começou a coleta **depois** do corte, ele não tem o que buscar de novo e termina rápido; rode mesmo assim. O script recusa antes do corte. Log: `~/revarq_dados/logs/complementar.log`.

**10. Medição de estrutura (depois do complemento).**
```bash
scripts/medir.sh revarq.toml
```
Faz os 15 snapshots, os módulos e as arestas de cada repositório aprovado. Termina com `measurement completed`. Também é retomável.

**11. Entrega.** Mande ao Marcos **somente** o arquivo `~/revarq_dados/revarq_Pn.sqlite` (com o `sha256`: `shasum -a 256 revarq_Pn.sqlite`). **Não envie** tokens, a pasta `work/`, a pasta `brutos/` nem o `revarq.toml`. Se tiver mais de um arquivo `revarq_*.sqlite` na pasta, o seu é o `revarq_Pn.sqlite`.

## 6. O que o Marcos faz a mais

1. **Antes** (até 22/10): cria e publica a tag da versão depois do commit e avisa o nome.
2. **No fim**: reúne os sete `revarq_Pn.sqlite` numa pasta nova, junto com a lista oficial (`python3 scripts/lista_r1.py install <pasta>`), e roda, em `Codigo/` com um `revarq.toml` cujo `data_dir` seja essa pasta e `member = "P1"`:
```bash
uv run revarq-check-prefix --config revarq.toml     # todos têm de cobrir o prefixo global
scripts/fechar.sh revarq.toml                       # consolida, calcula as métricas, analisa e exporta
```
3. Se o `check-prefix` disser que alguém "stopped at position X, before K", **essa pessoa** (depois do próprio complemento) continua a coleta: aumenta `partition_margin` no **seu** `revarq.toml` (aceita de 0 a 1; por exemplo `0.6`, ou `1.0` para dobrar a meta própria; essa chave **não entra no hash**) e roda `scripts/coletar.sh` de novo (sem `--only`); depois manda o `revarq_Pn.sqlite` atualizado. O mesmo vale se o `fechar.sh` recusar com `approved repositories of the global prefix have no roster row`: o roster de cada pessoa só é gravado quando o percurso termina, e só até a meta própria.
4. O resultado fica em `<pasta>/exportacao/`, `<pasta>/analise/` e `<pasta>/graficos/`. O `fechar.sh` corta no prefixo global: só entram os 1.000 primeiros aprovados da ordem global.

## 7. Primeiro dia: o que observar

- Nas primeiras horas o `revarq-monitor` mostra a **taxa de aprovação real** e a projeção de término. O documento (4.4) prevê de 22 a 609 horas de coleta conforme as contas e a produtividade; o prazo útil é de 306 horas. **Se a projeção passar do prazo, avise o grupo**: não mude nenhum parâmetro por conta própria.
- Cada repositório grande (milhares de PRs) pode demorar dezenas de minutos. É normal.
- A máquina de ninguém pode ficar parada por falta de disco: confira `df -h` de vez em quando.

## 8. Se algo der errado

| Sintoma | O que fazer |
|---|---|
| `coletar.sh` diz que a lista oficial falta ou é diferente | `python3 scripts/lista_r1.py install <data_dir>` (se já existir uma lista diferente, apague a pasta de dados **só se ainda não coletou nada**; senão, fale com o Marcos) |
| `medir.sh`/`fechar.sh`/`complementar.sh` dizem `has not passed yet` | Ainda é antes do corte (23/10 21:00 em Brasília). Só a coleta (passo 8) roda antes dele. |
| Preflight: `configuration ... does not match the frozen hash` | Você mudou algo além das linhas permitidas. Refaça `cp revarq.v13.toml revarq.toml` e repita a seção 5, passo 3 |
| Preflight: `git tree is not clean` | `git status` e desfaça o que mudou nos arquivos do repositório (a pasta de dados deve ficar fora dele) |
| Preflight: `account(s) not in the registry` | Cole no seu `contas.csv` as linhas que ele mostra (passo 5) |
| Preflight: conta repetida entre integrantes | A conta já é de outra pessoa do grupo: use só a sua e avise o Marcos |
| `exit 3: fail-fast abort` | O mesmo defeito técnico se repetiu. **Pare**, guarde `logs/coletar.log` e avise o grupo |
| Queda de rede ou do computador | Rode de novo o mesmo script (`coletar.sh`, `complementar.sh` ou `medir.sh`). Nada se perde |
| `fechar.sh`: `evidence collected before the cutoff is still in the study set` | Quem aparece na mensagem precisa rodar `scripts/complementar.sh` (passo 9) e mandar o `revarq_Pn.sqlite` novo |
| Limite de taxa (HTTP 403/429) | O programa espera e continua sozinho. Não force |
| Dois terminais na mesma pasta de dados | A segunda instância é recusada (trava). Use uma só |

Nunca apague a pasta de dados no meio da coleta, nunca mexa nos arquivos `.sqlite` à mão e nunca rode duas coletas na mesma pasta.

## 9. Para o assistente de IA (Claude Code ou outro) que ajudar um integrante

Você está ajudando uma pessoa a rodar a coleta oficial deste estudo. Regras:

1. **Leia este arquivo inteiro e `Codigo/docs/mudancas_da_coleta.md` antes de agir**, e siga só o que está aqui. Em caso de dúvida, **pergunte à pessoa**; não decida sozinho.
2. **Nunca altere critérios, limiares, janelas, pesos, a lista de integrantes, a semente ou qualquer parâmetro científico**, nem o código em `src/`, para "fazer passar" um Preflight, um teste ou a aprovação de repositórios. Só as linhas permitidas da seção 5, passo 3, podem mudar no `revarq.toml`.
3. **Nunca imprima, grave, comite nem repita um token** ou um cabeçalho de autorização. Tokens só existem na variável `GITHUB_TOKENS` do terminal da pessoa. Se um token aparecer no chat, avise a pessoa para revogá-lo.
4. **Não faça commit, push nem alteração remota.** A árvore git deve ficar limpa; dados e configuração ficam fora do repositório.
5. **Não apague** a pasta de dados, bancos, `brutos/` nem logs. Não edite os `.sqlite`. Não rode duas coletas na mesma pasta.
6. **Não monte a lista de candidatos** nem use `REVARQ_BUILD_LIST`, `REVARQ_ALLOW_EARLY`, `REVARQ_ALLOW_UNFROZEN` ou `REVARQ_SKIP_PREFLIGHT`: são só para testes.
7. **Não provoque** esgotamento de cota nem erros reais de propósito.
8. Rode os comandos **na ordem da seção 5** e, depois de cada passo, **confira o resultado** (mensagem esperada) antes de seguir; mostre à pessoa a saída relevante **sem segredos**.
9. A coleta é longa e retomável: se cair, rode de novo o **mesmo** comando. Não "conserte" dados.
10. Para entregar, só o `revarq_Pn.sqlite` da pessoa, com o `sha256`.
11. Se algo não estiver coberto aqui, ou o programa pedir uma decisão metodológica, **pare e peça à pessoa que consulte o Marcos**.

## 10. Checklist rápido (copie e marque)

- [ ] Tag certa (`git status` limpo) e `uv sync --extra dev`; `node -v` = v22
- [ ] `revarq.toml` com só `member`, `data_dir`, `jobs`, `smoke_repo` e `accounts_registry`
- [ ] `GITHUB_TOKENS` exportado (contas minhas, tokens somente leitura)
- [ ] `contas.csv` criado com o cabeçalho e com as linhas que o Preflight mostrou
- [ ] `lista_r1.py install` e `check` ok (`3a3ac6ed5d34`)
- [ ] `revarq-preflight` = `preflight passed`
- [ ] `scripts/coletar.sh` rodando (pode ser desde já) até `collection finished`
- [ ] **depois do corte:** `scripts/complementar.sh` até `complement completed`
- [ ] `scripts/medir.sh` até `measurement completed`
- [ ] `revarq_Pn.sqlite` entregue ao Marcos com o `sha256`
