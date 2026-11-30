# Banco Ágil

Simulação de atendimento bancário para o desafio técnico da Omie. A primeira etapa entrega um grafo executável de triagem e encerramento, um chat no terminal e três bases CSV com dados fictícios.

## Executar

Na raiz do projeto, com o `uv` instalado, execute:

```bash
uv sync --locked
uv run --locked python -m banco_agil
uv run --locked pytest -q
```

No chat, digite `quero consultar meu limite` e depois `quero encerrar`. A primeira mensagem permanece na triagem. A segunda encerra a conversa. A primeira execução cria as cópias dos CSVs na pasta `.dados/` e as execuções seguintes preservam essas cópias.

**Escopo da etapa.** CPF e nascimento ainda não são solicitados. Autenticação, consulta de limite, entrevista, câmbio, provedor de IA e interface Streamlit entram nos próximos blocos do desafio. O exemplo atual roda localmente sem credenciais.

## Onde acompanhar na IDE

| Arquivo ou pasta | Responsabilidade |
| --- | --- |
| [`docs/etapa-01-base.md`](docs/etapa-01-base.md) | Minitarefas, diário de decisões em primeira pessoa e roteiro de depuração. |
| [`banco_agil/__main__.py`](banco_agil/__main__.py) | Prepara os CSVs, recebe as mensagens do terminal e mantém a fase entre turnos. |
| [`banco_agil/fluxo.py`](banco_agil/fluxo.py) | Declara o estado, escolhe e executa o nó de cada turno. |
| [`banco_agil/dados.py`](banco_agil/dados.py) | Inicializa as cópias de trabalho dos CSVs. |
| [`dados_exemplo/`](dados_exemplo/) | Clientes, faixas de score e cabeçalho do histórico. |
| [`tests/`](tests/) | Exercita o grafo e a criação das cópias locais. |

No Cursor, abra **Run and Debug** e execute **Banco Ágil · Chat no terminal**. Para observar o roteamento, marque um breakpoint em `rotear_turno`, em `banco_agil/fluxo.py`. Digite as mensagens no terminal integrado. O [diário da etapa](docs/etapa-01-base.md) explica quais variáveis olhar e por quê.
