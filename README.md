# Revisão de código × acoplamento entre módulos

Estudo sobre a relação entre a atividade de revisão de código em pull requests e a evolução do acoplamento entre módulos, em repositórios open source de TypeScript e Python. O projeto coleta PRs, reviews e o código dos repositórios, extrai as dependências entre arquivos e módulos, calcula métricas de revisão (DR, TI, AR, NR e o índice SAR) e de acoplamento (arestas entre módulos, instabilidade de Martin) e responde às perguntas de pesquisa RQ1 a RQ4.

> **Nota:** o GQM (`Artefatos/TI_GQM_atualizado(1).docx`) foi atualizado em 04/11/2026 para refletir o protocolo v1.3 (`Documentacao/revarq_documento_unico_v1.3.md`, seção 6.1) e o relatório final: RQ1 a RQ4 com hipóteses, métricas e testes da coleta oficial.

Os resultados da coleta oficial (1.000 repositórios, consolidação de 03/11/2026) estão em [`Artefatos/relatorio_final_rqs.md`](Artefatos/relatorio_final_rqs.md): o acoplamento entre módulos cresce em quase todos os repositórios e não se detecta associação entre mais revisão e menor mudança ou menor crescimento das dependências.

## Alunos integrantes da equipe

* Bernardo Alvim
* Carlos Figueiredo
* Gabriela Alvarenga
* Guilherme Vieira
* Marcos Alberto
* Mateus Araujo
* Rafael Moura

## Professores responsáveis

* [Nome completo do professor 1]
* [Nome completo do professor 2]

## Estrutura do repositório

* [`Artefatos/`](Artefatos/README.md): relatório final das RQs, teste de normalidade, lista oficial de candidatos e GQM.
* [`Codigo/`](Codigo/README.md): pipeline `revarq` (Python), com testes e documentação técnica.
* [`Documentacao/`](Documentacao/README.md): protocolo do estudo (`revarq_documento_unico_v1.3.md`) e atas de acordo.
* `Divulgacao/`: material de divulgação.

## Coleta oficial (documento v1.3)

A coleta oficial foi feita pelos sete integrantes, seguindo [`Codigo/COLETA_OFICIAL.md`](Codigo/COLETA_OFICIAL.md), a partir da lista única de candidatos em [`Artefatos/lista_r1/`](Artefatos/lista_r1/LEIA-ME.md) (161.531 repositórios), e foi consolidada em 03/11/2026 com 1.000 repositórios. O protocolo completo (RQs, hipóteses, métricas, janelas e critérios) está em [`Documentacao/revarq_documento_unico_v1.3.md`](Documentacao/revarq_documento_unico_v1.3.md).

## Instruções de utilização

Os dados da coleta oficial (bancos SQLite de cerca de 8 GB por integrante e o consolidado de cerca de 22 GB) **não ficam no repositório**: são grandes demais. O repositório guarda o código, o protocolo, a lista oficial de candidatos e o relatório final.

- **Ler os resultados:** [`Artefatos/relatorio_final_rqs.md`](Artefatos/relatorio_final_rqs.md).
- **Reproduzir o teste de normalidade e as alternativas sem normalidade** (precisa do consolidado exportado em CSV, com os caminhos em `REVARQ_EXPORT` e `REVARQ_ANALISE`), dentro de `Codigo/`:

```bash
uv sync --extra dev
uv run python ../Artefatos/normalidade_coleta.py
```

- **Repetir a coleta:** siga [`Codigo/COLETA_OFICIAL.md`](Codigo/COLETA_OFICIAL.md) e o passo a passo de [`Codigo/README.md`](Codigo/README.md) (Python 3.12, [uv](https://docs.astral.sh/uv/), `revarq.v13.toml` e token do GitHub).
