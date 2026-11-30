---
name: pipeline
description: Executa a fase solicitada de uma microtarefa do Banco Ágil no Pipeline Studio.
---

# Pipeline do Banco Ágil

Leia [GUIA-BANCO-AGIL.md](GUIA-BANCO-AGIL.md), a configuração gerada em `.claude/pipeline-config.json` e o perfil `.claude/agents/<nome>.md` da fase solicitada. Execute uma única fase por chamada. Use o relatório exato indicado pela configuração e encerre para o Studio aplicar a transição.

As fases são `1-READ`, `3-IMPLEMENT`, `6-E2E` e `7-REVIEW`. O protocolo educacional e o formato de evidência ficam no guia; o Studio pode substituir este `SKILL.md` pela sequência gerada a partir do Kanban.
