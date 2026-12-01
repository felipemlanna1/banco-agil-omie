# Conversa com IA local

Nas versões anteriores, a redação generativa cobria saudações, mensagens públicas abertas e a frase de acolhimento em uma recusa. Uma pergunta sobre o próprio CPF podia cair na resposta genérica de serviços. Escolhi ampliar a geração para o turno inteiro e orientar o assistente a responder com educação, confiança, paciência e clareza. O LangGraph decide quais dados e operações ficam disponíveis em cada etapa.

O modelo Qwen roda no `llama.cpp` do próprio computador. Isso permite que o texto tratado circule localmente e requer baixar o runtime e os pesos. O Gemini é uma integração opcional, destinada à classificação de intenções em uma sessão autenticada.

## Como o turno funciona

1. O nó `interpretar` trata a mensagem e consulta o histórico da sessão. O contexto inclui até 15 falas da pessoa contando a atual, com as respostas associadas às falas anteriores. Identificadores, valores da entrada e respostas a campos financeiros são omitidos do material enviado ao modelo.
2. Para mensagens públicas e pedidos livres elegíveis, `agente_ia.entender` pode propor uma intenção entre as opções permitidas. O servidor valida CPF e data de nascimento e aplica as regras das ferramentas. Uma proposta ambígua de operação em uma sessão autenticada pede confirmação explícita. Limites, score e resultados de câmbio vêm das ferramentas chamadas pelo grafo.
3. O nó `redigir_resposta` envia texto tratado, histórico e fatos liberados a `127.0.0.1:8566`. O modelo usa o histórico para entender referências, evitar repetições e retomar a conversa. A etapa e os fatos deste turno vêm do servidor e orientam a resposta, inclusive quando a identidade já foi confirmada. O modelo recebe resultados autorizados, como um limite consultado, sem acesso direto aos CSVs ou às ferramentas bancárias.
4. `guardas_ia.resposta_autorizada` verifica texto simples, identificadores, números e alegações sensíveis antes de apresentar a resposta. Se o texto não passar, o modelo pode revisar a redação uma vez. A revisão usa os mesmos fatos e não repete consultas ou gravações. A interface exibe **IA local + regras do atendimento** quando mostra a redação integral aceita e **contingência do atendimento** quando o modelo configurado falha ou a redação é recusada. Sem modelo configurado, o fluxo segue com **regras do atendimento**. As verificações de texto são uma proteção adicional para a demonstração com dados fictícios.

Escolhi uma janela por sessão para preservar o contexto de perguntas que retomam um assunto anterior. Enviar só a última troca é mais rápido, mas perde referências mais antigas. Enviar o histórico completo aumenta o custo de processamento conforme a conversa cresce. Com a janela de 15 falas da pessoa, o adaptador mantém a ordem e o autor de cada fala e encurta os trechos longos do histórico para limitar o tamanho do pedido ao modelo.

## Recusa de identificação

Quando alguém quer saber o número do próprio CPF, a triagem explica que o chat não recupera documentos e pode indicar o botão **Dados para testar**, onde ficam os exemplos fictícios. A consulta de documentos permanece fora das ferramentas disponíveis.

