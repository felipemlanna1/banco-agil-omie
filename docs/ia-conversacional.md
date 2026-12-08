# Conversa com IA local

Comecei usando padrões locais para reconhecer comandos comuns e evitar enviar instruções, mensagem e histórico ao modelo quando o código já podia resolver a entrada. Essa escolha dispensava também os tokens da resposta gerada. Padrões amplos ficaram sensíveis a palavras isoladas. Uma dúvida com “limite” podia ser tratada como um pedido de consulta. Passei a usar a intenção estruturada do modelo nas mensagens livres elegíveis e mantive os padrões locais para formatos, rótulos e comandos inequívocos. O LangGraph decide quais dados e operações ficam disponíveis em cada etapa.

O modelo Qwen roda no `llama.cpp` do próprio computador. Isso permite que o texto tratado circule localmente e requer baixar o runtime e os pesos. O Gemini é uma integração opcional, destinada à classificação de intenções em uma sessão autenticada.

## Como o turno funciona

1. O nó `interpretar` trata a mensagem e consulta o histórico da sessão. O contexto inclui até 15 falas da pessoa contando a atual, com as respostas associadas às falas anteriores. Identificadores, valores da entrada e respostas a campos financeiros são omitidos do material enviado ao modelo.
2. Para mensagens públicas e pedidos livres elegíveis, `analisar_conversa` envia a etapa confirmada e o histórico tratado ao modelo em `127.0.0.1:8566`. O modelo devolve um JSON com `intencao` e `resposta` em uma única chamada. A intenção vem de uma lista fechada e a resposta preliminar só pode ser usada em conversa livre ou fora de escopo.
3. O grafo usa a intenção como proposta de roteamento. Só o servidor autentica CPF e nascimento, autoriza ferramentas e decide a próxima etapa. Uma operação ambígua em sessão autenticada pede confirmação. Depois de uma consulta autorizada, o nó de redação pode apresentar fatos verificados. Nos turnos estruturados, o grafo apresenta a instrução correspondente ao estado validado.
4. `guardas_ia.resposta_autorizada` verifica identificadores, números, formato e alegações sensíveis na saída do modelo. A interface mostra **IA local + regras do atendimento** quando a redação passa. Se a geração falhar ou a saída for rejeitada, retorna a resposta do fluxo na mesma tentativa e mostra **contingência do atendimento**. A origem **regras do atendimento** identifica respostas geradas pelo próprio fluxo.

Escolhi uma janela por sessão para preservar o contexto de perguntas que retomam um assunto anterior. Enviar só a última troca é mais rápido, mas perde referências mais antigas. Enviar o histórico completo aumenta o custo de processamento conforme a conversa cresce. Com a janela de 15 falas da pessoa, o adaptador mantém a ordem e o autor de cada fala e encurta os trechos longos do histórico para limitar o tamanho do pedido ao modelo.

## Revisão após a apresentação

Reproduzi um turno em que o CPF foi aceito e o estado mudou para nascimento, mas a mensagem do modelo pediu CPF de novo. O histórico de IA recebe o dado mascarado, então reescrever a etapa introduzia margem para confundir um dado recebido com um dado faltante. Na entrevista, o mesmo risco existia entre renda e vínculo.

