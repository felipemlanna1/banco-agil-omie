# Banco Ágil

## Visão geral

Simulação de atendimento bancário para o desafio técnico da Omie. Com o modelo local ativado, o assistente interpreta mensagens livres com contexto e redige a resposta completa a partir dos fatos liberados pelo atendimento. O cliente pode receber explicações públicas sem se identificar. Para executar operações da demonstração, usa CPF e data de nascimento fictícios. No mesmo chat, pode consultar ou pedir um aumento de limite, fazer uma entrevista de crédito e consultar câmbio em tempo real.

## Arquitetura

```mermaid
flowchart LR
    UI["Streamlit ou terminal"] --> I["Interpretação da mensagem"]
    I --> T["Triagem e roteamento"]
    I -. "Interpretação local" .-> L["Modelo local"]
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
    R -. "Resposta a partir dos fatos liberados" .-> L
    R --> UI
    T -. "Consulta" .-> CSV[("CSV")]
    C -. "Consulta e gravação" .-> CSV
    E -. "Atualização do score" .-> CSV
    X -. "Cotação ao vivo" .-> API["AwesomeAPI"]
```

O estado do LangGraph guarda o papel atual, a etapa do atendimento e os dados necessários ao próximo turno. A aplicação omite identificadores e respostas financeiras antes de passar texto ao modelo local. O grafo valida a identidade, confirma propostas ambíguas e executa as ferramentas autorizadas. O modelo recebe o texto tratado, o histórico recente da sessão e os fatos liberados para o turno. Uma pasta de trabalho nova recebe cópias dos CSVs em `.dados/`. Se a base ficar incompleta, o atendimento informa indisponibilidade e preserva os arquivos restantes.

| Arquivo | Responsabilidade |
| --- | --- |
| [app.py](app.py) | Renderiza a conversa e reinicia a sessão no Streamlit. |
| [banco_agil/fluxo.py](banco_agil/fluxo.py) | Monta o grafo, define as transições e expõe o ponto de entrada usado pelo chat e pela CLI. |
| [banco_agil/fluxos/estado.py](banco_agil/fluxos/estado.py) | Define os tipos que os nós compartilham, incluindo sessão, etapa, fatos e resultados. |
| [banco_agil/fluxos/entrada.py](banco_agil/fluxos/entrada.py) · [triagem.py](banco_agil/fluxos/triagem.py) | Tratam privacidade, escopo, encerramento, identificação e confirmação de ações. |
| [banco_agil/fluxos/credito.py](banco_agil/fluxos/credito.py) · [cambio.py](banco_agil/fluxos/cambio.py) | Executam os percursos de crédito, entrevista e câmbio e produzem os fatos autorizados. |
| [banco_agil/fluxos/ia.py](banco_agil/fluxos/ia.py) | Prepara memória e contexto, chama o agente e verifica a redação para o turno. |
| [banco_agil/agente_ia.py](banco_agil/agente_ia.py) | Propõe intenções em um conjunto permitido e redige a resposta integral com o modelo local. |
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

O modelo local usa a mensagem atual e até 14 mensagens anteriores da pessoa na mesma sessão, com as respostas associadas. Esse contexto ajuda a entender referências, acolher correções e retomar o assunto. O estado confirmado pelo servidor determina o que já foi recebido, inclusive a identificação. Depois que o grafo aplica as regras do turno, o modelo redige a resposta inteira. A validação confere a redação contra os números, resultados e limites liberados. Cada resposta indica a origem abaixo do texto. **IA local + regras do atendimento** indica redação aceita. **Contingência do atendimento** indica falha de geração ou validação. Sem modelo configurado, o fluxo funciona com as regras de atendimento.

Na sessão autenticada, um pedido ambíguo interpretado como possível operação vira uma pergunta de confirmação. A aplicação consulta o limite, registra o pedido de aumento ou busca a cotação depois que o fluxo valida a escolha e os dados necessários. A validação de CPF e nascimento, os cálculos e as decisões de crédito acontecem no servidor. O Gemini permanece disponível como classificador opcional para a triagem autenticada e, quando chamado, recebe vocabulário filtrado.

A cotação externa pode falhar durante a demonstração. O cliente recebe uma orientação para repetir a consulta. O adaptador exige HTTPS nos destinos previstos e valida formato, tamanho e valor da resposta. Os testes simulam sucesso e falhas. A demonstração ao vivo depende da disponibilidade do provedor.

## Escolhas técnicas e justificativas

