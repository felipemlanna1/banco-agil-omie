# Etapa 1 — Base do Banco Ágil

Eu dividi a base em sete minitarefas. Cada uma entrega algo que consigo localizar, executar ou verificar antes de passar adiante.

| Minitarefa | Onde revisar | Evidência |
| --- | --- | --- |
| 1. Ambiente reproduzível | `pyproject.toml`, `.python-version`, `uv.lock` | `uv sync --locked` instala as versões registradas. |
| 2. Contratos de dados | `dados_exemplo/` | Cliente fictício, três faixas cobrindo 0–1000 e histórico vazio. |
| 3. Cópias locais | `banco_agil/dados.py`, `.gitignore` | Um segundo início preserva qualquer edição feita em `.dados/`. |
| 4. Grafo de um turno | `banco_agil/fluxo.py` | Um teste executa triagem e outro encerra. |
| 5. Entrada executável | `banco_agil/__main__.py` | `uv run --locked python -m banco_agil` abre o chat. |
| 6. Depuração na IDE | `.vscode/settings.json`, `.vscode/launch.json` | A configuração aponta para a `.venv` e inicia o mesmo chat no terminal integrado. |
| 7. Verificação | `tests/`, `README.md` | `uv run --locked pytest -q` roda os testes a partir da raiz. |

## 1. Ambiente reproduzível