Se a pessoa prefere seguir sem se identificar, a triagem conserva o tema público, preserva o contador de tentativas e descarta um CPF pendente. Com o Qwen ativo, o mesmo nó de redação dá forma à resposta inteira. Assim, pode reconhecer a escolha, explicar que uma cotação atual depende de identificação e oferecer uma explicação pública sobre a cotação.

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
BANCO_AGIL_MODELO_LOCAL=qwen3-4b-instruct-2507 uv run --locked streamlit run app.py
```

Abra um atendimento e pergunte, com suas palavras, como recuperar o próprio CPF. Confira se a resposta aborda sua pergunta e mostra **Última resposta · IA local + regras do atendimento**. Em uma nova conversa, peça uma explicação sobre câmbio e diga que prefere continuar sem se identificar. Em outra sessão, escolha consultar o limite, use a identificação fictícia e confira o valor liberado pela ferramenta de crédito.

Envie uma solicitação claramente alheia aos serviços para conferir se Rafael reconhece o assunto e explica com gentileza o limite do atendimento. Antes ou depois de se identificar, pergunte pelo próprio score. Rafael informa em uma frase que as regras do banco impedem a consulta pelo chat.

Escolhi dar ao atendente o nome Rafael e pedir respostas curtas em primeira pessoa. Considerei manter o nome do banco como interlocutor e usar um personagem que fizesse apresentações em cada turno. Um nome único identificado como virtual dá continuidade à conversa. Os prompts priorizam a resposta direta e mantêm os dados obrigatórios nos turnos de operação. Para trocar a identificação exibida, ajuste [atendente.py](../banco_agil/atendente.py).

Os prompts de interpretação e redação ficam em `banco_agil/agente_ia.py`. Os controles sobre o conteúdo enviado e recebido ficam em `banco_agil/guardas_ia.py`. Para testar outro arquivo GGUF, mantenha o alias do servidor igual à variável da aplicação e confira a conversa e os fluxos bancários. Nos testes de grafo, os argumentos `interprete` e `redator_integral` de `processar_turno` permitem controlar a saída do modelo sem carregar os pesos.

### Variar a redação

A variável `BANCO_AGIL_TEMPERATURA_REDACAO` controla apenas a redação do agente. O padrão validado é `0` e o intervalo aceito vai de `0` a `1`. Para experimentar mais variedade, inicie o Streamlit com `BANCO_AGIL_TEMPERATURA_REDACAO=0.2` e compare os mesmos pedidos em sessões novas. Observe se o agente usa detalhes já mencionados, evita repetir o menu e mantém os fatos. A interpretação estruturada continua com temperatura zero. A confirmação, as ferramentas e a verificação de saída continuam no fluxo.

Considerei sortear respostas fixas e aumentar a temperatura de todas as chamadas. A primeira opção variaria as palavras sem entender a conversa. A segunda também mudaria a classificação de intenções. Escolhi permitir variação apenas na redação e conservar o padrão validado para a demonstração.

## Comparação de modelos

Em 1º de dezembro de 2026, antes da interpretação e redação integral do turno, medi o fluxo anterior de redação pública no LangGraph em um Mac com Apple M4 e 24 GB de RAM. Usei o mesmo prompt, o `llama.cpp` b12870 com Metal, uma requisição por vez e o cache de prompt desativado. Fiz uma solicitação de aquecimento antes da medição e rodei três vezes os mesmos cinco cenários. A comparação de tempo usa os 12 turnos em que os dois modelos produziram uma resposta de IA aceita.

| Modelo | Mediana nos 12 turnos em comum | Faixa observada | Respostas de IA aceitas nos 15 turnos |
| --- | ---: | ---: | ---: |
| Qwen3-4B-Instruct-2507 Q4_K_M | 1,77 s | 1,54–3,55 s | 12/15 |
| Qwen3.5-2B Q4_K_M | 0,62 s | 0,58–0,74 s | 15/15 |

O 2B reduziu a mediana em cerca de 65% na amostra em comum. A medição começa no grafo e termina no retorno da resposta validada. A arquitetura atual pode fazer uma chamada de interpretação e outra de redação, por isso a tabela serve como referência histórica para a escolha do modelo.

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
BANCO_AGIL_MODELO_LOCAL=qwen3.5-2b uv run --locked streamlit run app.py
```

Peça uma resposta de aquecimento e abra uma sessão nova. Repita “Ola como esta?” e “Uai mas nem falei sobre isso” na mesma conversa. Em sessões novas, teste “Boa noite! Como vão as coisas do seu lado?”, “Eu queria entender melhor, sabe?” e “Me conta uma piada sobre futebol?”. Compare o tempo e a utilidade das respostas, e confira se a origem mudou para as regras em algum turno. Os caminhos de privacidade e de consulta autenticada do limite usam a mesma configuração de dados fictícios nos dois testes.