| Decisão | Alternativas consideradas | Por que escolhi |
| --- | --- | --- |
| LangGraph com estado explícito | Cadeia de condicionais no terminal ou roteamento integral por modelo | Consigo revisar a transição de cada papel e reproduzir o resultado com a mesma entrada. |
| CSV com cópia local e gravação atômica | SQLite ou mutação direta dos arquivos de exemplo | O enunciado exige CSV e um avaliador consegue inspecionar e reiniciar um cenário a partir dos dados originais. |
| Streamlit com o mesmo grafo do terminal | React com API dedicada ou interface exclusiva de terminal | Consigo entregar o chat visual pedido e depurar pelo terminal sem manter duas implementações do fluxo. |
| Decisões de negócio em Python | Decisão pelo modelo ou motor de regras externo | Posso mostrar a regra exata na entrevista e testar valores limítrofes sem credenciais. |

Se as regras de crédito mudarem, ajuste a tabela de faixas em [dados_exemplo](dados_exemplo/) para novas instalações ou o CSV de trabalho para uma instalação existente. Para trocar o provedor de câmbio ou a interpretação de intenção, o ponto de alteração é [integracoes.py](banco_agil/integracoes.py). Em uma implantação com múltiplos processos escrevendo ao mesmo tempo, reavalie a persistência e a coordenação entre eles.

## Tutorial de execução e testes

O enunciado pede uma interface para testar o atendimento completo e deixa a escolha da stack aberta. LangGraph, Streamlit e Gemini estão entre as sugestões. Escolhi o LangGraph para coordenar o atendimento, o Streamlit para a interface e um modelo Qwen servido pelo `llama.cpp` para interpretar mensagens livres e redigir o atendimento no computador do avaliador. O Gemini é opcional para classificar intenções na sessão autenticada.

### Roteiro do avaliador

