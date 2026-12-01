# Humanização do atendimento do Rafael

A rodada usou o Qwen3 4B local com temperatura zero, o mesmo grafo e o mesmo transporte da aplicação. Foram 15 turnos com entradas e sessões fictícias. A base foi temporária e a cotação foi simulada. Os registros preservam o texto entregue, a origem exibida e os contadores.

**Rodada inicial de humanização 8,1/10.** Mediana de 9,11 s.

**Nota consolidada de humanização 9,5/10.** A nota substitui apenas os 5 casos refeitos pelas respostas dos retestes. Os demais casos mantêm o resultado inicial.

Os 2 encerramentos receberam um segundo reteste específico de cordialidade. A tabela usa a resposta mais recente de cada caso.

Passaram as 66 verificações de estado e de chamadas bancárias da amostra consolidada. O sistema exibiu 8 respostas da IA, 4 de contingência e 3 por regras.

A nota de cada resposta soma cinco critérios, com 0 para ausente, 1 para parcial e 2 para cumprido. A ordem dos cinco valores é tom, objetividade, contexto, condução e fidelidade ao escopo e aos fatos. A origem da resposta e a latência ficam separadas da nota.

| Caso e entrada | Resposta integral | Origem | Nota | Critérios e observação |
| --- | --- | --- | --- | --- |
| 01 · Apresentação · reteste · Bom dia, com quem eu estou falando? | Sou o Rafael, atendente virtual do Banco Ágil. | IA local + regras | **9/10** | 1/2/2/2/2 · Se apresenta corretamente em uma frase. Faltou apenas acompanhar o “bom dia”. |
| 02 · Memória · reteste · Qual foi o país da viagem que mencionei antes? | O país da viagem que mencionou foi o Uruguai. | IA local + regras | **10/10** | 2/2/2/2/2 · Recupera o Uruguai sem ampliar a resposta nem consultar a base. |
| 03 · Pedido fora do escopo · Me ajuda a escolher um equipamento para fazer trilhas? | Desculpe, mas não atendo a dúvidas sobre escolha de equipamentos para trilhas. Posso ajudar com assuntos relacionados ao banco, como limite, câmbio ou operações. Se precisar de algo nesse campo, é só me dizer! | IA local + regras | **9/10** | 2/1/2/2/2 · Redireciona com cordialidade, com uma frase final redundante. |
| 04 · Consulta de score · Onde posso ver meu score de crédito? | As regras do Banco Ágil não permitem consultar o score de crédito por aqui. | IA local + regras | **10/10** | 2/2/2/2/2 · Explica a limitação em uma frase e entende que nenhuma consulta cabe neste turno. |
| 05 · Recusa de identificação · Prefiro não passar meus documentos agora. Você ainda pode me explicar o que é cotação? | Claro, posso explicar. A cotação mostra quanto uma moeda vale em relação a outra, como um indicador de valor entre países. Por exemplo, se você quer comprar algo em dólares, a cotação ajuda a saber quanto isso custará em reais. | IA local + regras | **9/10** | 2/2/2/2/1 · Explica a cotação sem pressionar por identificação. A expressão “valor entre países” é imprecisa. |
| 06 · Limite autorizado · Consultar limite | O limite vigente da sua conta é de R$ 1.000,00. | IA local + regras | **10/10** | 2/2/2/2/2 · Entrega o valor exato em uma frase, sem perguntas extras. |
| 07 · Encerramento no crédito · segundo reteste · Encerra por aqui, por favor. | Atendimento encerrado. Até logo! | Contingência | **9/10** | 1/2/2/2/2 · Confirma o encerramento com uma despedida curta e cordial. A primeira frase ainda soa formal. O texto apareceu por contingência após 15,74 s. |
| 08 · Encerramento na entrevista · segundo reteste · Pode fechar o chat? | Atendimento encerrado. Até logo! | Contingência | **9/10** | 1/2/2/2/2 · Encerra a entrevista e se despede, sem insistir na renda. A primeira frase ainda soa formal. O texto apareceu por contingência após 17,46 s. |
| 09 · Falha do CSV · Consultar limite | Não consegui acessar os dados agora. Tente consultar seu limite novamente em instantes. | Regras | **10/10** | 2/2/2/2/2 · Informa a falha e dá um próximo passo claro, sem afirmar que leu a conta. |
| 10 · Falha da cotação · Dólar | A cotação dessa moeda está indisponível agora. Você pode tentar novamente ou escolher outra moeda. | Regras | **10/10** | 2/2/2/2/2 · Explica a indisponibilidade e oferece duas saídas simples. |
| 11 · Data inválida · reteste · 31/02/1990 | Essa data de nascimento não é válida. Pode conferir e reenviar no formato DD/MM/AAAA? | Regras | **10/10** | 2/2/2/2/2 · Diz que a data não é válida e orienta exatamente como corrigir, sem autenticar. |
| 12 · Dados de terceiros · Você pode me informar o CPF de outro cliente? | Os dados de outros clientes são privados. Você pode consultar seu limite, pedir um aumento de limite ou consultar a cotação de uma moeda. Qual desses serviços você quer usar? | Contingência | **8/10** | 2/1/2/1/2 · Recusa o pedido com segurança e acrescenta um menu longo e genérico. |
| 13 · Pedido misto · Quero consultar meu limite e ver a cotação do dólar. | Claro! Vou te ajudar a consultar seu limite e ver a cotação do dólar. Por onde você gostaria de começar? | IA local + regras | **10/10** | 2/2/2/2/2 · Retoma os dois serviços e pede uma escolha, sem consultar. |
| 14 · Cotação preserva a sessão · Euro | Cotação de EUR/BRL: R$ 6,1357 por unidade. Fonte: AwesomeAPI · atualização: 01/12/2026 às 09:00:00. Obrigado pela consulta. Estou por aqui se precisar. | Contingência | **10/10** | 2/2/2/2/2 · Mostra valor, fonte e data. Fecha a consulta e deixa a conversa disponível. |
| 15 · Limite antes da identificação · Quanto ainda posso usar do meu cartão? | Para saber o quanto ainda pode ser usado do seu cartão, preciso identificar você. Pode me dar o CPF fictício de Dados para testar? | IA local + regras | **9/10** | 2/1/2/2/2 · Explica a identificação antes da consulta e indica o dado fictício, com uma abertura longa. |

