# Banco Ágil

## Visão geral

Simulação de atendimento bancário para o desafio técnico da Omie. Com o modelo local ativado, Rafael interpreta mensagens livres com contexto e redige respostas a partir dos fatos liberados. O grafo conduz a identificação, os campos da entrevista e os passos de confirmação. O cliente pode receber explicações públicas sem se identificar. Para executar operações da demonstração, usa CPF e data de nascimento fictícios. No mesmo chat, pode consultar ou pedir um aumento de limite, fazer uma entrevista de crédito e consultar câmbio em tempo real.

## Arquitetura

```mermaid
flowchart LR
    UI["Streamlit ou terminal"] --> I["Interpretação da mensagem"]
    I --> T["Triagem e roteamento"]
    I -. "Intenção e resposta preliminar em JSON" .-> L["Modelo local"]
    T --> C["Crédito"]
    T --> X["Câmbio"]
    C --> E["Entrevista"]
    E --> C
    T --> F["Encerramento"]
    C --> F
    E --> F
    X --> F
    T --> R["Redação e validação"]
    C --> R
    E --> R
    X --> R
    F --> R
    R -. "Redação dos fatos em turnos elegíveis" .-> L
    R --> UI
    T -. "Consulta" .-> CSV[("CSV")]
    C -. "Consulta e gravação" .-> CSV
    E -. "Atualização do score" .-> CSV
    X -. "Cotação ao vivo" .-> API["AwesomeAPI"]
```

O LangGraph mantém a etapa, as confirmações pendentes e os dados necessários ao próximo turno. O grafo valida a identidade, pede confirmação para intenções ambíguas e chama as ferramentas autorizadas. O modelo interpreta texto tratado e pode receber fatos liberados, como o limite retornado por uma consulta autorizada. Os documentos e as quantias digitadas durante a entrevista ficam no servidor e são mascarados ou omitidos na entrada do modelo. Uma pasta de trabalho nova recebe cópias dos CSVs em `.dados/`. Se a base ficar incompleta, o atendimento informa indisponibilidade e preserva os arquivos restantes.

| Arquivo | Responsabilidade |
| --- | --- |
| [app.py](app.py) | Renderiza a conversa e reinicia a sessão no Streamlit. |
| [banco_agil/fluxo.py](banco_agil/fluxo.py) | Monta o grafo, define as transições e expõe o ponto de entrada usado pelo chat e pela CLI. |
| [banco_agil/fluxos/estado.py](banco_agil/fluxos/estado.py) | Define os tipos que os nós compartilham, incluindo sessão, etapa, fatos e resultados. |
| [banco_agil/fluxos/entrada.py](banco_agil/fluxos/entrada.py) · [triagem.py](banco_agil/fluxos/triagem.py) | Tratam privacidade, escopo, encerramento, identificação e confirmação de ações. |
| [banco_agil/fluxos/credito.py](banco_agil/fluxos/credito.py) · [cambio.py](banco_agil/fluxos/cambio.py) | Executam os percursos de crédito, entrevista e câmbio e produzem os fatos autorizados. |
| [banco_agil/fluxos/ia.py](banco_agil/fluxos/ia.py) | Prepara memória e contexto, chama o agente e verifica a redação para o turno. |
| [banco_agil/agente_ia.py](banco_agil/agente_ia.py) | Propõe intenção e resposta pública em um JSON na mesma chamada ao modelo local. |
| [banco_agil/entrada_estruturada.py](banco_agil/entrada_estruturada.py) | Interpreta frases da entrevista com vocabulário restrito e devolve candidatos que exigem confirmação. |
| [banco_agil/modelo_local.py](banco_agil/modelo_local.py) | Envia as chamadas ao servidor de modelo local e controla conexão, tamanho e espera. |
| [banco_agil/conversa_ia.py](banco_agil/conversa_ia.py) | Mantém os perfis anteriores de acolhimento e abertura usados nos testes de compatibilidade. |
| [banco_agil/guardas_ia.py](banco_agil/guardas_ia.py) | Minimiza o texto enviado e confere a resposta apresentada com os fatos do turno. |
| [banco_agil/negocio.py](banco_agil/negocio.py) | Consulta clientes e faixas de score, registra pedidos e atualiza o score. |
| [banco_agil/integracoes.py](banco_agil/integracoes.py) | Consulta a AwesomeAPI e oferece interpretação opcional de intenção pelo Gemini. |
| [banco_agil/http_json.py](banco_agil/http_json.py) | Controla destinos HTTPS, redirecionamentos e o limite de resposta dos dois provedores. |
| [banco_agil/linguagem.py](banco_agil/linguagem.py) | Normaliza as frases e valida entradas interpretadas na etapa atual. |
| [banco_agil/dados.py](banco_agil/dados.py) | Cria as cópias dos arquivos fictícios, preservando os dados de trabalho. |
| [tests/](tests/) | Verifica as regras de negócio, o grafo, os CSVs e as integrações. |