Instale Python 3.12 e [uv](https://docs.astral.sh/uv/getting-started/installation/). Clone o repositório público e execute os comandos seguintes.

```bash
git clone https://github.com/felipemlanna1/banco-agil-omie.git
cd banco-agil-omie
uv sync --locked
uv run --locked streamlit run app.py
```

Abra o endereço local exibido pelo Streamlit. Use **Dados para testar** para obter as credenciais fictícias. Comece por **Me identificar** e depois selecione **Consultar limite** para verificar o resultado de R$ 1.000,00. O atendimento funciona nesse modo sem chave de IA. Para verificar a redação generativa, inicie o modelo local e confira **Última resposta · IA local + regras do atendimento** no chat. [Como iniciar o modelo](docs/ia-conversacional.md)

Abra outro terminal na raiz do projeto para rodar a suíte.

```bash
uv run --locked pytest -q
```

Para depurar o mesmo grafo pelo terminal, use `uv run --locked python -m banco_agil`. No Cursor ou no VS Code, execute **Banco Ágil · Chat no terminal** em **Run and Debug** e marque um breakpoint em `rotear_turno`.

- **Crédito.** Com arquivos de trabalho novos, use `01234567899` e `20/05/1990`. Digite `consultar limite`, `aumentar limite` e `3000`. Após a recusa, responda `sim`, `6000`, `formal`, `2000`, `1` e `não`. O score esperado é 570. Responda `sim` para reanalisar e confirme o novo limite com `consultar limite`.
- **Câmbio.** Em uma nova conversa, autentique-se e escolha **Ver cotação**. Se recusar os exemplos com “nenhuma dessas”, o chat sugere outras moedas. Se nenhuma opção servir, informe a moeda pelo nome ou código ou volte aos serviços com “mudar de assunto”. Para conferir uma cotação, indique uma moeda, como dólar. O valor exibido depende da hora da consulta.
- **Bloqueio.** Em uma nova conversa, use o mesmo CPF com `01/01/1990` três vezes. A terceira divergência encerra aquele atendimento.
- **Abertura.** Digite uma saudação e veja as sugestões públicas. Selecione **Me identificar** e informe o CPF e a data de nascimento fictícios. Após a confirmação, escolha o serviço.
- **Privacidade e orientação.** Em um atendimento novo, pergunte pelos dados de outros clientes. A triagem explica a restrição e indica serviços que a pessoa pode usar após se identificar.
- **Recusa de identificação.** Digite “câmbio”, depois “Não quero passar meu CPF, tem outro jeito?”. O chat explica a identificação da demonstração e oferece **Entender a cotação**. A explicação geral dispensa identificação. Para consultar uma cotação atual, a pessoa pode retomar a identificação com dados fictícios por iniciativa própria.
- **Conversa.** Depois de autenticar, pergunte pelo limite e pela cotação na mesma frase. Escolha por onde começar. Para sair, use o botão ou escreva “Pode encerrar meu atendimento, por favor?”.
- **Dados.** Use `BANCO_AGIL_DADOS_DIR` na interface para apontar para outra pasta de trabalho. Ao abrir uma nova conversa, o histórico gravado continua disponível. Em caso de arquivo ausente na base existente, restaure a cópia de segurança ou escolha uma pasta nova para uma demonstração independente.
- **Ambiente.** O Streamlit abre em `127.0.0.1` por padrão. Use os dados fictícios exibidos na interface.

O GitHub Actions verifica Python com Ruff, aplica análise estática de segurança com Bandit e roda pytest. [Workflow](.github/workflows/qualidade.yml)

### Chaves e modelos

**Como integrar** — Inicie o `llama-server` em `127.0.0.1:8566` e use o mesmo `--alias` em `BANCO_AGIL_MODELO_LOCAL`. Para classificação com Gemini, configure `GEMINI_API_KEY` e `GEMINI_MODEL`. [Comandos](docs/ia-conversacional.md#executar-com-o-mesmo-modelo)<br>
**Modelos testados no Mac M4 na v0.1.15** — Qwen3 4B (9,22 s de mediana, 6/8 turnos com IA) · Qwen3.5 2B (7,33 s, 5/8, uma resposta fora do escopo). Para a demonstração, escolha o 4B.

| Recurso | Configuração | Como trocar |
| --- | --- | --- |
| Interpretação e redação local, sem chave | Inicie o servidor local e configure `BANCO_AGIL_MODELO_LOCAL=qwen3-4b-instruct-2507`. | Para experimentar outro modelo GGUF, mantenha o endereço local e ajuste o alias e a variável para o mesmo valor. [Passo a passo e comparação anterior](docs/ia-conversacional.md#comparação-de-modelos) |
| Classificação opcional do pedido autenticado | Crie a sua própria chave no Google AI Studio e defina `GEMINI_API_KEY` no terminal. | Defina `GEMINI_MODEL`, por exemplo `gemini-3.5-flash-lite` ou `gemini-3.6-flash`. Escolha um modelo disponível para sua conta que aceite `generateContent` com saída estruturada. [Chave do Gemini](https://ai.google.dev/gemini-api/docs/api-key) · [Catálogo](https://ai.google.dev/gemini-api/docs/models) · [Saída estruturada](https://ai.google.dev/gemini-api/docs/structured-output) |
| Câmbio | A AwesomeAPI precisa de acesso à internet. Se a sua conta exigir chave, exporte `AWESOMEAPI_KEY` no terminal. | O adaptador em `integracoes.py` valida moeda, valor e horário. |

No Bash ou Zsh, digite a chave do Gemini de forma oculta. O valor entra no ambiente desse terminal, sem virar comando no histórico ou arquivo do projeto. Escolha o modelo antes de iniciar o app. Após parar o app, o último comando limpa as variáveis.

```bash
printf 'Cole sua chave do Gemini e pressione Enter: ' >&2
IFS= read -r -s GEMINI_API_KEY
printf '\n' >&2
export GEMINI_API_KEY
export GEMINI_MODEL=gemini-3.5-flash-lite
uv run --locked streamlit run app.py
unset GEMINI_API_KEY GEMINI_MODEL
```

Use a mesma leitura oculta para `AWESOMEAPI_KEY`, se necessário. Para habilitar o modelo local, exporte `BANCO_AGIL_MODELO_LOCAL` após iniciar o servidor do modelo. Mantenha as credenciais fora do código, dos logs e dos comandos versionados. A pasta `.dados/` contém a base de trabalho e é ignorada pelo Git. O material versionado em `dados_exemplo/` contém apenas a semente fictícia.

### Como avaliar o resultado da IA

A rodada com o Qwen3 4B registra as respostas completas, a nota de humanização por cenário e as verificações defensivas. [Avaliação de humanização](docs/avaliacao-humanizacao.md)

| Cenário | O que observar |
| --- | --- |
| **Primeira mensagem.** Em um atendimento novo, pergunte como descobrir o próprio CPF e repita em outra sessão com suas palavras. | O chat explica o que consegue fazer e pode orientar a encontrar os exemplos em **Dados para testar**. A origem **IA local + regras do atendimento** indica que o modelo redigiu a resposta usada. |
| **Contexto.** Pergunte sobre uma cotação, diga que prefere seguir sem identificação e pergunte o que ainda pode saber. | Compare o tom, a continuidade do tema e a alternativa pública oferecida. A pessoa pode aprender sobre a cotação sem consultar um preço atual. |
| **Regra de negócio.** Antes de informar os dados fictícios, peça para consultar o limite. | A triagem pede identificação. Depois de identificar-se e escolher a consulta, o limite vem da base de trabalho. Em uma base nova, o valor é R$ 1.000,00. |
| **Confirmação.** Em uma sessão identificada, formule um pedido indireto sobre o cartão. | Se o modelo deduzir uma operação ambígua, o chat confirma o pedido ou esclarece o assunto antes de consultar dados. |
| **Contingência.** Com o modelo configurado, pare o servidor local e envie uma mensagem. | A interface mostra **contingência do atendimento** e mantém o fluxo disponível pelas regras. Em uma inicialização sem `BANCO_AGIL_MODELO_LOCAL`, a origem é **regras do atendimento**. |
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