| Minha decisão | Dois caminhos que considerei | Motivo |
| --- | --- | --- |
| Fiz o grafo responder a partir da etapa validada para CPF, nascimento e campos da entrevista. | Mandar os dados brutos ao modelo ou pedir que ele reescrevesse a instrução com base no histórico mascarado. | A próxima pergunta acompanha o estado real. Na entrevista, a IA pode ajudar a interpretar uma entrada elegível e o grafo decide se precisa pedir confirmação. |
| Usei validação de calendário e dinheiro com `date` e `Decimal`. Mantive padrões curtos para reconhecer rótulos, unidades e partes do texto. | Exigir um formulário rígido ou usar somente regex para reconhecer e validar todas as entradas. | Aceito formatos como `R$ 4.500,00` e `4,5 mil`. `date` confere se o dia existe e `Decimal` mantém centavos exatos. Cada erro de campo conserva a etapa e mostra um exemplo de correção. |
| Devolvi ao usuário o resultado autorizado assim que uma redação é rejeitada. | Tentar gerar novamente ou trocar imediatamente o Qwen 4B por um modelo menor. | Eliminei a rodada extra e mantive o mesmo modelo para comparar o efeito da mudança. A resposta de contingência preserva o fato e o passo já determinados pelo servidor. |
| Guardei o valor informado junto ao pedido até a confirmação. | Pedir que o cliente digite o valor novamente ou registrar assim que uma frase mencionasse um valor. | O cliente confere o total exato antes de autorizar. Se corrigir o total, o fluxo pede confirmação do novo valor. |

Para revisar o código, siga `responder_triagem` e `normalizar_nascimento` na identificação, `valor_na_etapa` e `ler_dinheiro` na validação monetária e `responder_entrevista` nas transições dos cinco campos. Para revisar a política de contingência, acompanhe `redigir_resposta_do_turno` em [fluxos/ia.py](../banco_agil/fluxos/ia.py).

Na reprodução local usei o mesmo Qwen3 4B e bases temporárias com os CSVs fictícios. Medi cada chamada de `processar_turno`, sem incluir o navegador.

| Turno da reprodução | Antes | Depois |
| --- | ---: | ---: |
| Solicitar identificação | 9,92 s | < 0,01 s |
| Receber CPF e pedir nascimento | 5,17 s | < 0,01 s |
| Pedir aumento para R$ 5.000,00 | 25,27 s | < 0,01 s |
| Receber renda e pedir vínculo de trabalho | 12,06 s | < 0,01 s |

A pergunta livre sobre score usou o Qwen e levou cerca de 5 s. Uma pergunta fora do escopo que precisou de interpretação e redação levou cerca de 12 s. Esses tempos são observações de uma execução, não são um limite para outros computadores ou conversas.

## Contratos de entrada e saída

| Caso | O que entra no modelo | JSON aceito | O que o grafo decide |
| --- | --- | --- | --- |
| Mensagem livre | Etapa confirmada, texto sanitizado, histórico e intenções permitidas | `{"intencao":"conversa","resposta":"Entendi. Como posso ajudar?"}` | Qual nó atende, se há autorização e se o texto pode aparecer. |
| Vínculo descrito em palavras | Vocabulário de trabalho aprovado, sem histórico nem identificadores | `{"vinculo":"autônomo"}` ou `{"vinculo":"indefinido"}` | Confere a categoria e pede confirmação antes de seguir. |
| Renda ou despesas em frase | Campo atual e palavras permitidas com a quantia substituída por `[valor]` | `{"campo":"renda","selecao":"valor"}` ou `{"campo":"renda","selecao":"indefinido"}` | Confere o campo e guarda o `Decimal` já validado. Só usa a proposta após confirmação. |

Escolhi chamar o modelo uma vez para classificar e preparar a resposta pública. Considerei manter as duas chamadas sequenciais ou trocar o peso do Qwen. A primeira opção repetia a leitura do contexto. Na comparação local, o modelo menor teve mais variação de qualidade e também chegou ao tempo limite. Mantive o 4B e reduzi o trabalho por turno.

Na entrevista, mantive o caminho direto para entradas como `R$ 4.200,00` ou `CLT`. Para frases que o parser direto não resolve, o modelo pode propor um vínculo ou identificar o papel de uma quantia já encontrada. Considerei ampliar o catálogo de frases regex ou mandar os dados da entrevista brutos para o modelo. Preferi manter poucos padrões de formato e dar ao modelo vocabulário filtrado. A transição usa somente dados confirmados pelo servidor.

