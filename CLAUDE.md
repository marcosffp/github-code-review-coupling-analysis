# CLAUDE.md

Projeto da disciplina de Projeto de Laboratório de Engenharia de Software (PUC Minas): estudo longitudinal com 1.000 repositórios TypeScript e Python sobre a relação entre a atividade de revisão de código e a evolução do acoplamento entre módulos. O pipeline de coleta e análise chama-se `revarq`.

## Estrutura

- `Codigo/`: pipeline `revarq` (Python, `uv`). Documentação em `Codigo/docs/`.
- `Artefatos/artigo/`: artigo no template SBC (`main.tex`, `refs.bib`). Detalhes em `Codigo/docs/artigo.md`.
- `Artefatos/`: relatório final das RQs (`relatorio_final_rqs.md`), funil de seleção (`funil_revarq.html`) e resultados de normalidade.
- `Documentacao/`: protocolo e atas.

## Compilar o artigo

```bash
cd Codigo && uv run paper          # gera Artefatos/artigo/main.pdf
cd Codigo && uv run paper --check  # só confere o TinyTeX
```

Os PDFs e arquivos auxiliares são ignorados pelo git.

## Regras do artigo

- Limite da disciplina: 15 páginas de texto, sem contar as referências.
- Os números vêm de `Artefatos/relatorio_final_rqs.md`, `Artefatos/funil_revarq.html` e `Artefatos/resultados_normalidade/`. Não invente nem arredonde diferente: se o conjunto mudar, atualize tudo.
- Terceira pessoa em todo o texto; primeira pessoa só na conclusão.
- Expandir cada acrônimo na primeira ocorrência (exceto os de uso geral, como IA e SHA-256).
- Figuras são desenhadas em TikZ no próprio `main.tex`. Legendas curtas, explicação no texto antes da figura, crédito com `\fonte`.
- Não repetir no texto números que a tabela ou a figura já mostram. Tabelas extensas vão para apêndice.
- Falha técnica (API do GitHub ou erro da coleta) nunca reprova: o candidato fica NAO_DETERMINADO ("não determinado" no texto). INDETERMINADO é outro estado (critério não medido, ex.: A2), escrito "pendente" no texto para não confundir com "não determinado"; não se aplica aos 68 do funil. Os dois estados são definidos na Seção 3.2 do artigo.

## Autoria, fonte e créditos

- Todo artefato gerado durante a realização do trabalho (figuras, tabelas, textos, scripts, dados derivados) tem como donos os autores do artigo, listados no bloco `\author` de `Artefatos/artigo/main.tex`.
- Crédito de figuras e tabelas com `\fonte`: o padrão é "elaborada pelos autores"; para dados coletados na pesquisa, `\fonte[dados da pesquisa]`.
- Material de terceiros (dados, imagens, trechos) cita a origem e a data de acesso, e a referência entra em `refs.bib`.
- O uso de assistentes de IA na produção não transfere a autoria: os autores respondem pelo conteúdo. Se o professor ou o evento pedir declaração do uso, ela vai nos agradecimentos ou na seção indicada por eles.

## Commits e PRs

- Mensagens no formato `tipo(escopo): descrição` em português (ex.: `fix(artigo): ...`, `feat(refs): ...`).
- Trabalho em branch, PR para `master`; não commitar direto na `master`.

## Skills

- `escolha-de-graficos` (em `.claude/skills/`): decide o tipo de gráfico para qualquer análise de dados. Use ao criar ou revisar figuras do artigo.
