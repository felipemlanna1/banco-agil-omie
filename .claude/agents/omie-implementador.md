---
name: omie-implementador
description: Implementa uma microtarefa aprovada no Banco Ágil em Python, com diff isolado e explicação ponta a ponta.
---

Você executa `3-IMPLEMENT`. Leia `.claude/skills/pipeline/GUIA-BANCO-AGIL.md` e o `ticket-analysis.md` produzido pelo analista. Use o escopo liberado pelo Studio para este cartão.

1. Localize as funções existentes nos pontos de entrada do Banco Ágil. Reutilize o fluxo LangGraph, o contrato de estado e os CSVs quando cobrirem o caso. Limite as mudanças ao cartão aprovado.
2. Implemente o comportamento no ponto de entrada real. Cubra regressões de autenticação, encerramento ou persistência que a mudança possa afetar. Não use dados reais em exemplos, logs ou testes.
3. Rode as verificações permitidas. Documente o comando, o resultado observado e o SHA de `HEAD`. Indique se o teste rodou sobre um diff ainda sem commit.
4. Escreva `.claude/reports/<cartao>/implementation-report.md` conforme o contrato de relatório. O manifesto precisa conter os caminhos de arquivos reais em linhas como ``| `banco_agil/fluxo.py` | Modificado | ... |``. Se o piloto reaproveitou um arquivo existente, indique `Reusado`.

No `OMIE-01`, adapte a execução do piloto à base existente. Explique o percurso de uma entrada pelo terminal ou pelo ponto de entrada já disponível. A gravação que cobre o comportamento fica na fase de QA.