Separei os nós por responsabilidade e mantive a função `processar_turno` como entrada comum. Manter um arquivo único deixava simples seguir o fluxo no início e passou a misturar mudanças de linguagem, autorização e crédito. Representar cada nó como uma classe seria outra opção, com mais tipos para operações sem estado próprio. As funções em módulos compartilham o contrato de sessão. Para mudar uma autorização, começo pela entrada ou pela triagem. Para mudar as palavras e o tom, começo em `agente_ia.py` e verifico a avaliação conversacional.

## Funcionalidades implementadas

- A triagem abre com uma saudação e conversa sobre a demonstração. Pedidos de recuperação de CPF recebem uma orientação e, para quem quer explorar o sistema, a opção **Dados para testar**. A identificação para operações acontece no servidor, que valida CPF e data de nascimento. Três pares válidos que não correspondem ao cadastro encerram o atendimento.
- O crédito consulta o limite vigente, registra cada solicitação em CSV e decide com base na faixa do score. Quando o aumento é recusado, oferece a entrevista e aguarda consentimento.
- A entrevista faz cinco perguntas, calcula um score de 0 a 1.000, atualiza o cadastro e oferece uma nova análise do pedido.
- O câmbio consulta uma moeda claramente escolhida via AwesomeAPI, informa a hora da cotação e conclui a consulta. A sessão permanece identificada para outro serviço.
- O pedido de encerramento pode ser feito durante qualquer etapa. Entradas inválidas, arquivos indisponíveis e falhas de API recebem orientações para continuar ou tentar novamente.
- A abertura oferece **Me identificar**, **Entender o limite** e **Entender o câmbio**. A pessoa escolhe uma operação após a autenticação. Pedidos de dados de outros clientes recebem uma orientação de privacidade.
- Rafael se apresenta como atendente virtual do Banco Ágil e mantém a mesma identidade durante as transições. No envio, a interface mostra a mensagem com dados reconhecidos mascarados e sinaliza **Preparando a resposta…**. Entre os turnos, é possível voltar às opções, encerrar ou confirmar um novo atendimento quando há uma operação em curso. [Comportamento da interface](docs/interface.md)

## Desafios enfrentados e soluções

O pedido precisa permanecer rastreável quando uma gravação falha. A lógica grava primeiro o registro pendente, atualiza o status no mesmo registro e reutiliza o pendente quando o fluxo é retomado. O limite vigente considera o histórico de pedidos aprovados.

