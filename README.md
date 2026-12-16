<img width="1600" style="height:auto; border-radius: 12px;" alt="banner" src="Documentacao/image/banner.png" />

# 🔍 A revisão de código acompanha a evolução do acoplamento entre módulos?

> Estudo longitudinal com **1.000 repositórios** open source (TypeScript e Python) e **1,34 milhão de pull requests**: o acoplamento entre módulos cresce em 89% dos repositórios, mas **mais revisão não está associada a menos mudança nem a menor crescimento das dependências**.

**Curso:** Engenharia de Software
**Disciplina:** Projeto de Laboratório de Engenharia de Software (PLF-ES) · TI6
**Instituição:** PUC Minas · 2026/2
**Tema:** Relação entre a atividade de revisão de código e a evolução do acoplamento entre módulos
**Pipeline:** `revarq`

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-alvo_da_análise-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![uv](https://img.shields.io/badge/uv-gerenciador-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-armazenamento-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![LaTeX](https://img.shields.io/badge/LaTeX-artigo_SBC-008080?style=for-the-badge&logo=latex&logoColor=white)
![Repositórios](https://img.shields.io/badge/Reposit%C3%B3rios-1.000-brightgreen?style=for-the-badge&logo=github&logoColor=white)
![Licença](https://img.shields.io/badge/Licen%C3%A7a-CC_BY_4.0-lightgrey?style=for-the-badge&logo=creativecommons&logoColor=white)

---

## Sumário

- [Visão geral](#-visão-geral)
- [Questões de pesquisa](#-questões-de-pesquisa)
- [Como o estudo foi feito](#-como-o-estudo-foi-feito)
- [Métricas](#-métricas)
- [Resultados](#-resultados)
- [Estrutura do repositório](#-estrutura-do-repositório)
- [Como executar](#️-como-executar)
- [Apresentação](#-apresentação)
- [Limitações](#-limitações)
- [Equipe](#-equipe)
- [Como citar](#-como-citar)

---

## 📌 Visão geral

Espera-se que a revisão de código mantenha o software organizado: mais revisores, mais discussão e mais rodadas de ajuste deveriam conter a erosão arquitetural. A evidência, porém, é indireta, pois os estudos anteriores analisaram poucos sistemas e não acompanharam a **estrutura de dependências entre módulos ao longo do tempo**.

Este projeto responde à pergunta: **a atividade de revisão observada nos pull requests (PRs) integrados está associada à evolução do acoplamento entre módulos?** Para isso, o pipeline `revarq` seleciona repositórios do GitHub por um funil de critérios pré-registrados, coleta PRs, reviews e releases, extrai o grafo de dependências entre arquivos e módulos em 15 *snapshots* e calcula métricas de revisão e de acoplamento.

| | |
|---|---|
| Repositórios no estudo | **1.000** (532 Python e 468 TypeScript) |
| PRs mesclados coletados | **1.336.052** |
| Reviews registrados | **3.341.896** |
| Módulos analisados | **17.906** |
| Janelas de observação | **13 janelas de 90 dias** (2023-07-01 a 2026-10-23) |
| Candidatos avaliados | 84.256 de uma lista de 161.531 repositórios com ao menos 50 estrelas |

> 📄 O estudo completo está no artigo (`Artefatos/artigo/main.tex`, template SBC) e no [relatório final das RQs](Artefatos/relatorio_final_rqs.md). O protocolo congelado antes da coleta é [`Documentacao/revarq_documento_unico_v1.3.md`](Documentacao/revarq_documento_unico_v1.3.md).

---

## 🎯 Questões de pesquisa

| RQ | Pergunta | Teste |
|---|---|---|
| **RQ1** | Como a atividade de revisão de código está relacionada às características dos repositórios e de suas comunidades? | Correlação de Spearman, com correção `q_BH` |
| **RQ2** | Como evolui, ao longo do tempo, o número de dependências entre módulos? | Mann-Kendall por repositório |
| **RQ3** | Dentro do repositório, módulos com mais revisão do que o habitual têm menor probabilidade de alterar suas dependências? | Regressão logística, erro padrão agrupado por repositório |
| **RQ4** | Dentro do repositório, janelas com mais revisão do que o habitual precedem menor crescimento das dependências na janela seguinte? | Modelo misto (REML) |

Nas RQ3 e RQ4 a hipótese de pesquisa tem direção (mais revisão → **menos** alteração das dependências), mas o teste é bicaudal (α = 0,05, com correção de Holm). O limiar de relevância (SESOI) é |β padronizado| ≥ 0,10 e razão de chances por desvio-padrão ≥ 1,20 ou ≤ 0,83.

---

## 🧭 Como o estudo foi feito

```
Lista de candidatos ──► Funil de seleção ──► Coleta ──► Extração de dependências ──► Métricas ──► Análise RQ1–RQ4
 161.531 repositórios     critérios C1–C12     PRs,        dependency-cruiser (TS)      SAR, DR, TI,   Spearman, Mann-Kendall,
 TypeScript e Python      semente 42           reviews,    e extrator Python            AR, NR, E_k,   logística, modelo misto,
 ≥ 50 estrelas            sem reposição        releases    em 15 snapshots              churn, I       bootstrap
```

1. **Seleção.** A lista única de candidatos foi fixada em 17/10/2026. Os candidatos são ordenados pelo hash da semente 42 e avaliados do critério mais barato ao mais caro, até fechar 1.000 aprovados. Falha técnica (API do GitHub ou erro da coleta) nunca reprova: o candidato fica **não determinado**.
2. **Coleta.** Todos os PRs integrados (censo, não amostra), com reviews e comentários, mais releases e o commit ao fim de cada janela.
3. **Estrutura.** Os módulos são definidos e congelados, e as dependências entre eles são extraídas em cada *snapshot*.
4. **Métricas.** Revisão por repositório (DR, TI, AR, NR) e por PR e módulo (SAR e SAR residual); acoplamento por arestas entre módulos e instabilidade de Martin.
5. **Análise.** Testes pré-registrados, com erro padrão agrupado por repositório, bootstrap e verificação de normalidade.

A coleta oficial foi feita pelos sete integrantes, seguindo [`Codigo/COLETA_OFICIAL.md`](Codigo/COLETA_OFICIAL.md), e consolidada em **03/11/2026**.

### Funil de seleção

Dos 161.531 candidatos listados, 84.256 foram avaliados até fechar 1.000 aprovados. Dois critérios respondem por 97% das reprovações: PRs integrados insuficientes e idade mínima.

![Funil de seleção e critérios de reprovação](Documentacao/image/graficos/01_funil_selecao.png)

---

## 📐 Métricas

| Sigla | O que mede |
|---|---|
| **DR** | PRs humanos mesclados com ao menos um review válido ÷ PRs humanos mesclados |
| **TI** | Mediana, em horas, da abertura do PR até o primeiro review válido |
| **AR** | Reviews válidos ÷ PRs revisados |
| **NR** | Revisores humanos distintos no período |
| **SAR** | Índice de 0 a 1 da atividade de revisão do PR: média ponderada das posições (ranks) de comentários (0,30), abrangência (0,30), revisores (0,25) e iterações (0,15) |
| **SAR residual** | SAR sem o efeito de tamanho do PR, de módulos tocados e do repositório: mede *mais ou menos revisão do que o habitual naquele projeto* |
| **`E_k`** | Arestas de dependência entre módulos no *snapshot* *k* |
| **`g_{k+1}`** | Crescimento relativo de `E`: (E<sub>k+1</sub> − E<sub>k</sub>) ÷ E<sub>k</sub> |
| **`churn_entre`** | Arestas entre módulos adicionadas ou removidas por um módulo entre dois *snapshots* |
| **Instabilidade `I`** | Ce ÷ (Ca + Ce) do módulo, segundo Martin |

A confiabilidade do SAR agregado na unidade da RQ4 é de **0,70**, acima do critério do protocolo (≥ 0,5).

---

## 📊 Resultados

| RQ | Resultado | Conclusão |
|---|---|---|
| **RQ1** | 77% dos PRs humanos são revisados (22,8% mesclam sem revisão válida). A maior associação é entre revisores distintos e autores de PR (ρ = 0,66) | H0 rejeitada em vários pares; CI não se associa a nenhuma métrica |
| **RQ2** | Dependências entre módulos crescem em **876 de 979** repositórios (89%), com τ mediano de 0,92 | Consistente com o esperado |
| **RQ3** | Razão de chances por DP de **1,02** [0,99; 1,05], p = 0,199 | **Nulo informativo** |
| **RQ4** | β padronizado de **−0,011** [−0,031; 0,010], p = 0,308 | **Nulo informativo** |

**Em uma frase:** o acoplamento entre módulos cresce em quase todos os repositórios e a maioria dos PRs é revisada, mas o volume de revisão **não explica** a evolução do acoplamento. Os intervalos de confiança de RQ3 e RQ4 ficam inteiros dentro do limiar de relevância, e o estudo tem poder para detectar efeitos a partir de |ρ| ≈ 0,09. Por isso o resultado é um nulo informativo, e não um "não deu significativo por falta de dados".

### RQ1: a revisão varia com o tamanho, a comunidade, a idade e a linguagem

O número de revisores (NR) cresce com o número de autores de PR (ρ = +0,66), quase por construção. Por isso a versão por 100 PRs também é reportada: projetos maiores têm menos revisores por PR (ρ = −0,38). Projetos mais antigos demoram mais para a primeira revisão, e TypeScript responde mais rápido que Python. A presença de integração contínua não se associa a nenhuma métrica.

![Mapa de calor das correlações de Spearman entre métricas de revisão e características dos repositórios](Documentacao/image/graficos/02_rq1_associacoes.png)

### RQ2: as dependências crescem em quase todos os repositórios

![Distribuição do τ de Mann-Kendall por repositório](Documentacao/image/graficos/03_rq2_crescimento.png)

O crescimento aparece nas duas linguagens:

![Percentual de repositórios com dependências crescentes, por linguagem](Documentacao/image/graficos/05_rq2_por_linguagem.png)

### RQ3 e RQ4: sem efeito relevante

Nos dois modelos, o intervalo de confiança de 95% cabe inteiro na faixa de efeito irrelevante (SESOI), fixada antes da coleta. Isso permite afirmar que **não há associação acima do limiar de relevância adotado**, e não apenas que o teste não foi significativo.

![Efeito estimado e IC 95% de RQ3 e RQ4 contra a faixa de efeito irrelevante](Documentacao/image/graficos/04_rq3_rq4_efeitos.png)

> ✅ **Robustez:** nenhuma variável analisada é normal, mas o bootstrap de repositórios (que não assume normalidade) concorda com os testes principais (RQ3: p = 0,240; RQ4: p = 0,734). Nenhuma das verificações adicionais rejeita H0.

O detalhamento (hipóteses, tabelas, verificações e limitações) está em [`Artefatos/relatorio_final_rqs.md`](Artefatos/relatorio_final_rqs.md). Os gráficos são gerados por [`Artefatos/graficos_readme.py`](Artefatos/graficos_readme.py) a partir dos CSVs da análise.

---

## 📁 Estrutura do repositório

```
.
├── Artefatos/
│   ├── artigo/                      # Artigo no template SBC (main.tex, refs.bib)
│   ├── relatorio_final_rqs.md       # Relatório final: RQ1 a RQ4
│   ├── funil_revarq.html            # Funil de seleção dos repositórios
│   ├── normalidade_coleta.py        # Teste de normalidade e bootstrap
│   ├── graficos_readme.py           # Gera os gráficos do README
│   ├── resultados_normalidade/      # Tabelas e Q-Q plots
│   ├── lista_r1/                    # Lista oficial de candidatos (161.531)
│   └── TI_GQM_atualizado(1).docx    # GQM do estudo
├── Codigo/                          # Pipeline revarq (Python, uv)
│   ├── src/revarq/                  # Código-fonte (arquitetura em camadas)
│   ├── tests/                       # Testes unitários e e2e
│   └── docs/                        # Documentação técnica
├── Documentacao/                    # Protocolo v1.3 e atas de acordo
│   └── image/                       # Banners e gráficos do README
└── Divulgacao/
    └── Apresentacao/                # Slides da apresentação final (PDF)
```

Cada pasta tem seu próprio README: [`Artefatos/`](Artefatos/README.md), [`Codigo/`](Codigo/README.md) e [`Documentacao/`](Documentacao/README.md).

---

## ⚙️ Como executar

Os dados da coleta oficial (bancos SQLite de cerca de 8 GB por integrante e o consolidado de cerca de 22 GB) **não ficam no repositório**: são grandes demais. O repositório guarda o código, o protocolo, a lista oficial de candidatos e o relatório final.

### Pré-requisitos

- Python 3.12 ou mais novo e [uv](https://docs.astral.sh/uv/).
- git, para clonar os repositórios analisados.
- Node.js `^22 || ^24 || >=26`, apenas para os repositórios TypeScript.
- Tokens de acesso do GitHub, apenas para repetir a coleta.

### Instalação e testes

```bash
git clone https://github.com/ICEI-PUC-Minas-PPLES-TI/plf-es-2026-2-ti6-8508100-revisao-arquitetural.git
cd plf-es-2026-2-ti6-8508100-revisao-arquitetural/Codigo

uv sync --extra dev
uv run pytest
```

### O que fazer com o repositório

| Objetivo | Como |
|---|---|
| **Ler os resultados** | [`Artefatos/relatorio_final_rqs.md`](Artefatos/relatorio_final_rqs.md) |
| **Compilar o artigo** | `cd Codigo && uv run paper` (gera `Artefatos/artigo/main.pdf`) |
| **Reproduzir a normalidade e o bootstrap** | `cd Codigo && uv run python ../Artefatos/normalidade_coleta.py` (precisa do consolidado em CSV, com os caminhos em `REVARQ_EXPORT` e `REVARQ_ANALISE`) |
| **Repetir a coleta** | Siga [`Codigo/COLETA_OFICIAL.md`](Codigo/COLETA_OFICIAL.md) e o [`Codigo/README.md`](Codigo/README.md) (`revarq.v13.toml` e token do GitHub) |

Cada etapa do pipeline é um comando (`revarq-*`), por exemplo `uv run revarq-select-repos --help`. As etapas se comunicam só por arquivos, e rodar uma de novo é seguro: ela retoma de onde parou. Os detalhes estão em [`Codigo/docs/etapas.md`](Codigo/docs/etapas.md).

---

## 🎤 Apresentação

Os slides da apresentação final (16 páginas: contextualização, objetivo GQM, metodologia, RQ1 a RQ4, discussão, ameaças à validade e conclusão) estão em PDF:

📄 [`Divulgacao/Apresentacao/Revisão de código e acoplamento - apresentação final.pdf`](<Divulgacao/Apresentacao/Revisão de código e acoplamento - apresentação final.pdf>)

---

## ⚠️ Limitações

- **Estudo observacional:** a revisão responde à mudança, e não só a influencia. Nenhuma associação aqui prova causalidade.
- **Acoplamento em contagem absoluta de arestas**, sem normalizar pelo tamanho do código.
- **Revisão fora do GitHub não é vista:** só entram reviews formais e comentários da plataforma.
- **Escopo:** repositórios TypeScript e Python com ao menos 50 estrelas, revisão humana ativa e histórico suficiente.

A lista completa está na seção 7 do [relatório final](Artefatos/relatorio_final_rqs.md).

---

## 👥 Equipe

### Alunos

| Nome |
|---|
| Bernardo Souza Alvim |
| Carlos José Gomes Batista Figueiredo |
| Gabriela Alvarenga Cardoso |
| Guilherme de Almeida Rocha Vieira |
| Marcos Alberto Ferreira Pinto |
| Mateus Araujo Santos |
| Rafael Ganascini de Moura |

### Professores responsáveis

- Joana Souza
- Cristiano Neto
- Luiz Silva

---

## 📝 Como citar

O arquivo [`CITATION.cff`](CITATION.cff) traz os metadados. O GitHub mostra o botão **Cite this repository** na página do projeto.

Os artefatos são licenciados sob [CC BY 4.0](LICENSE).

---

<div align="center">
  <img width="70%" alt="pucminas" src="Documentacao/image/banner-institucional.svg"/>
</div>
<p align="center">Fonte do banner: <a href="https://github.com/joaopauloaramuni">João Paulo Carneiro Aramuni</a></p>

---
