# Revisão de código × acoplamento entre módulos

Estudo piloto sobre a relação entre a atividade de revisão de código em pull requests e a evolução do acoplamento entre módulos, em repositórios open source de TypeScript e Python. O projeto coleta releases e PRs do GitHub, extrai as dependências entre arquivos, calcula métricas de revisão (SAR) e de instabilidade (ASI, ΔI) e responde às perguntas de pesquisa RQ1 a RQ4.

> **Atenção:** as RQs abaixo (GQM) são as do piloto. A coleta nova segue as RQs e hipóteses de `revarq_documento_unico_v1.3.md` (seção 6.1, com a correspondência entre as duas versões); a nova versão do GQM está pendente (H-10).

No piloto (46 repositórios, 920 PRs), só a hipótese H1 foi sustentada: a atividade de revisão é concentrada em poucos PRs. Não houve relação detectável entre revisão e variação de acoplamento. As respostas completas estão em [`Artefatos/respostas_rqs.md`](Artefatos/respostas_rqs.md).

## Alunos integrantes da equipe

* [Nome completo do aluno 1]
* [Nome completo do aluno 2]
* [Nome completo do aluno 3]
* [Nome completo do aluno 4]

## Professores responsáveis

* [Nome completo do professor 1]
* [Nome completo do professor 2]

## Estrutura do repositório

* [`Artefatos/`](Artefatos/README.md): GQM, plano do piloto e respostas às RQs.
* [`Codigo/`](Codigo/README.md): pipeline `revarq` (Python), com testes e documentação técnica.
* `dados/`: dados coletados (`dados/`), métricas (`metricas/`), tabelas de análise (`analise/`), gráficos (`graficos/`) e logs (`logs/`).
* [`Documentacao/`](Documentacao/README.md) e `Divulgacao/`: documentação e material de divulgação.

## Coleta oficial (documento v1.3)

Quem vai minerar (ou o assistente de IA que ajudar) começa por **[`Codigo/COLETA_OFICIAL.md`](Codigo/COLETA_OFICIAL.md)**: o que cada um dos sete integrantes faz, em que ordem, com os comandos exatos, o calendário e as regras. A lista única de candidatos que todos usam está em [`Artefatos/lista_r1/`](Artefatos/lista_r1/LEIA-ME.md). A coleta só começa depois do corte de observação (23/10 às 21:00 em Brasília) e só com a lista oficial.

## Instruções de utilização

Os dados e os resultados do piloto já estão no repositório. Para recalcular as métricas e as análises (não precisa de rede nem de token do GitHub), com Python 3.12 e [uv](https://docs.astral.sh/uv/), dentro de `Codigo/`:

```bash
uv sync --extra dev
cp revarq.example.toml revarq.toml
uv run revarq-compute-metrics --config revarq.toml
uv run revarq-analyze --config revarq.toml
```

As tabelas são gravadas em `dados/metricas/` e `dados/analise/`, e os gráficos em `dados/graficos/`.

Os arquivos de arestas de dependência (`arestas_*.csv`) são grandes demais para o GitHub e ficam no Dropbox. Eles só são necessários para refazer as etapas de extração, validação e consolidação. O link e o passo a passo estão na seção "Dados" de [`Codigo/README.md`](Codigo/README.md). A coleta completa, com todas as etapas e configurações, está descrita nesse mesmo arquivo.
