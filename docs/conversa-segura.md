# Conversa, interface e segurança

O Banco Ágil simula atendimento com dados fictícios. A interface Streamlit recebe a mensagem, o LangGraph escolhe a etapa e as ferramentas Python cuidam das regras, dos CSVs e da cotação.

## Fronteiras

| Fronteira | Como a aplicação mantém o controle | Onde conferir |
| --- | --- | --- |
| Pessoa → navegador | A interface mantém a identidade do assistente virtual, mostra o estado da sessão e oferece sugestões públicas na abertura. Uma escolha pública encaminha à identificação. Os atalhos da conta ficam disponíveis quando a sessão autenticada está livre para escolher um assunto. | `app.py`, `escolher_servico_publico`, `escolher_atalho` e `main` |
| Mensagem → histórico | As mensagens do usuário são exibidas como texto literal. A aplicação mascara os campos de identificação e respostas sensíveis antes de guardar o histórico visual. | `app.py`, `texto_para_historico` e `exibir_mensagem` |
| Mensagem → agente | A etapa determina o tipo de resposta esperado. Um pedido ambíguo pode gerar uma pergunta antes de encaminhar. A saída tem prioridade sobre a próxima ferramenta. | `banco_agil/fluxo.py`, `rotear_turno` |
| Agente → modelo local | A redação recebe um texto público curto e, quando disponível, a última troca elegível. O nó usa a resposta em texto simples, preservando a etapa e a identidade da sessão. | [Guia da conversa com IA](ia-conversacional.md) |
| Agente → dados | A identidade da sessão vem da validação do par CPF e nascimento. Essa identidade segue junto das operações de crédito. Valores passam por parsing com `Decimal` e gravação em CSV. | `banco_agil/negocio.py`, `BancoCsv` e `ler_dinheiro` |
| Agente → rede | A consulta de câmbio exige uma moeda escolhida. A classificação opcional sugere somente a ação. O transporte valida o destino, rejeita redirecionamentos e limita o corpo da resposta. | `banco_agil/integracoes.py` e `banco_agil/http_json.py` |

## Decisões de implementação

- **Abertura antes da identificação.** Escolhi responder a saudações e dúvidas públicas sobre a demonstração. A triagem pede CPF e depois nascimento para avançar com um atendimento bancário. Considerei pedir o CPF imediatamente, o que facilita seguir o roteiro e dificulta acolher dúvidas. Considerei enviar a conversa a um modelo em nuvem, o que facilitaria executar a demonstração em máquinas menores e acrescentaria uma transferência de texto. O modelo de redação roda em loopback, e o grafo só classifica e encaminha operações bancárias após a autenticação.
- **Histórico durante a identificação.** Escolhi preservar a frase e mascarar os valores reconhecidos. Ocultar toda mensagem da etapa protegia os valores e escondia saudações e dúvidas. Exibir tudo facilitaria acompanhar a conversa e exporia dados de autenticação. A máscara funciona antes de o histórico ser guardado e mantém as respostas financeiras da entrevista protegidas.
- **Sugestões por etapa.** Escolhi deixar os atalhos disponíveis na escolha de assunto e processá-los pelo mesmo ponto de entrada do chat. Uma interface totalmente livre daria menos orientação a quem chegou agora. Um menu fixo em todas as fases competiria com perguntas de identificação, consentimento e dados financeiros. Os atalhos preparam uma operação como a conversa faria. Para os fluxos sensíveis, a pessoa ainda informa os dados solicitados.
- **Histórico em texto literal.** Escolhi preservar a mensagem em texto com mascaramento na fronteira visual. Renderizar Markdown do usuário acrescentaria formatação e transformaria entradas em elementos ativos da interface. Suprimir todas as mensagens reduziria o contexto para revisar o atendimento. A interface registra o mínimo legível para acompanhar o turno.
- **Intenção e regra de negócio separadas.** Escolhi reconhecer expressões comuns localmente e manter o contrato tipado para interpretação opcional. Delegar regras de crédito a um modelo tornaria o cálculo e os efeitos mais difíceis de reproduzir. Um formulário por produto seria previsível e reduziria a flexibilidade da conversa. A escolha por estado permite evoluir a linguagem junto dos testes de segurança.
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

O Jev, da TypeSafe, oferece seleção de intenções entre opções tipadas com probabilidades. Uma integração pode ser avaliada em um corpus rotulado em português. Compare acurácia, pedidos ambíguos resolvidos e p50/p95, incluindo custo de rede e comportamento de fallback. A aplicação atual resolve os percursos verificados com a classificação local. [TypeSafe · System One](https://docs.typesafe.ai/concepts/system-one)
