# Banco Ágil

## Visão geral

Simulação de atendimento bancário para o desafio técnico da Omie. O cliente pode começar com uma saudação ou uma pergunta sobre a demonstração. Com o modelo local ativado, o assistente redige respostas às saudações e mensagens abertas considerando a última troca pública. Para usar os serviços, o cliente se identifica com CPF e data de nascimento fictícios. No mesmo chat, pode consultar ou pedir um aumento de limite, fazer uma entrevista de crédito e consultar câmbio em tempo real.

## Arquitetura

```mermaid
flowchart LR
    UI["Streamlit ou terminal"] --> T["Triagem"]
    T --> P["Conversa pública"]
    P -. "Redação opcional" .-> L["Modelo local"]
    T --> C["Crédito"]
    T --> X["Câmbio"]
    C --> E["Entrevista"]
    E --> C
    T --> F["Encerramento"]
    C --> F
    E --> F
    X --> F
    T -. "Consulta" .-> CSV[("CSV")]
    C -. "Consulta e gravação" .-> CSV
    E -. "Atualização do score" .-> CSV
    X -. "Cotação ao vivo" .-> API["AwesomeAPI"]
```

O estado do LangGraph guarda o papel atual, a etapa do atendimento e os dados necessários ao próximo turno. A interface envia uma mensagem por vez e guarda o estado retornado. Uma pasta de trabalho nova recebe cópias dos CSVs em `.dados/`. Se a base de trabalho ficar incompleta, o atendimento informa indisponibilidade e preserva os arquivos restantes.

| Arquivo | Responsabilidade |
| --- | --- |
| [app.py](app.py) | Renderiza a conversa e reinicia a sessão no Streamlit. |
| [banco_agil/fluxo.py](banco_agil/fluxo.py) | Define o estado, o roteamento e as ações de cada papel. |
| [banco_agil/conversa_ia.py](banco_agil/conversa_ia.py) | Redige a conversa pública com um modelo local e limita o conteúdo enviado e recebido. |
| [banco_agil/negocio.py](banco_agil/negocio.py) | Consulta clientes e faixas de score, registra pedidos e atualiza o score. |
| [banco_agil/integracoes.py](banco_agil/integracoes.py) | Consulta a AwesomeAPI e oferece interpretação opcional de intenção pelo Gemini. |
| [banco_agil/http_json.py](banco_agil/http_json.py) | Controla destinos HTTPS, redirecionamentos e o limite de resposta dos dois provedores. |
| [banco_agil/linguagem.py](banco_agil/linguagem.py) | Normaliza as frases e valida entradas interpretadas na etapa atual. |
| [banco_agil/dados.py](banco_agil/dados.py) | Cria as cópias dos arquivos fictícios, preservando os dados de trabalho. |
| [tests/](tests/) | Verifica as regras de negócio, o grafo, os CSVs e as integrações. |

## Funcionalidades implementadas

- A triagem abre com uma saudação e conversa sobre a demonstração. Para seguir com um pedido, coleta o CPF, pede a data de nascimento e valida o par. Três pares válidos que não correspondem ao cadastro encerram o atendimento.
- O crédito consulta o limite vigente, registra cada solicitação em CSV e decide com base na faixa do score. Quando o aumento é recusado, oferece a entrevista e aguarda consentimento.
- A entrevista faz cinco perguntas, calcula um score de 0 a 1.000, atualiza o cadastro e oferece uma nova análise do pedido.
- O câmbio consulta uma moeda claramente escolhida via AwesomeAPI, informa a hora da cotação e encerra o atendimento.
- O pedido de encerramento pode ser feito durante qualquer etapa. Entradas inválidas, arquivos indisponíveis e falhas de API recebem orientações para continuar ou tentar novamente.
- A interface mantém a identidade **Assistente virtual** durante as transições. Atalhos aparecem após autenticar. É possível voltar às opções, encerrar ou confirmar um novo atendimento quando há uma operação em curso.

## Desafios enfrentados e soluções

O pedido precisa permanecer rastreável quando uma gravação falha. A lógica grava primeiro o registro pendente, atualiza o status no mesmo registro e reutiliza o pendente quando o fluxo é retomado. O limite vigente considera o histórico de pedidos aprovados.