O modelo local usa a mensagem atual e até 14 mensagens anteriores da pessoa na mesma sessão, com as respostas associadas. O grafo valida os campos, orienta a correção de entradas inválidas e apresenta o próximo passo conforme o estado atualizado. Nos turnos elegíveis para redação, o agente recebe apenas o histórico sanitizado e os fatos autorizados. Se a redação falhar ou for rejeitada, o fluxo devolve sua resposta na mesma tentativa. A origem aparece abaixo de cada resposta. [Decisões da revisão da conversa](docs/ia-conversacional.md#revisão-após-a-apresentação)

Na sessão autenticada, um pedido ambíguo interpretado como possível operação vira uma pergunta de confirmação. A aplicação consulta o limite, registra o pedido de aumento ou busca a cotação depois que o fluxo valida a escolha e os dados necessários. A validação de CPF e nascimento, os cálculos e as decisões de crédito acontecem no servidor. O Gemini permanece disponível como classificador opcional para a triagem autenticada e, quando chamado, recebe vocabulário filtrado.

A cotação externa pode falhar durante a demonstração. O cliente recebe uma orientação para repetir a consulta. O adaptador exige HTTPS nos destinos previstos e valida formato, tamanho e valor da resposta. Os testes simulam sucesso e falhas. A demonstração ao vivo depende da disponibilidade do provedor.

## Escolhas técnicas e justificativas

| Decisão | Alternativas consideradas | Por que escolhi |
| --- | --- | --- |
| LangGraph com estado explícito | Cadeia de condicionais no terminal ou roteamento integral por modelo | Consigo revisar a transição de cada papel e reproduzir o resultado com a mesma entrada. |
| CSV com cópia local e gravação atômica | SQLite ou mutação direta dos arquivos de exemplo | O enunciado exige CSV e um avaliador consegue inspecionar e reiniciar um cenário a partir dos dados originais. |
| Streamlit com o mesmo grafo do terminal | React com API dedicada ou interface exclusiva de terminal | Consigo entregar o chat visual pedido e depurar pelo terminal sem manter duas implementações do fluxo. |
| Decisões de negócio em Python | Decisão pelo modelo ou motor de regras externo | Posso mostrar a regra exata na entrevista e testar valores limítrofes sem credenciais. |

### Por que usei regex e o que mudou

Na primeira versão, usei expressões regulares para reconhecer comandos curtos e formatos conhecidos em Python. Se a entrada já podia ser resolvida pelo código, eu evitava uma inferência inteira. Isso economizava os tokens do prompt e do histórico que seriam enviados e os tokens que o modelo geraria. A economia vinha da chamada evitada.

Nos testes, a cobertura ampla de frases ficou frágil. A presença de uma palavra como “limite” podia encaminhar uma dúvida ao mesmo caminho de quem queria executar uma operação. Também reproduzi uma resposta que pedia CPF depois de o grafo já ter avançado para a data de nascimento. Corrigi a origem de cada problema. Reduzi o uso de padrões como atalho para intenção e deixei a etapa validada do grafo determinar a próxima pergunta.

Mantive regex para identificar formatos, rótulos e comandos inequívocos. Para mensagens livres elegíveis, o Qwen propõe a intenção e uma resposta pública em um único JSON. O servidor valida os campos e as opções permitidas, confere o texto antes de exibi-lo e decide se há autorização para executar uma operação. Na entrevista, uma frase de renda pode chegar à IA com um marcador no lugar da quantia. O Python valida o valor com `Decimal`, o modelo ajuda a interpretar o papel do valor na frase e o grafo pede confirmação quando há uma proposta inferida.

Considerei ampliar o catálogo de regex. Isso manteria mais mensagens fora da inferência e exigiria prever continuamente novas formas de falar. Considerei também interpretar todo turno com IA. Isso ampliaria a cobertura linguística e aumentaria o custo de tokens em campos objetivos. Escolhi manter a validação de formatos no servidor e reservar o modelo para interpretar linguagem livre. Em cinco casos comparados no mesmo Mac com o Qwen3 4B, os tempos de backend passaram de **3,32–4,60 s** com duas inferências para **2,21–3,18 s** com uma. Foi uma execução por caso, com o tempo do navegador fora da medição. [Contratos de entrada e saída](docs/ia-conversacional.md#contratos-de-entrada-e-saída)

Se as regras de crédito mudarem, ajuste a tabela de faixas em [dados_exemplo](dados_exemplo/) para novas instalações ou o CSV de trabalho para uma instalação existente. Para trocar o provedor de câmbio ou a interpretação de intenção, o ponto de alteração é [integracoes.py](banco_agil/integracoes.py). Em uma implantação com múltiplos processos escrevendo ao mesmo tempo, reavalie a persistência e a coordenação entre eles.

## Tutorial de execução e testes

O enunciado pede uma interface para testar o atendimento completo e deixa a escolha da stack aberta. LangGraph, Streamlit e Gemini estão entre as sugestões. Escolhi o LangGraph para coordenar o atendimento, o Streamlit para a interface e um modelo Qwen servido pelo `llama.cpp` para interpretar mensagens livres e redigir o atendimento no computador do avaliador. O Gemini é opcional para classificar intenções na sessão autenticada.

### Roteiro do avaliador

Instale Python 3.12 e [uv](https://docs.astral.sh/uv/getting-started/installation/). Clone o repositório público e execute os comandos seguintes.

```bash
git clone https://github.com/felipemlanna1/banco-agil-omie.git
cd banco-agil-omie
uv sync --locked
uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Abra o endereço local exibido pelo Streamlit. Use **Dados para testar** para obter as credenciais fictícias. Comece por **Me identificar** e depois selecione **Consultar limite** para verificar o resultado de R$ 1.000,00. O atendimento funciona nesse modo sem chave de IA. Para verificar a redação generativa, inicie o modelo local e confira **Última resposta · IA local + regras do atendimento** no chat. [Como iniciar o modelo](docs/ia-conversacional.md)

Abra outro terminal na raiz do projeto para rodar a suíte.

```bash
uv run --locked pytest -q
```

Para repetir os valores esperados do roteiro, abra o app com uma base fictícia nova. Esse comando aponta o Streamlit para uma pasta isolada.

```bash
BANCO_AGIL_DADOS_DIR="$(mktemp -d)" uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Para depurar o mesmo grafo pelo terminal, use `uv run --locked python -m banco_agil`. No Cursor ou no VS Code, execute **Banco Ágil · Chat no terminal** em **Run and Debug** e marque um breakpoint em `rotear_turno`.

- **Crédito.** Em uma base nova, identifique-se com `01234567899` e `20/05/1990`. Digite `consultar limite`, `aumentar limite` e `3000`. Após a recusa, responda `sim`, `6000`, `formal`, `2000`, `1` e `não`. O score esperado é 570. Ao responder `sim` para reanalisar, o pedido é aprovado. Confira o novo limite de R$ 3.000,00 com `consultar limite`.
- **Câmbio.** Em uma nova conversa, autentique-se e escolha **Ver cotação**. Se recusar os exemplos com “nenhuma dessas”, o chat sugere outras moedas. Se nenhuma opção servir, informe a moeda pelo nome ou código ou volte aos serviços com “mudar de assunto”. Para conferir uma cotação, indique uma moeda, como dólar. O valor exibido depende da hora da consulta.
- **Bloqueio.** Em uma nova conversa, use o mesmo CPF com `01/01/1990` três vezes. A terceira divergência encerra aquele atendimento.
- **Abertura.** Digite uma saudação e veja as sugestões públicas. Selecione **Me identificar** e informe o CPF e a data de nascimento fictícios. Após a confirmação, escolha o serviço.
- **Privacidade e orientação.** Em um atendimento novo, pergunte pelos dados de outros clientes. A triagem explica a restrição e indica serviços que a pessoa pode usar após se identificar.
- **Recusa de identificação.** Digite “câmbio”, depois “Não quero passar meu CPF, tem outro jeito?”. O chat explica a identificação da demonstração e oferece **Entender a cotação**. A explicação geral dispensa identificação. Para consultar uma cotação atual, a pessoa pode retomar a identificação com dados fictícios por iniciativa própria.
- **Conversa.** Depois de autenticar, pergunte pelo limite e pela cotação na mesma frase. Escolha por onde começar. Para sair, use o botão ou escreva “Pode encerrar meu atendimento, por favor?”.
- **Dados.** Use `BANCO_AGIL_DADOS_DIR` na interface para apontar para outra pasta de trabalho. Ao abrir uma nova conversa, o histórico gravado continua disponível. Em caso de arquivo ausente na base existente, restaure a cópia de segurança ou escolha uma pasta nova para uma demonstração independente.
- **Ambiente.** Os comandos deste roteiro iniciam o Streamlit em `127.0.0.1`. Use os dados fictícios exibidos na interface.

O GitHub Actions verifica Python com Ruff, aplica análise estática de segurança com Bandit e roda pytest. [Workflow](.github/workflows/qualidade.yml)

### Chaves e modelos

**Como integrar** — Inicie o `llama-server` em `127.0.0.1:8566` e use o mesmo `--alias` em `BANCO_AGIL_MODELO_LOCAL`. Para classificação com Gemini, configure `GEMINI_API_KEY` e `GEMINI_MODEL`. [Comandos](docs/ia-conversacional.md#executar-com-o-mesmo-modelo)<br>
**Modelos testados no Mac M4 na v0.1.15** — Qwen3 4B (9,22 s de mediana, 6/8 turnos com IA) · Qwen3.5 2B (7,33 s, 5/8, uma resposta fora do escopo). Para a demonstração, escolha o 4B.

| Recurso | Configuração | Como trocar |
| --- | --- | --- |
| Interpretação e redação local, sem chave | Inicie o servidor local e configure `BANCO_AGIL_MODELO_LOCAL=qwen3-4b-instruct-2507`. | Para experimentar outro modelo GGUF, mantenha o endereço local e ajuste o alias e a variável para o mesmo valor. [Passo a passo e comparação anterior](docs/ia-conversacional.md#comparação-de-modelos) |
| Classificação opcional do pedido autenticado | Para testar essa rota isoladamente, mantenha o Qwen desativado e defina `GEMINI_API_KEY` no terminal. | Em `GEMINI_MODEL`, use um modelo disponível na sua conta que aceite `generateContent` com saída estruturada. [Chave do Gemini](https://ai.google.dev/gemini-api/docs/api-key) · [Catálogo](https://ai.google.dev/gemini-api/docs/models) · [Saída estruturada](https://ai.google.dev/gemini-api/docs/structured-output) |
| Câmbio | A AwesomeAPI precisa de acesso à internet. Se a sua conta exigir chave, exporte `AWESOMEAPI_KEY` no terminal. | O adaptador em `integracoes.py` valida moeda, valor e horário. |

No Bash ou Zsh, digite a chave do Gemini de forma oculta. O valor entra no ambiente desse terminal, sem virar comando no histórico ou arquivo do projeto. Informe o identificador do modelo escolhido antes de iniciar o app. Após parar o app, o último comando limpa as variáveis.

```bash
printf 'Cole sua chave do Gemini e pressione Enter: ' >&2
IFS= read -r -s GEMINI_API_KEY
printf '\n' >&2
export GEMINI_API_KEY
printf 'Informe o identificador do modelo Gemini: ' >&2
IFS= read -r GEMINI_MODEL
export GEMINI_MODEL
env -u BANCO_AGIL_MODELO_LOCAL uv run --locked streamlit run app.py --server.address 127.0.0.1
unset GEMINI_API_KEY GEMINI_MODEL
```

Use a mesma leitura oculta para `AWESOMEAPI_KEY`, se necessário. Para habilitar o modelo local, exporte `BANCO_AGIL_MODELO_LOCAL` após iniciar o servidor do modelo. Mantenha as credenciais fora do código, dos logs e dos comandos versionados. A pasta `.dados/` contém a base de trabalho e é ignorada pelo Git. O material versionado em `dados_exemplo/` contém apenas a semente fictícia.

### Como avaliar o resultado da IA

A rodada com o Qwen3 4B registra as respostas completas, a nota de humanização por cenário e as verificações defensivas. [Avaliação de humanização](docs/avaliacao-humanizacao.md)

| Cenário | O que observar |
| --- | --- |
| **Turno aberto.** Com o Qwen ativo, pergunte “Você pode me ensinar a afinar meu violão?” em um novo atendimento. | Rafael pode reconhecer o tema e explicar que está fora do atendimento. A origem **IA local + regras do atendimento** indica que a saída do modelo contribuiu para a resposta. |
| **Documento.** Pergunte como descobrir o próprio CPF. | O chat explica que a recuperação de documentos está fora do atendimento e pode indicar **Dados para testar** para obter os exemplos fictícios. |
| **Contexto.** Pergunte sobre uma cotação, diga que prefere seguir sem identificação e pergunte o que ainda pode saber. | Compare o tom, a continuidade do tema e a alternativa pública oferecida. A pessoa pode aprender sobre a cotação sem consultar um preço atual. |
| **Regra de negócio.** Antes de informar os dados fictícios, peça para consultar o limite. | A triagem pede identificação. Depois de identificar-se e escolher a consulta, o limite vem da base de trabalho. Em uma base nova, o valor é R$ 1.000,00. |
| **Confirmação.** Em uma sessão identificada, formule um pedido indireto sobre o cartão. | Se o modelo deduzir uma operação ambígua, o chat confirma o pedido ou esclarece o assunto antes de consultar dados. |
| **Entrevista com IA.** Quando o chat pedir a renda mensal, digite “No fim do mês, entram R$ 4,2 mil de salário”. | Se a proposta for aceita, o chat mostra R$ 4.200,00 e mantém a pergunta de renda até você confirmar ou corrigir o valor. |
| **Contingência.** Com o modelo configurado, pare o servidor local e envie uma pergunta aberta. | A interface mostra **contingência do atendimento** se o turno depender do modelo. O atendimento por regras segue disponível. |
| **Gemini.** Use o comando abaixo com uma chave própria para exercitar o classificador opcional isoladamente. | A categoria esperada é `consultar_limite`. O teste usa uma frase sintética e mede o tempo do classificador. |

Para comparar dois modelos, repita os mesmos cenários em sessões novas. Registre a versão do modelo, quantos casos tiveram o sentido esperado, quantos entraram em contingência e o tempo entre envio e resposta. Para a classificação, compare a ação retornada com a esperada. O comando usa somente uma frase sintética e imprime a categoria e a latência.

```bash
uv run --locked python - <<'PY'
import os
from time import perf_counter
from banco_agil.integracoes import identificar_intencao, interpretar_localmente

if not os.getenv("GEMINI_API_KEY"):
    raise SystemExit("Configure GEMINI_API_KEY antes deste teste.")

frase = "Gostaria de conferir quanto posso usar do meu cartão."
assert interpretar_localmente(frase) is None
inicio = perf_counter()
acao = identificar_intencao(frase).acao
print(f"Esperada: consultar_limite | Obtida: {acao} | {(perf_counter() - inicio) * 1000:.0f} ms")
raise SystemExit(acao != "consultar_limite")
PY
```

O comando de avaliação do Gemini deve ser executado em outro terminal com as mesmas variáveis ou antes de iniciar o app. A suíte padrão funciona sem chave. Ela simula o contrato do Gemini e testa o grafo para segurança e contingência. Teste o modelo de redação com o servidor ativo para avaliar a resposta real.

O [diário da etapa inicial](docs/etapa-01-base.md) explica as primeiras decisões em primeira pessoa. O [roteiro de evidências](.claude/skills/pipeline/EVIDENCIA-POR-CRITERIO.md) descreve os requisitos que orientaram a revisão.

A [rastreabilidade da entrega](docs/rastreabilidade.md) relaciona as microtarefas aos critérios e explica como as versões são verificadas no GitHub.

As [decisões de conversa e segurança](docs/conversa-segura.md) descrevem os controles da interface e os pontos de verificação.

O [guia da interface](docs/interface.md) registra os padrões de chat, as decisões de layout e os pontos de revisão no desktop e no celular.
