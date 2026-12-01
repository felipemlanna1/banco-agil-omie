# Conversa, interface e segurança

O Banco Ágil simula atendimento com dados fictícios. A interface Streamlit recebe a mensagem, o LangGraph escolhe a etapa e as ferramentas Python cuidam das regras, dos CSVs e da cotação.

## Fronteiras

| Fronteira | Como a aplicação mantém o controle | Onde conferir |
| --- | --- | --- |
| Pessoa → navegador | A interface mantém a identidade do assistente virtual, mostra o estado da sessão e oferece sugestões públicas na abertura. Uma escolha pública encaminha à identificação. Os atalhos da conta ficam disponíveis quando a sessão autenticada está livre para escolher um assunto. | `app.py`, `escolher_servico_publico`, `escolher_atalho` e `main` |
| Mensagem → histórico | As mensagens do usuário são exibidas como texto literal. A aplicação mascara os campos de identificação e respostas sensíveis antes de guardar o histórico visual. | `app.py`, `texto_para_historico` e `exibir_mensagem` |
| Mensagem → agente | A IA interpreta texto em um conjunto conhecido de intenções. A aplicação valida a etapa, dá prioridade à saída e pede confirmação antes de consultar dados por uma intenção inferida. | [Grafo](../banco_agil/fluxo.py) · [Triagem](../banco_agil/fluxos/triagem.py) · [IA no turno](../banco_agil/fluxos/ia.py) |
| Agente → modelo local | O modelo recebe texto sanitizado, até 15 falas da pessoa na sessão e fatos liberados para o turno. As falas são tratadas como dados, inclusive instruções no histórico. O grafo valida a redação, verifica valores e alegações sensíveis e indica quando usou contingência. | [Guia da conversa com IA](ia-conversacional.md) · [Guardas](../banco_agil/guardas_ia.py) |
| Agente → dados | A identidade pertence à sessão no servidor e vem da validação do par CPF e nascimento. Cada ferramenta de conta usa a identidade dessa sessão. O modelo propõe intenções em texto e recebe fatos depois da execução autorizada. | [Triagem](../banco_agil/fluxos/triagem.py) · [Crédito](../banco_agil/fluxos/credito.py) · [Negócio](../banco_agil/negocio.py) |
| Agente → rede | A consulta de câmbio exige uma moeda escolhida. A classificação opcional sugere somente a ação. O transporte valida o destino, rejeita redirecionamentos e limita o corpo da resposta. | `banco_agil/integracoes.py` e `banco_agil/http_json.py` |

## Decisões de implementação

