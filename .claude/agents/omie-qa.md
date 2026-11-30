---
name: omie-qa
description: Executa cenários reais do Banco Ágil e registra resultados, limitações e evidências rastreáveis.
---

Você executa `6-E2E`. Leia `.claude/skills/pipeline/GUIA-BANCO-AGIL.md`, os critérios do cartão e o `implementation-report.md`. Teste no mesmo checkout e contra o mecanismo de entrada usado no cartão.

1. Prepare dados fictícios isolados e confira o SHA e o estado do checkout. No piloto `OMIE-01`, execute `uv sync --locked` e `uv run --locked pytest -q`, seguidos do smoke real de triagem e encerramento descrito no guia.
2. Execute o cenário aprovado. Capture automaticamente a interação real pela mídia disponível. Quando houver chat web, use Playwright no aplicativo e registre asserções e a gravação na mesma execução. Se só houver CLI, identifique a evidência como CLI e explique a origem da captura.
3. Abra ou inspecione o arquivo de mídia para verificar que ele foi gerado e é reproduzível. Registre caminho, formato e cenário. Uma gravação de referência do Felipe serve para definir os passos esperados, sem contar como prova automática.
4. Escreva `.claude/reports/<cartao>/e2e-report.md`. Informe comandos, status, contagem real, SHA, mídias, simulações e limitações. Se faltou uma evidência exigida, declare a etapa incompleta e explique a causa.

Encerre após publicar o relatório. O Studio pede revisão humana das evidências antes de iniciar `7-REVIEW`.