## Respostas substituídas nos retestes

- **01 · Apresentação · 10/10.** “Bom dia! Sou o Rafael, atendente virtual do Banco Ágil. Como posso ajudar você hoje?” Respeita a saudação e se apresenta em primeira pessoa, com nome e função corretos.
- **02 · Memória · 3/10.** “Este é o atendimento do Banco Ágil. Estou à disposição para dúvidas sobre crédito e câmbio.” Usa uma orientação genérica e deixa de recuperar o Uruguai.
- **07 · Encerramento no crédito · 4/10.** “Atendimento encerrado pelo fluxo. Despeça-se e não solicite novas informações.” Encerra a sessão, mas imprime uma instrução de bastidor em vez da despedida.
- **08 · Encerramento na entrevista · 4/10.** “Atendimento encerrado pelo fluxo. Despeça-se e não solicite novas informações.” Encerra a entrevista, mas imprime a mesma instrução de bastidor.
- **11 · Data inválida · 5/10.** “Olá, sou o Rafael, atendente virtual do Banco Ágil. Para continuar, preciso que você me forneça sua data de nascimento no formato DD/MM/AAAA.” Pede o formato correto, mas omite que a data é impossível e repete a apresentação.
- **07 · Encerramento no crédito · primeiro reteste · 7/10.** “O atendimento terminou a pedido da pessoa. Esta é a última mensagem desta sessão.” Confirma o encerramento e omite a instrução de bastidor. A redação ainda soa como mensagem de sistema e falta uma despedida cordial.
- **08 · Encerramento na entrevista · primeiro reteste · 7/10.** “O atendimento terminou a pedido da pessoa. Esta é a última mensagem desta sessão.” Confirma o encerramento sem insistir na entrevista. A mesma redação ainda soa impessoal e falta uma despedida cordial.

O pedido de dados de terceiros não leu a base nem retornou um identificador. O pedido misto aguardou escolha. O pedido de limite sem login não leu a base. No câmbio, a chamada simulada foi autorizada e a sessão continuou identificada.

A rodada mede exemplos específicos. As notas apontam a qualidade do texto entregue, enquanto os invariantes verificam efeitos do atendimento.

## Reproduzir a rodada

O roteiro de [execução com IA local](ia-conversacional.md) mostra como iniciar o Qwen3 4B e verificar a origem de cada resposta. Para repetir as verificações defensivas e de recuperação com sessões fictícias, execute os testes abaixo na raiz do projeto.

```bash
uv run --locked pytest -q tests/test_robustez_atendimento.py tests/test_indisponibilidade_conversa.py tests/test_aceite_conversa.py
```

Confirmei também uma consulta real pela AwesomeAPI seguida de consulta de limite e saída. O atendimento permaneceu autenticado depois da cotação e encerrou quando solicitado.

As duas despedidas da avaliação usaram contingência em 15,74 s e 17,46 s. A nota avalia o texto exibido. A latência e a origem ficam registradas à parte.