Escolhi **Python 3.12 e `uv`** para ter um ambiente isolado e repetir a mesma instalação na minha máquina e na de quem avalia. Considerei `venv` com `pip`, que é familiar e pode fixar versões em um `requirements.txt`, Poetry, que reúne gestão de dependências e empacotamento, e Conda, que também ajuda quando há dependências nativas fora do Python. Para esta aplicação, um comando com `uv` sincroniza o ambiente a partir do lockfile e atende ao que eu preciso. [Estrutura de projeto no uv](https://docs.astral.sh/uv/concepts/projects/layout/)

| Arquivo | O que eu configurei | Quando e por que eu mudaria |
| --- | --- | --- |
| `pyproject.toml` | Identidade do projeto, versão mínima do Python e dependências. `langgraph` roda o aplicativo. `pytest` fica no grupo de desenvolvimento. Em `pythonpath` incluí a raiz para que o comando `pytest` encontre o código local. | Quando eu integrar uma biblioteca, como Streamlit, usarei `uv add streamlit`. Uma ferramenta só de desenvolvimento entra com `uv add --dev`. Se o projeto virar um pacote instalável, revisarei `pythonpath` para testar o pacote instalado. |
| `.python-version` | Python 3.12 como versão local do projeto. O campo `requires-python` do `pyproject.toml` declara o requisito de compatibilidade. | Se eu adotar uma versão mais nova na equipe, mudo a referência local e rodo toda a suíte. Se a versão mínima também subir, ajusto `requires-python`. |
| `uv.lock` | Versões resolvidas das dependências diretas e indiretas. O `uv` gera este arquivo e eu o versiono com o projeto. | Quando eu adicionar ou atualizar uma biblioteca, deixo o `uv` regenerá-lo. Para atualizar uma dependência específica, posso usar `uv lock --upgrade-package NOME` e revisar o diff. |

## 2. Contratos dos CSVs

Escolhi **CSV simples** porque os arquivos fazem parte da entrega e consigo inspecionar cada registro na IDE. Pensei em JSON, que acomodaria objetos aninhados, Excel, que facilita revisão manual por planilha, e SQLite com exportação, que daria transações e exigiria manter a exportação para estes mesmos CSVs. Eu reconsideraria SQLite se a aplicação ganhasse múltiplos processos escrevendo dados ou precisasse de pesquisas mais complexas.

| Arquivo | O que eu coloquei | Quando e por que eu mudaria |
| --- | --- | --- |
| `clientes.csv` | CPF como texto de 11 dígitos, nascimento em `AAAA-MM-DD`, limite inicial e score. O cliente de demonstração tem CPF `01234567899`, nascimento `1990-05-20`, limite `1000.00` e score `350`. | Para incluir novos cenários de demonstração. Se a etapa de autenticação passar a exigir dígitos verificadores válidos, vou rever as fixtures e seus testes. Os identificadores atuais têm dígitos verificadores inválidos de propósito. |
| `score_limite.csv` | Os intervalos inclusivos `0–399`, `400–699` e `700–1000` e os respectivos tetos `1500.00`, `4000.00` e `8000.00`. | Se a política de crédito simulada mudar. Vou ajustar dados e testes de fronteira em conjunto. |
| `solicitacoes_aumento_limite.csv` | Apenas o cabeçalho exigido. O histórico começa vazio. | Só alteraria o cabeçalho se o contrato da entrega mudasse. Ao testar uma solicitação, vou inspecionar a cópia em `.dados/`. |

O zero inicial do CPF do exemplo deixa visível por que o documento deve ser tratado como texto. O valor `1000.00` está no formato de arquivo. A conversão para `Decimal` e a exibição como R$ 1.000,00 vêm com as regras de crédito.

## 3. Cópias que preservam a demonstração

Eu decidi versionar as sementes em `dados_exemplo/` e executar o projeto com cópias em `.dados/`. Considerei escrever direto nas sementes, preparar cópias manualmente e criar uma base nova a cada execução. A cópia automática preserva o cenário compartilhado, reduz passos de instalação e mantém as mudanças da sessão disponíveis para conferência depois do chat.

Em `preparar_dados`, crio a pasta local e identifico os arquivos ausentes. Copio cada exemplo para um arquivo temporário completo e só então publico seu nome final. `hardlink_to` conecta o nome final à cópia temporária no mesmo sistema de arquivos. Se outra execução já criou o mesmo CSV, recebo `FileExistsError` e sigo adiante preservando aquela cópia. Quando a pasta temporária é limpa, a cópia publicada continua acessível pelo nome em `.dados/`. Eu revisaria esse mecanismo se a pasta fosse para um sistema de arquivos sem suporte a hard links ou se a aplicação passasse a usar armazenamento remoto.

O `.gitignore` faz o Git ignorar a `.venv`, a `.dados`, os caches e os arquivos `.env`. Eu o atualizaria quando uma ferramenta passasse a gerar novos arquivos locais ou quando uma integração introduzisse uma nova convenção para segredos. Ao mudar uma semente, posso conferir a nova versão em uma pasta de teste vazia. A cópia de trabalho existente continua sendo minha base para a execução em curso.

## 4. LangGraph e o estado de um turno

Escolhi **LangGraph `StateGraph`** porque posso mostrar quais caminhos são permitidos e testar cada transição com uma entrada simples. Considerei três opções:

| Alternativa | Quando eu consideraria |
| --- | --- |
| Google ADK com grafo | Se o projeto já usasse o executor, as sessões e as ferramentas do ecossistema Google. [Grafos no ADK](https://adk.dev/graphs/) |
| CrewAI Flows | Se a equipe modelasse o trabalho com eventos e já tivesse ferramentas organizadas em Crews. [CrewAI Flows](https://docs.crewai.com/en/concepts/flows) |
| Máquina de estados em Python puro | Se o fluxo continuasse muito pequeno ou se reduzir dependências fosse o principal critério. Eu teria de montar a execução e o registro das transições. |

Eu optei pelo LangGraph porque a direção do fluxo em `START → roteador → nó → END` fica declarada em um lugar. Quando houver triagem, crédito, entrevista e câmbio, conseguirei evoluir esse mesmo ponto de entrada. [Graph API do LangGraph](https://docs.langchain.com/oss/python/langgraph/graph-api)

```mermaid
flowchart LR
    inicio[START] --> roteador{rotear_turno}
    roteador -->|conversa já encerrada| encerrada[ja_encerrado]
    roteador -->|pedido de saída| encerrar[encerrar]
    roteador -->|outros casos| triagem[triagem]
    encerrada --> fim[END]
    encerrar --> fim
    triagem --> fim
```

| Trecho | O que eu fiz | Quando e por que eu mudaria |
| --- | --- | --- |
| `Fase`, `EstadoTurno`, `ResultadoTurno` | `Fase` dá nomes fixos às etapas. Os dois `TypedDict` descrevem as informações que entram no grafo e que voltam para a interface. `resposta` pode faltar durante a entrada e é obrigatória na saída. | Ao pedir CPF e nascimento em turnos separados, adicionarei o estado necessário à triagem e ajustarei a passagem desse estado entre turnos. |
| `rotear_turno` | Se a sessão já fechou, seleciono `ja_encerrado`. Se a frase, depois de normalizada, é um pedido conhecido de saída, seleciono `encerrar`. O restante segue para `triagem`. | Quando houver autenticação, vou incluir as transições autorizadas. Para aceitar uma nova frase de saída, mudo `PEDIDOS_DE_SAIDA` e cubro a frase em teste. |
| Nós e `compile()` | Registrei três funções como nós. As arestas ligam a entrada ao roteador e cada nó ao fim do processamento. Compilo o grafo uma vez e invoco para cada mensagem. | Ao introduzir um agente, registro o nó e especifico quando ele pode rodar. Ao trocar uma frase de resposta, edito a função daquele nó. |
| `processar_turno` | Centralizei o contrato da interface. Recebo a mensagem e a fase atual, e devolvo a fase seguinte e a resposta. | Quando a interface precisar preservar mais campos do atendimento, amplio o resultado e adapto o terminal e a UI em conjunto. |

`END` significa que o grafo concluiu **aquele turno**. `Fase.ENCERRADO` significa que a conversa terminou. O terminal usa esse segundo valor para decidir se deve pedir outra mensagem.

## 5. Terminal como primeira interface

Eu escolhi `python -m banco_agil` para exercitar o mesmo fluxo que vou conectar ao Streamlit. Considerei começar pela tela em Streamlit, fazer somente um script com mensagens fixas ou executar em notebook. O terminal permite digitar qualquer mensagem, acompanhar o estado e depurar cada turno com poucas linhas de código. Eu usarei Streamlit quando começar o fluxo de autenticação pela tela.

Em `__main__.py`, `main()` localiza os CSVs pela pasta do projeto, prepara as cópias e passa uma mensagem vazia para gerar a saudação. O `while` lê uma mensagem, entrega a fase anterior a `processar_turno` e imprime a resposta. Se eu pressionar `Ctrl+C` ou fechar a entrada, encaminho `sair` por esse mesmo fluxo. Se eu mudar o diretório dos dados, ajusto os caminhos usados para inicializar as cópias. Se eu mudar a interface, ligo a nova entrada ao mesmo contrato de turno. O `__init__.py` identifica `banco_agil` como pacote e guarda sua descrição.

## 6. Depuração na IDE

Eu deixei uma configuração de **Run and Debug** para repetir o exercício com breakpoints. Considerei rodar no terminal com `pdb`, executar com prints temporários ou configurar o depurador manualmente a cada instalação. A configuração versionada aponta para o mesmo módulo usado pelo comando do README e traz uma referência compartilhada para a pasta `.venv`.

| Arquivo | O que significa | Quando eu mudaria |
| --- | --- | --- |
| `.vscode/settings.json` | `python.defaultInterpreterPath` sugere o Python da `.venv` criada pelo `uv`. | Se a equipe decidir usar outro ambiente. Para mudar só minha máquina depois de selecionar um interpretador, uso **Python: Select Interpreter** na IDE. |
| `.vscode/launch.json` | `module` equivale a `python -m banco_agil`. `cwd` começa na raiz do repo. `console` habilita o terminal integrado para digitar. `justMyCode` prioriza os arquivos da aplicação ao depurar. | Se eu adicionar uma forma de iniciar o Streamlit pelo depurador, incluo uma configuração com seu módulo e argumentos. Se eu precisar investigar internals de uma biblioteca, posso mudar `justMyCode`. |

[Configuração do depurador Python](https://code.visualstudio.com/docs/python/debugging) · [Configurações do interpretador](https://code.visualstudio.com/docs/python/settings-reference)

## 7. Testes e ponto de partida no Git

Escolhi **pytest com casos pequenos** para verificar o contrato de turno e a cópia dos CSVs diretamente. Considerei testes só manuais, que vou usar na demonstração, `unittest`, que oferece testes com a biblioteca padrão, e testes só pela interface, que farão sentido para cobrir a experiência quando a UI estiver pronta. Pytest me permite usar arquivos temporários e repetir as verificações automaticamente. Vou adicionar casos novos quando o comportamento mudar e registrar os comandos de execução no README.

Inicializei um Git local para revisar cada etapa por diff. Quando eu concluir outro bloco, consigo comparar as mudanças com esta base e registrar o motivo no diário.

## Exercício para acompanhar linha a linha

1. Marque um breakpoint na primeira condição de `rotear_turno` e inicie **Banco Ágil · Chat no terminal**. A primeira parada deve mostrar `mensagem` vazia e `fase` igual a `triagem`. Continue a execução e veja a saudação no terminal.
2. Digite `quero consultar meu limite`. Antes de avançar, diga qual ramo vai rodar e inspecione o campo `mensagem`. Continue e confira que a fase segue como `triagem`.
3. Digite `  QUERO ENCERRAR!  `. Avance até a linha que normaliza a mensagem e veja que ela vira `quero encerrar`. Depois que o nó roda, o `while` recebe `encerrado` e termina.
4. Como alteração pequena, inclua `até logo` em `PEDIDOS_DE_SAIDA` e adicione essa frase aos casos parametrizados em `tests/test_fluxo.py`. Preveja o resultado e rode `uv run --locked pytest -q`.