Em uma comparação local no mesmo Mac e com Qwen3 4B, cinco mensagens que antes usavam duas inferências passaram de **3,32–4,60 s** para **2,21–3,18 s** no backend. Foi uma execução de cada cenário, sem incluir o tempo do navegador. A recusa de identificação explícita passou a exibir diretamente a política verificada.

Na rodada de publicação de 8 de dezembro, as três simulações com CSVs temporários e as 438 verificações automatizadas passaram. No Mac sob carga alta, o Qwen ultrapassou os prazos padrão e a contingência preservou a etapa. Com prazos ampliados apenas no diagnóstico, a resposta contextual fora de escopo levou 15,66 s e a interpretação da renda levou 3,74 s. O projeto publicado conserva os prazos originais.

## Recusa de identificação

Quando alguém quer saber o número do próprio CPF, a triagem explica que o chat não recupera documentos e pode indicar o botão **Dados para testar**, onde ficam os exemplos fictícios. A consulta de documentos permanece fora das ferramentas disponíveis.

Se a pessoa prefere seguir sem se identificar, a triagem conserva o tema público, preserva o contador de tentativas e descarta um CPF pendente. O fluxo explica que uma cotação atual depende de identificação e oferece uma explicação pública sobre a cotação.

## Executar com o mesmo modelo

Use o binário `llama-server` do seu sistema e o arquivo `Qwen3-4B-Instruct-2507-Q4_K_M.gguf`. O download do modelo ocupa cerca de 2,5 GB. [Versão do llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b12870) · [Modelo da Qwen](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) · [Arquivo quantizado](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF)

```bash
llama-server -m /caminho/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
  --alias qwen3-4b-instruct-2507 --host 127.0.0.1 --port 8566 \
  --parallel 1 --ctx-size 3072 --cache-ram 0 --reasoning off \
  --no-webui --no-slots --log-disable
```

Em outro terminal, na raiz do Banco Ágil, execute:

```bash
uv sync --locked
BANCO_AGIL_MODELO_LOCAL=qwen3-4b-instruct-2507 uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Abra um atendimento e faça uma pergunta aberta ou fora do escopo para ver **IA local + regras do atendimento**. Em uma nova conversa, diga que prefere continuar sem se identificar ao pedir uma cotação. Em outra sessão, escolha consultar o limite, use a identificação fictícia e confira o valor liberado pela ferramenta de crédito.

Envie uma solicitação claramente alheia aos serviços para conferir se Rafael reconhece o assunto e explica com gentileza o limite do atendimento. Antes ou depois de se identificar, pergunte pelo próprio score. Rafael informa em uma frase que as regras do banco impedem a consulta pelo chat.

Escolhi dar ao atendente o nome Rafael e pedir respostas curtas em primeira pessoa. Considerei manter o nome do banco como interlocutor e usar um personagem que fizesse apresentações em cada turno. Um nome único identificado como virtual dá continuidade à conversa. Os prompts priorizam a resposta direta e mantêm os dados obrigatórios nos turnos de operação. Para trocar a identificação exibida, ajuste [atendente.py](../banco_agil/atendente.py).

Os prompts de interpretação e redação ficam em `banco_agil/agente_ia.py`. Os controles sobre o conteúdo enviado e recebido ficam em `banco_agil/guardas_ia.py`. Para testar outro arquivo GGUF, mantenha o alias do servidor igual à variável da aplicação e confira a conversa e os fluxos bancários. Nos testes de grafo, os argumentos `interprete` e `redator_integral` de `processar_turno` permitem controlar a saída do modelo sem carregar os pesos.

### Variar a redação

A variável `BANCO_AGIL_TEMPERATURA_REDACAO` controla a chamada dedicada de redação, usada em turnos elegíveis com fatos liberados pelo fluxo. O padrão é `0` e o intervalo aceito vai de `0` a `1`. Para experimentar, inicie o Streamlit com `BANCO_AGIL_TEMPERATURA_REDACAO=0.2` e compare uma consulta autorizada em sessões novas. A chamada integrada de intenção e resposta pública usa temperatura zero. As confirmações, as ferramentas e a verificação de saída seguem no fluxo.

Considerei sortear respostas fixas e aumentar a temperatura de todas as chamadas. A primeira opção variaria as palavras sem entender a conversa. A segunda também mudaria a classificação de intenções. Escolhi permitir variação apenas na redação e conservar o padrão validado para a demonstração.

## Comparação de modelos

Em 1º de dezembro de 2026, antes da interpretação e redação integral do turno, medi o fluxo anterior de redação pública no LangGraph em um Mac com Apple M4 e 24 GB de RAM. Usei o mesmo prompt, o `llama.cpp` b12870 com Metal, uma requisição por vez e o cache de prompt desativado. Fiz uma solicitação de aquecimento antes da medição e rodei três vezes os mesmos cinco cenários. A comparação de tempo usa os 12 turnos em que os dois modelos produziram uma resposta de IA aceita.

| Modelo | Mediana nos 12 turnos em comum | Faixa observada | Respostas de IA aceitas nos 15 turnos |
| --- | ---: | ---: | ---: |
| Qwen3-4B-Instruct-2507 Q4_K_M | 1,77 s | 1,54–3,55 s | 12/15 |
| Qwen3.5-2B Q4_K_M | 0,62 s | 0,58–0,74 s | 15/15 |

O 2B reduziu a mediana em cerca de 65% na amostra em comum. A medição começa no grafo e termina no retorno da resposta validada. A tabela serve como referência histórica para a escolha do modelo.

Mantive o 4B como referência da demonstração pela qualidade. Ao receber “Uai mas nem falei sobre isso” depois de uma saudação, o 4B reconheceu a correção e agradeceu. O 2B voltou a uma pergunta genérica sobre o que conversar e, no pedido vago, ofereceu ajuda sem fazer uma pergunta de esclarecimento. No pedido fora do assunto, a validação do 4B usou a resposta pelas regras nas três repetições. A coluna de respostas aceitas mede a origem da resposta entregue, e a revisão de conteúdo avalia se ela foi útil no contexto.

Os controles de privacidade, identificação e consulta de limite fictício retornaram pelas regras com os dois modelos. Considerei o peso menor pela velocidade, o 4B pela aderência à conversa e uma API em nuvem pela facilidade de instalação. O 4B permanece como padrão do roteiro. O 2B fica como opção para testar a troca. [Modelo 4B](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) · [Modelo 2B](https://huggingface.co/Qwen/Qwen3.5-2B)

### Experimentar o modelo de 2 bilhões

Baixe o [arquivo quantizado fixado na comparação](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf), de cerca de 1,28 GB. Execute um servidor de modelo por vez na porta local 8566.

```bash
llama-server -m /caminho/Qwen3.5-2B-Q4_K_M.gguf \
  --alias qwen3.5-2b --host 127.0.0.1 --port 8566 \
  --parallel 1 --ctx-size 3072 --cache-ram 0 --reasoning off \
  --chat-template-kwargs '{"enable_thinking":false}' \
  --no-webui --no-slots --log-disable
```

Em outro terminal na raiz do repositório, execute:

```bash
BANCO_AGIL_MODELO_LOCAL=qwen3.5-2b uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Peça uma resposta de aquecimento e abra uma sessão nova. Repita “Ola como esta?” e “Uai mas nem falei sobre isso” na mesma conversa. Em sessões novas, teste “Boa noite! Como vão as coisas do seu lado?”, “Eu queria entender melhor, sabe?” e “Me conta uma piada sobre futebol?”. Compare o tempo e a utilidade das respostas, e confira se a origem mudou para as regras em algum turno. Os caminhos de privacidade e de consulta autenticada do limite usam a mesma configuração de dados fictícios nos dois testes.
