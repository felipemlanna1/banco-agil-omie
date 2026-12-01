# Conversa pública com IA

Na v0.1.8, a triagem reconhecia algumas saudações com expressões regulares. Tanto “Ola como estao as coisas?” quanto “Uai mas nem falei sobre isso” acabavam na mesma resposta de contingência. Eu tinha priorizado uma demonstração reproduzível sem credenciais e a proteção dos dados de identificação. O Gemini existente era um classificador opcional de pedidos autenticados. Ele devolvia uma categoria, e a mensagem exibida continuava a ser construída em Python.

Escolhi adicionar um nó de redação pública ao LangGraph. O modelo pode acolher uma saudação ou uma correção espontânea usando a última troca pública. Considerei expandir o catálogo de frases, que custa pouco para executar e precisa antecipar como as pessoas escrevem. Também considerei Gemini ou Groq para redigir a conversa, que simplificariam a instalação e exigiriam acesso à rede, credenciais e uma decisão sobre transferência de texto. O servidor local permitiu testar geração de verdade na demonstração com o texto circulando no próprio computador. O custo é baixar o runtime e os pesos e usar memória local.

## Como o turno funciona

1. A triagem do LangGraph trata saída, identificação, pedidos reconhecidos e perguntas factuais conhecidas. Saudações e mensagens públicas abertas podem seguir para o nó `conversa_publica`.
2. `redigir_conversa_publica` descarta da geração mensagens com sinais de identificadores, credenciais, valores numéricos ou outros dados que pertencem ao fluxo bancário. Encaminha ao adaptador somente o texto elegível e a última troca pública gerada, quando houver. O histórico visual inteiro, o estado da conta e os CSVs ficam com a aplicação. A troca pública é descartada ao receber o CPF.
3. `redigir_localmente` acessa diretamente `127.0.0.1:8566`, define o tamanho da resposta e fornece os fatos públicos no prompt. O modelo tem acesso a texto, sem ferramentas bancárias. A aplicação valida a saída como texto simples e retorna à resposta local se a saída for inválida ou o servidor falhar. A filtragem é uma barreira adicional para a demonstração com dados fictícios.
4. A interface exibe a origem da última resposta. O nó registra **IA local** após aceitar texto do modelo. As mensagens da autenticação, as regras de crédito e os resultados de câmbio são produzidos em Python. O Gemini, se ativado, segue disponível como intérprete de intenção na triagem autenticada. Ele tem um contrato de saída de categoria e um caminho independente da redação.

## Recusa de identificação

Quando a pessoa prefere seguir sem se identificar, a triagem mantém só o tema da explicação pública, como câmbio ou limite. Um CPF pendente é descartado e o contador de tentativas é preservado. A triagem explica a exigência da demonstração, oferece uma explicação geral e aguarda que a pessoa escolha se quer retomar a identificação.

Escolhi fazer a IA local redigir apenas uma frase de acolhimento. Ela recebe uma descrição interna da recusa ou da pergunta sobre outro jeito. O texto digitado e os documentos ficam no fluxo da aplicação. A triagem fornece a política e a orientação específicas do serviço. O rótulo **IA local + regras do atendimento** indica quando a frase gerada foi aceita. A resposta pelas regras continua disponível quando o modelo está ausente ou a frase produzida sai desse limite.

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

Digite as duas frases acima e acompanhe **Última resposta · IA local**. Em seguida, escreva “Quero consultar meu limite”. A triagem pede o CPF e a data de nascimento fictícios. Após a identificação, peça o limite para consultar os valores cadastrados.

O prompt e o limite da redação ficam em `banco_agil/conversa_ia.py`. Mude o prompt quando o tom ou as informações públicas mudarem. Para testar outro arquivo GGUF, mantenha o alias do servidor igual à variável da aplicação e confira novamente a conversa e os fluxos bancários. Nos testes rápidos, injete um redator em `processar_turno` para verificar o comportamento do grafo sem carregar os pesos. A prova do modelo acontece em uma sessão com o servidor ativo.

## Comparação de modelos

Em 1º de dezembro de 2026, medi o tempo do turno do LangGraph até o texto já validado, em um Mac com Apple M4 e 24 GB de RAM. Usei o mesmo prompt, o `llama.cpp` b12870 com Metal, uma requisição por vez e o cache de prompt desativado. Fiz uma solicitação de aquecimento antes da medição e rodei três vezes os mesmos cinco cenários. A comparação de tempo usa os 12 turnos em que os dois modelos produziram uma resposta de IA aceita.

| Modelo | Mediana nos 12 turnos em comum | Faixa observada | Respostas de IA aceitas nos 15 turnos |
| --- | ---: | ---: | ---: |
| Qwen3-4B-Instruct-2507 Q4_K_M | 1,77 s | 1,54–3,55 s | 12/15 |
| Qwen3.5-2B Q4_K_M | 0,62 s | 0,58–0,74 s | 15/15 |

O 2B reduziu a mediana em cerca de 65% na amostra em comum. A medição começa no grafo e termina no retorno da resposta validada. O tempo percebido no navegador inclui a interface e varia com a máquina e a carga.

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