Na abertura, o nó de conversa pública pode redigir uma resposta por meio de um modelo de linguagem local. O nó passa a mensagem atual e, quando disponível, a última troca pública sem campos de identificação. O modelo devolve apenas texto. O chat indica se a última mensagem veio de IA local ou das regras de atendimento. A ausência do modelo, falhas de conexão e saídas inválidas acionam a mensagem de contingência.

Para executar uma operação, o texto livre precisa virar uma intenção. O roteador interpreta localmente os casos conhecidos. Se configurado, o Gemini recebe um vocabulário filtrado na triagem autenticada e sugere somente a ação. Uma sugestão de câmbio leva a uma pergunta pela moeda. CPF, nascimento, respostas financeiras, cálculo de score e decisão de crédito ficam no fluxo determinístico.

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

Instale Python 3.12 e [uv](https://docs.astral.sh/uv/getting-started/installation/). Na raiz do projeto, execute:

```bash
uv sync --locked
uv run --locked streamlit run app.py
uv run --locked pytest -q
```

Para depurar o mesmo grafo pelo terminal, use `uv run --locked python -m banco_agil`. No Cursor ou no VS Code, execute **Banco Ágil · Chat no terminal** em **Run and Debug** e marque um breakpoint em `rotear_turno`.

- **Crédito.** Com arquivos de trabalho novos, use `01234567899` e `20/05/1990`. Digite `consultar limite`, `aumentar limite` e `3000`. Após a recusa, responda `sim`, `6000`, `formal`, `2000`, `1` e `não`. O score esperado é 570. Responda `sim` para reanalisar e confirme o novo limite com `consultar limite`.
- **Câmbio.** Em uma nova conversa, autentique-se e digite `cotação do dólar`. O valor exibido depende da hora da consulta.
- **Bloqueio.** Em uma nova conversa, use o mesmo CPF com `01/01/1990` três vezes. A terceira divergência encerra aquele atendimento.
- **Abertura.** Digite uma saudação ou pergunte quais serviços estão disponíveis. A mensagem fica no histórico e a resposta explica como o chat pode ajudar. Em seguida, peça seu limite e veja em que momento a identificação é necessária.
- **Conversa.** Depois de autenticar, pergunte pelo limite e pela cotação na mesma frase. Escolha por onde começar. Para sair, use o botão ou escreva “Pode encerrar meu atendimento, por favor?”.
- **Dados.** Use `BANCO_AGIL_DADOS_DIR` na interface para apontar para outra pasta de trabalho. Ao abrir uma nova conversa, o histórico gravado continua disponível. Em caso de arquivo ausente na base existente, restaure a cópia de segurança ou escolha uma pasta nova para uma demonstração independente.
- **Chaves opcionais.** Use `AWESOMEAPI_KEY` para autenticar sua conta de câmbio e `GEMINI_API_KEY` para habilitar a interpretação opcional. `GEMINI_MODEL` permite selecionar o modelo. A demonstração local pode ser feita sem essas chaves. O câmbio precisa de acesso à internet.
- **Redação por IA.** Inicie o servidor local e configure `BANCO_AGIL_MODELO_LOCAL` conforme o [guia da conversa com IA](docs/ia-conversacional.md). A geração local pode ser demonstrada sem chave de API.
- **Ambiente.** O Streamlit abre em `127.0.0.1` por padrão. Use os dados fictícios exibidos na interface.

O GitHub Actions verifica Python com Ruff, aplica análise estática de segurança com Bandit e roda pytest. [Workflow](.github/workflows/qualidade.yml)

O [diário da etapa inicial](docs/etapa-01-base.md) explica as primeiras decisões em primeira pessoa. O [roteiro de evidências](.claude/skills/pipeline/EVIDENCIA-POR-CRITERIO.md) descreve os requisitos que orientaram a revisão.

A [rastreabilidade da entrega](docs/rastreabilidade.md) relaciona as microtarefas aos critérios e explica como as versões são verificadas no GitHub.

As [decisões de conversa e segurança](docs/conversa-segura.md) descrevem os controles da interface e os pontos de verificação.

O [guia da interface](docs/interface.md) registra os padrões de chat, as decisões de layout e os pontos de revisão no desktop e no celular.