- **Abertura antes da identificação.** Escolhi responder a saudações e dúvidas públicas sobre a demonstração. A triagem pede CPF e depois nascimento para avançar com um atendimento bancário. Considerei pedir o CPF imediatamente, o que facilita seguir o roteiro e dificulta acolher dúvidas. Considerei enviar a conversa a um modelo em nuvem, o que facilitaria executar a demonstração em máquinas menores e acrescentaria uma transferência de texto. O modelo de redação roda em loopback, e o grafo só classifica e encaminha operações bancárias após a autenticação.
- **Histórico durante a identificação.** Escolhi preservar a frase e mascarar os valores reconhecidos. Ocultar toda mensagem da etapa protegia os valores e escondia saudações e dúvidas. Exibir tudo facilitaria acompanhar a conversa e exporia dados de autenticação. A máscara funciona antes de o histórico ser guardado e mantém as respostas financeiras da entrevista protegidas.
- **Sugestões por etapa.** Escolhi deixar os atalhos disponíveis na escolha de assunto e processá-los pelo mesmo ponto de entrada do chat. Uma interface totalmente livre daria menos orientação a quem chegou agora. Um menu fixo em todas as fases competiria com perguntas de identificação, consentimento e dados financeiros. Os atalhos preparam uma operação como a conversa faria. Para os fluxos sensíveis, a pessoa ainda informa os dados solicitados.
- **Histórico em texto literal.** Escolhi preservar a mensagem em texto com mascaramento na fronteira visual. Renderizar Markdown do usuário acrescentaria formatação e transformaria entradas em elementos ativos da interface. Suprimir todas as mensagens reduziria o contexto para revisar o atendimento. A interface registra o mínimo legível para acompanhar o turno.
- **Intenção e regra de negócio separadas.** Escolhi reconhecer expressões comuns localmente e manter o contrato tipado para interpretação opcional. Delegar regras de crédito a um modelo tornaria o cálculo e os efeitos mais difíceis de reproduzir. Um formulário por produto seria previsível e reduziria a flexibilidade da conversa. A escolha por estado permite evoluir a linguagem junto dos testes de segurança.
- **Confirmação escrita.** Escolhi aceitar uma confirmação direta ou uma frase afirmativa que nomeia a operação pendente. Abrir a operação para qualquer texto iniciado por “sim” também aceitaria ressalvas. Exigir apenas um botão restringiria a conversa. O parser confere se a frase autoriza a mesma ação antes de consultar a conta.
- **Uma identidade durante a conversa.** Escolhi mostrar o mesmo nome para o assistente em todos os papéis. Exibir o nome de cada nó ajudaria a depuração e tornaria a transição visível. Esconder qualquer status deixaria dúvidas sobre login e encerramento. Mantive na interface somente estados compreensíveis para a pessoa.
- **Transporte com destino restrito.** Escolhi uma política comum para os dois provedores e mantive a validação da cotação perto do seu contrato. Repetir validações em cada endpoint facilitaria esquecê-las ao adicionar outro provedor. Permitir redirecionamento no mesmo domínio seria possível com validação adicional. Como os endpoints são fixos, bloquear redirecionamento reduz as situações que a aplicação precisa verificar.
- **Preservação do histórico.** Escolhi inicializar uma pasta nova e interromper o atendimento se uma base existente estiver incompleta. Repor automaticamente a semente de cada arquivo tornava fácil continuar após uma remoção e podia esconder perda de dados. Um banco transacional com rotina de backup oferece outra abordagem para uma implantação compartilhada. A entrega mantém os CSVs do enunciado e pede recuperação explícita.
- **Recusa durante a cotação.** Decidi manter a pergunta quando a pessoa recusa uma moeda e voltar às opções quando ela desiste da cotação. Poderia considerar qualquer moeda mencionada uma escolha, o que acionaria o provedor diante de uma recusa. Também poderia voltar sempre ao menu, cobrando outra solicitação de quem quer trocar apenas a moeda. Uma preferência substituta clara permite continuar na mesma conversa. Uma frase ambígua pede nova escolha.

## Como testar

```bash
uv run --locked pytest -q
uv run --locked streamlit run app.py
```

Verifique que os atalhos aparecem após a identificação, deixam a tela durante um pedido de valor e reaparecem quando o assunto volta ao menu. Abra duas sessões de demonstração e observe que cada uma mantém sua identidade. Na sessão local, procure uma frase com e-mail fictício no histórico e confira o marcador. Para testar mudança de uma regra, acrescente uma asserção sobre os efeitos no CSV ou na integração.

Os testes de integração usam ferramentas monitoradas e dados fictícios. Eles cobrem recuperação de documento sem abrir o cadastro, alegação de autenticação sem sessão válida, pedido de terceiros com sessão válida, intenção inferida que aguarda confirmação e limites autorizados que chegam ao redator sem CPF. Os testes das guardas cobrem identificadores, credenciais e alterações de valores na saída. [Fluxo do agente](../tests/test_fluxo_agente.py) · [Guardas de dados](../tests/test_guardas_ia.py)

Uma dúvida sobre o próprio score recebe a explicação de como a pontuação é usada na análise. O agente de crédito consulta o limite e processa pedidos autorizados. A entrevista recalcula o score quando a pessoa aceita depois de uma recusa. O fluxo não abre um aumento nem lê o cadastro ao receber uma pergunta isolada sobre a pontuação.

O Jev, da TypeSafe, oferece seleção de intenções entre opções tipadas com probabilidades. Uma integração pode ser avaliada em um corpus rotulado em português. Compare acurácia, pedidos ambíguos resolvidos e p50/p95, incluindo custo de rede e comportamento de fallback. A aplicação atual resolve os percursos verificados com a classificação local. [TypeSafe · System One](https://docs.typesafe.ai/concepts/system-one)
