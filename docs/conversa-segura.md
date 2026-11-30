# Conversa, interface e segurança

O Banco Ágil simula atendimento com dados fictícios. A interface Streamlit recebe a mensagem, o LangGraph escolhe a etapa e as ferramentas Python cuidam das regras, dos CSVs e da cotação.

## Fronteiras

| Fronteira | Como a aplicação mantém o controle | Onde conferir |
| --- | --- | --- |
| Pessoa → navegador | A interface identifica o assistente virtual, indica a etapa atual e oferece atalhos quando a sessão autenticada está livre para escolher um assunto. | `app.py`, `escolher_atalho` e `main` |
| Mensagem → histórico | As mensagens do usuário são exibidas como texto literal. A aplicação mascara os campos de identificação e respostas sensíveis antes de guardar o histórico visual. | `app.py`, `texto_para_historico` e `exibir_mensagem` |
| Mensagem → agente | A etapa determina o tipo de resposta esperado. Um pedido ambíguo pode gerar uma pergunta antes de encaminhar. A saída tem prioridade sobre a próxima ferramenta. | `banco_agil/fluxo.py`, `rotear_turno` |
| Agente → dados | A identidade da sessão vem da validação do par CPF e nascimento. Essa identidade segue junto das operações de crédito. Valores passam por parsing com `Decimal` e gravação em CSV. | `banco_agil/negocio.py`, `BancoCsv` e `ler_dinheiro` |
| Agente → rede | A consulta de câmbio usa um par de moedas. A classificação opcional trabalha com escopo restrito e produz uma intenção tipada que o grafo valida antes de qualquer ação. | `banco_agil/integracoes.py` |

## Decisões de implementação

- **Sugestões por etapa.** Escolhi deixar os atalhos disponíveis na escolha de assunto e processá-los pelo mesmo ponto de entrada do chat. Uma interface totalmente livre daria menos orientação a quem chegou agora. Um menu fixo em todas as fases competiria com perguntas de identificação, consentimento e dados financeiros. Os atalhos preparam uma operação como a conversa faria. Para os fluxos sensíveis, a pessoa ainda informa os dados solicitados.
- **Histórico em texto literal.** Escolhi preservar a mensagem em texto com mascaramento na fronteira visual. Renderizar Markdown do usuário acrescentaria formatação e transformaria entradas em elementos ativos da interface. Suprimir todas as mensagens reduziria o contexto para revisar o atendimento. A interface registra o mínimo legível para acompanhar o turno.
- **Intenção e regra de negócio separadas.** Escolhi reconhecer expressões comuns localmente e manter o contrato tipado para interpretação opcional. Delegar regras de crédito a um modelo tornaria o cálculo e os efeitos mais difíceis de reproduzir. Um formulário por produto seria previsível e reduziria a flexibilidade da conversa. A escolha por estado permite evoluir a linguagem junto dos testes de segurança.
- **Recusa durante a cotação.** Decidi manter a pergunta quando a pessoa recusa uma moeda e voltar às opções quando ela desiste da cotação. Poderia considerar qualquer moeda mencionada uma escolha, o que acionaria o provedor diante de uma recusa. Também poderia voltar sempre ao menu, cobrando outra solicitação de quem quer trocar apenas a moeda. Uma preferência substituta clara permite continuar na mesma conversa. Uma frase ambígua pede nova escolha.

## Como testar

```bash
uv run --locked pytest -q
uv run --locked streamlit run app.py
```

Verifique que os atalhos aparecem após a identificação, deixam a tela durante um pedido de valor e reaparecem quando o assunto volta ao menu. Abra duas sessões de demonstração e observe que cada uma mantém sua identidade. Na sessão local, procure uma frase com e-mail fictício no histórico e confira o marcador. Para testar mudança de uma regra, acrescente uma asserção sobre os efeitos no CSV ou na integração.

O Jev, da TypeSafe, oferece seleção de intenções entre opções tipadas com probabilidades. Uma integração pode ser avaliada em um corpus rotulado em português. Compare acurácia, pedidos ambíguos resolvidos e p50/p95, incluindo custo de rede e comportamento de fallback. A aplicação atual resolve os percursos verificados com a classificação local. [TypeSafe · System One](https://docs.typesafe.ai/concepts/system-one)
