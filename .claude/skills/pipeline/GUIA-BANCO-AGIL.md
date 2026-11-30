# Protocolo dos agentes do Banco Ágil

Leia o [contrato de engenharia](CONTRATO-DO-PROJETO.md) e a [matriz de aceite](ACEITE-OMIE.md) antes de executar qualquer fase. Eles valem para os quatro papéis e definem a evidência e a condição de saída de cada um.

Siga também o [protocolo de vídeo por critério](EVIDENCIA-POR-CRITERIO.md). Análise, QA e revisão usam os mesmos IDs aprovados no cartão.

## Caminho de um cartão

| Fase | Perfil | Entrada | Relatório |
| --- | --- | --- | --- |
| `1-READ` | `omie-analista` | Descrição e critérios do cartão, README, arquivos relevantes | `ticket-analysis.md` |
| `3-IMPLEMENT` | `omie-implementador` | Análise e escopo liberado no Studio | `implementation-report.md` |
| `6-E2E` | `omie-qa` | Critérios e comportamento implementado no checkout da tarefa | `e2e-report.md` |
| `7-REVIEW` | `omie-revisor` | Relatórios, diff, testes e gravação | `review-report.md` |

Os relatórios ficam em `.claude/reports/<cartao>/`, com os nomes exatos da tabela. Publique somente o relatório da fase em execução e somente após verificá-lo. O observador de arquivos do Studio usa esses nomes para detectar as transições.

O Studio pode regenerar o `SKILL.md` a partir do Kanban. O contrato deste guia complementa as fases geradas. Carregue também o arquivo do perfil da fase atual quando o executor não tiver suporte ao mecanismo de subagentes.

Em execução por fase, `requiresApproval` na fase de destino pede autorização **antes** de executá-la. Com os controles em `3-IMPLEMENT` e `7-REVIEW`, Felipe revisa o plano antes da alteração de código e revisa a evidência antes da revisão final. Uma arquitetura ambígua ou um bloqueio pede uma decisão real registrada no Studio. O agente relata a própria recomendação e identifica qualquer decisão humana por sua origem. Nunca assine, atribua aprovação nem altere o estado do Kanban em nome de Felipe.

## Contrato dos relatórios

Comece com `Overall: PASS`, `Overall: FAIL` ou `Overall: CHANGES REQUESTED`, conforme o observado. Na leitura, `PASS` significa que o plano está pronto para revisão. Nas fases seguintes, significa que as verificações pertinentes foram feitas e passaram. Em `FAIL`, explique a causa e o que ainda pode ser verificado. Um teste sem resultado registrado permanece pendente.

- **Objetivo e escopo.** Informe cartão, fase, papel, ponto de entrada e critério atendido.
- **O que fiz e por quê.** Escreva em português e em primeira pessoa do agente. Explique a entrada, o caminho no código e a saída. Indique caminhos e funções, além de condições que justificariam alterar a abordagem. Para decisões relevantes, compare três alternativas concretas.
- **Arquivos.** No relatório de implementação, use uma tabela de caminhos relativos reais ao checkout, com o caminho entre crases na primeira coluna, ação na segunda e efeito na terceira. Informe `Reusado` para o que já existia. Nunca chame de alteração um arquivo apenas lido.
- **Verificação e evidência.** Informe SHA de `HEAD`, checkout limpo ou com alterações, comando, resultado observado e artefato quando houver. Apresente testes reais e simulações com a identificação correspondente. Use `Tests Passed: N` e `Tests Failed: N` quando houver contagem confirmada. Se uma gravação for requisito, confirme que o arquivo abre e mostra o caso testado.
- **Decisão humana.** Informe autor, origem no Kanban, momento, escolha, motivo comunicado e efeito, somente quando existirem. Registre `Pendente` quando o aceite ainda estiver em aberto.
- **Próximo estado.** Indique aprovação necessária, impedimento ou fase que o Studio poderá executar.

Use somente dados fictícios. Fique dentro do checkout delegado. Operações de escrita ficam restritas aos arquivos necessários à tarefa. Publicação, push, merge, deploy, exclusão de dados, leitura de segredos e autenticação externa pedem execução autorizada fora deste fluxo. Um relatório de revisão é uma recomendação, não uma assinatura de Felipe.

## Piloto OMIE-01

O piloto comprova a integração no código existente. Rode `uv sync --locked`, `uv run --locked pytest -q` e o smoke real pelo ponto de entrada atual:

```bash
printf '%s\n' 'quero consultar meu limite' 'sair' | uv run --locked python -m banco_agil
```

Confira na saída que o pedido de limite permanece na triagem e que `sair` retorna o encerramento. Vincule a gravação ao resultado e ao SHA dessa execução. Identifique o vídeo do piloto como reprodução do stdout real do terminal. Os vídeos que testam a interface da aplicação são produzidos nos cartões `OMIE-28`, `OMIE-29` e `OMIE-30`, depois que os fluxos estiverem disponíveis.
