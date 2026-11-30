# Conversa pública com IA

Na v0.1.8, a triagem reconhecia algumas saudações com expressões regulares. Tanto “Ola como estao as coisas?” quanto “Uai mas nem falei sobre isso” acabavam na mesma resposta de contingência. Eu tinha priorizado uma demonstração reproduzível sem credenciais e a proteção dos dados de identificação. O Gemini existente era um classificador opcional de pedidos autenticados. Ele devolvia uma categoria, e a mensagem exibida continuava a ser construída em Python.

Escolhi adicionar um nó de redação pública ao LangGraph. O modelo pode acolher uma saudação ou uma correção espontânea usando a última troca pública. Considerei expandir o catálogo de frases, que custa pouco para executar e precisa antecipar como as pessoas escrevem. Também considerei Gemini ou Groq para redigir a conversa, que simplificariam a instalação e exigiriam acesso à rede, credenciais e uma decisão sobre transferência de texto. O servidor local permitiu testar geração de verdade na demonstração com o texto circulando no próprio computador. O custo é baixar o runtime e os pesos e usar memória local.

## Como o turno funciona

1. A triagem do LangGraph trata saída, identificação, pedidos reconhecidos e perguntas factuais conhecidas. Saudações e mensagens públicas abertas podem seguir para o nó `conversa_publica`.
2. `redigir_conversa_publica` descarta da geração mensagens com sinais de identificadores, credenciais, valores numéricos ou outros dados que pertencem ao fluxo bancário. Encaminha ao adaptador somente o texto elegível e a última troca pública gerada, quando houver. O histórico visual inteiro, o estado da conta e os CSVs ficam com a aplicação. A troca pública é descartada ao receber o CPF.
3. `redigir_localmente` acessa diretamente `127.0.0.1:8566`, define o tamanho da resposta e fornece os fatos públicos no prompt. O modelo tem acesso a texto, sem ferramentas bancárias. A aplicação valida a saída como texto simples e retorna à resposta local se a saída for inválida ou o servidor falhar. A filtragem é uma barreira adicional para a demonstração com dados fictícios.
4. A interface exibe a origem da última resposta. O nó registra **IA local** após aceitar texto do modelo. As mensagens da autenticação, as regras de crédito e os resultados de câmbio são produzidos em Python. O Gemini, se ativado, segue disponível como intérprete de intenção na triagem autenticada. Ele tem um contrato de saída de categoria e um caminho independente da redação.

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
