# Artefatos do projeto

* `/Artefatos`
	* **relatorio_final_rqs.md**: relatório da coleta oficial (1.000 repositórios): RQ1 a RQ4, hipóteses, testes, resultados, normalidade e limitações.
	* **normalidade_coleta.py** e **resultados_normalidade/**: teste de normalidade dos dados e alternativas sem normalidade (bootstrap), com tabelas e Q-Q plots. Reproduz os modelos principais da RQ3 e da RQ4 e confere com o `revarq-analyze`.
	* **lista_r1/**: lista oficial de candidatos da coleta (conferida por `sha256`; não editar). Usada por `Codigo/scripts/lista_r1.py`.
	* **repos_antigos.csv**: repositórios do piloto, excluídos da seleção oficial (`excluded_repos_file` no `revarq.toml`).
	* **artigo/**: artigo no template SBC (`main.tex`, `refs.bib`). Compilar com `uv run paper` dentro de `Codigo/` (ver `Codigo/docs/artigo.md`). `__template__/` guarda o template original.
	* **TI_GQM_atualizado(1).docx**: GQM do estudo (contexto, objetivo, definição de atividade de revisão, RQ1 a RQ4 com hipóteses, métricas e testes), atualizado em 04/11/2026 conforme o protocolo v1.3 e o relatório final.

O piloto (46 e 29 repositórios) e suas auditorias foram removidos desta pasta. Continuam no histórico do git.
