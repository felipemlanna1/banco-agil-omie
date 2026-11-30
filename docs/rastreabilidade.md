# Rastreabilidade da entrega

A versão usada no pacote de 24 evidências é [v0.1.2](https://github.com/felipemlanna1/banco-agil-omie/releases/tag/v0.1.2), commit `7b4ef452910ffe7d3242134b22d1a1e35b0853a2`. A publicação foi autorizada e a versão foi clonada sem credenciais. Compare a tag com a revisão aberta antes de atribuir uma gravação a uma versão mais nova.

## Como trabalhei

Desenvolvi o código do Banco Ágil em uma cópia isolada com agentes Codex, em paralelo por fluxo, persistência e interface. Registrei o backlog em 32 cartões. Usei **OMIE-33** para auditar a primeira versão integrada no Pipeline Studio e **OMIE-34** para auditar o commit que corrigiu os dois comportamentos encontrados pelo QA. Cada cartão histórico mantém seu próprio estado de execução. Os IDs abaixo cruzam o trabalho de produto com a matriz de aceite.

| Decisão | Alternativas consideradas | Por que optei por ela |
| --- | --- | --- |
| Auditar uma versão integrada | Executar novamente as 32 implementações ou revisar cada arquivo manualmente fora do Studio | A versão integrada torna rastreáveis o fluxo entre agentes, as gravações, os testes e as aprovações do mesmo commit. |
| Entregar mudanças pequenas no GitHub | Agrupar todas as mudanças numa entrega ou automatizar um deploy de infraestrutura | Commits por tarefa preservam o histórico e deixam claro o impacto de cada mudança. O GitHub pode validar cada push com o mesmo lockfile e suíte. |
| Mostrar navegador e regras de negócio | Gravar somente a tela ou demonstrar exclusivamente testes unitários | A tela explica a experiência e a prova de código ou CSV explica a decisão, os limites e a persistência. |

## Planejamento e critérios

| Cartão | Tarefa | Critérios | Verificação na entrega |
| --- | --- | --- | --- |
| OMIE-01 | Piloto · provar Codex, aprovação e evidência de teste | P01–P04 | Checkout e replay oficial de terminal no Studio. |
| OMIE-02 | Estado bancário · representar sessão e etapa de coleta | E01, E02 | Estado tipado organiza fase, etapa e identidade. |
| OMIE-03 | Barreira de autenticação · proteger todas as rotas especializadas | E04 | Teste impede acionamento de ferramentas fora de uma sessão autenticada. |
| OMIE-04 | Leitura de clientes · conferir CPF e nascimento no CSV | E03 | Confere CPF textual, nascimento e caso divergente. |
| OMIE-05 | Triagem · saudar e coletar CPF conversacionalmente | E02, E03 | Primeira pergunta recebe CPF e mantém o zero inicial. |
| OMIE-06 | Triagem · validar nascimento e autenticar o par de dados | E03, E04 | Valida o calendário e confere o par antes das operações. |
| OMIE-07 | Autenticação · encerrar após a terceira tentativa inválida | E05 | Captura da terceira tentativa, com encerramento e nova sessão. |
| OMIE-08 | Saída global · interromper de qualquer etapa com segurança | E17 | Teste exerce a saída nos quatro papéis antes de qualquer ferramenta. |
| OMIE-09 | Streamlit · abrir chat web com o mesmo motor do terminal | E24 | A UI e o terminal chamam o mesmo grafo. |
| OMIE-10 | Sessão web · isolar dados e processar cada envio uma vez | E05, E24 | O estado de conversa fica na sessão Streamlit e o reset abre outro atendimento. |
| OMIE-11 | Histórico do chat · manter identidade única e ocultar credenciais | E18, E24 | O histórico serve à conversa e mascara entradas sensíveis. |
| OMIE-12 | Demo web · preparar cenário de autenticação repetível | E02, E05 | O README oferece cenário repetível com dados fictícios. |
| OMIE-13 | Crédito · definir a fronteira que recebe a identidade verificada | E06, E19 | Uma frase com outro CPF conserva a identidade autenticada. |
| OMIE-14 | Crédito · interpretar o novo limite em reais | E07, E21 | Valida centavos com Decimal e explica formatos inválidos. |
| OMIE-15 | Crédito · ler a faixa de score e aplicar teto inclusivo | E09 | Teste confirma que o pedido exato no teto é permitido. |
| OMIE-16 | Crédito · registrar pedido pendente e finalizar a mesma linha | E07, E08 | O CSV registra o pedido antes da decisão e preserva pendências em falha. |
| OMIE-17 | Crédito · persistir a decisão e refletir o limite vigente | E09, E14 | O histórico mantém rejeição e aprovação. Só aprovações influenciam o limite. |
| OMIE-18 | Crédito · oferecer entrevista e receber consentimento | E10 | Testes cobrem aceitação e recusa da entrevista. |
| OMIE-19 | Entrevista · coletar renda, emprego e despesas | E11 | Renda, emprego e despesas são coletados em ordem no chat. |
| OMIE-20 | Entrevista · coletar dependentes e dívidas ativas | E11 | Dependentes e dívidas completam as cinco perguntas. |
| OMIE-21 | Entrevista · implementar a fórmula e testar score 570 | E12 | A fórmula limita o resultado a zero–mil e reproduz 570 no exemplo. |
| OMIE-22 | Entrevista · salvar score e confirmar nova análise | E13, E14 | A entrevista grava o score antes de autorizar a segunda análise. |
| OMIE-23 | Câmbio · normalizar moedas e usar BRL por padrão | E15 | Aliases reconhecidos chegam ao contrato canônico moeda/real. |
| OMIE-24 | Câmbio · consultar a AwesomeAPI com contrato tipado | E15 | A demonstração usa cotação real. Testes validam o contrato da resposta. |
| OMIE-25 | Câmbio · responder com clareza em falhas e concluir a cotação | E16, E21 | Falha controlada permite repetir. O sucesso informa a fonte e encerra. |
| OMIE-26 | Intenção · conectar o modelo de linguagem com saída estruturada | E04, E20 | Gemini é opcional, com saída restrita e teste simulado da integração. |
| OMIE-27 | Robustez · proteger segredos e alternar para resposta local | E20, E21 | Chaves de ambiente e rota local isolam a classificação da decisão bancária. |
| OMIE-28 | E2E · gravar encerramento após a terceira falha de autenticação | E05 | Três divergências, encerramento e novo atendimento no Chromium. |
| OMIE-29 | E2E · gravar recusa, score 570 e aprovação da nova solicitação | E14 | Recusa, entrevista, score 570, aprovação e inspeção do CSV. |
| OMIE-30 | E2E · filmar cotação real e exercitar timeout em teste separado | E15, E16 | Consulta externa comprovada e tratamento de falha em teste separado. |
| OMIE-31 | Aceite · auditar o PDF, o README e uma instalação limpa | E23, E24 | Clone separado reproduz instalação, suíte e três percursos. |
| OMIE-32 | Entrega · preparar release público e roteiro da apresentação | E22 | Repositório público acessado e clonado sem credenciais. |

## Reprodução

Execute `uv sync --locked` e `uv run --locked pytest -q`. Para percorrer os fluxos reais no navegador, siga os cenários do README. Nos testes automatizados, os cenários de falha externa usam respostas simuladas. A demonstração de câmbio usa a AwesomeAPI ao vivo e depende da rede.

A [matriz completa](../.claude/skills/pipeline/ACEITE-OMIE.md) descreve os critérios e a prova mínima esperada.
