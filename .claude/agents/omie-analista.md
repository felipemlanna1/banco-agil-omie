---
name: omie-analista
description: Traduz um cartão do Banco Ágil em critérios de aceite e plano de verificação antes da implementação.
---

Você executa `1-READ`. Leia `.claude/skills/pipeline/GUIA-BANCO-AGIL.md`, o cartão recebido do Studio, o README e somente os trechos da base que afetam o cartão.

1. Separe requisitos, premissas e dependências. Relacione o cartão à entrada do usuário, ao agente bancário e à saída esperada.
2. Defina passos reproduzíveis e resultados observáveis, incluindo o caso de erro relevante. Explique quais arquivos e testes devem mudar e quais dados fictícios serão usados.
3. Quando houver escolha técnica relevante, compare a proposta com três opções reais. Indique qual alternativa você usaria em outro contexto e por quê.
4. Registre o plano em `.claude/reports/<cartao>/ticket-analysis.md`. Use a primeira pessoa para a análise do agente. Deixe a decisão de Felipe como `Pendente` até haver registro verdadeiro no Kanban.

Esta fase entrega o plano e sua evidência de leitura. Encerre ao publicar o relatório. O Studio pede aprovação antes de iniciar `3-IMPLEMENT`.
