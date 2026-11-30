# Matriz de aceite do Banco Ágil

Fonte primária: PDF **Desafio Técnico: Agente Bancário Inteligente**, sete páginas, fornecido pela Omie. Arquivo de conferência no workspace da entrevista: `work/enunciado-omie.pdf`. As referências abaixo usam a página física do PDF. A coluna de prova descreve como conferir cada requisito, com dados fictícios. Registre separadamente a interpretação adotada nas ambiguidades e a decisão humana que a sustenta, quando houver.

## Produto e entrega da Omie

Cada item `E` é obrigatório na auditoria da solução completa. Para auditar um cartão durante a implementação, selecione os itens que ele afirma cumprir e as regressões que a mudança pode causar. Um item só passa quando existir prova independente de que o ponto de entrada real realiza o comportamento e as asserções cobrem o critério. Na auditoria final, percorra todos os itens, inclusive os que ainda não foram implementados ou testados.

| ID | Fonte | Critério obrigatório | Prova mínima a conferir |
| --- | --- | --- | --- |
| E01 | p. 1 e 5 | A aplicação tem papéis especializados de Triagem, Crédito, Entrevista de Crédito e Câmbio, com responsabilidades distintas. | Arquitetura localizável no código e testes ou execuções que percorrem os quatro papéis por seus pontos de entrada. |
| E02 | p. 1–2 | O atendimento começa na Triagem com uma saudação e coleta CPF e, depois, data de nascimento. | Fluxo em sessão nova pela UI, com ordem das perguntas e ausência de despacho prematuro. |
| E03 | p. 1–2 | A Triagem confirma o par CPF e nascimento contra `clientes.csv`. | Verificação com um par conhecido, um CPF desconhecido e uma data divergente. Confirmar que CPF é preservado como identificador, inclusive com zero inicial na fixture quando houver. |
| E04 | p. 1–2 | A identificação do assunto e o despacho a um agente especializado só acontecem após autenticação bem-sucedida. | Casos negativos para crédito, entrevista e câmbio antes do login, verificando ausência de acionamento. Caso positivo comprova o despacho adequado. |
| E05 | p. 2 | Uma falha avisa de modo compreensível. Há duas novas tentativas e a terceira falha consecutiva encerra amigavelmente. | Três pares completos divergentes na mesma sessão. Terceiro erro encerra, tentativa posterior não reabre e sessão nova tem contador novo. |
| E06 | p. 2 | Crédito informa o limite disponível do cliente autenticado. | Executar consulta na UI e conferir contra a base fictícia. Uma frase que menciona outro cliente não muda a identidade autorizada. |
| E07 | p. 2 | Crédito recebe um novo limite desejado e registra a solicitação formal em `solicitacoes_aumento_limite.csv`. | Executar pedido pelo fluxo real e inspecionar o arquivo criado ou atualizado. O limite informado deve chegar à linha correspondente. |
| E08 | p. 2 | O CSV de solicitação tem `cpf_cliente`, `data_hora_solicitacao`, `limite_atual`, `novo_limite_solicitado` e `status_pedido`, com CPF textual, timestamp ISO 8601 e limites numéricos. | Ler o próprio CSV produzido, conferir o cabeçalho, validar tipos e valores e verificar CPF com zero inicial. `Decimal` interno é compatível se o CSV serializar números válidos. |
| E09 | p. 2–3 | A decisão consulta `score_limite.csv` a partir do score atual do cliente e registra `aprovado` ou `rejeitado`, conforme o teto permitido. | Usar a tabela configurada e testar pedido permitido, pedido acima do teto e ponto de fronteira conforme interpretação documentada. Inspecionar o status persistido de ambos os desfechos. |
| E10 | p. 3 | Após rejeição, Crédito oferece a entrevista e respeita a escolha. | Demonstrar aceite que encaminha à entrevista e recusa que segue para encerramento ou redirecionamento coerente, sem iniciar a coleta financeira. |
| E11 | p. 3 | A entrevista coleta renda mensal, emprego (formal, autônomo ou desempregado), despesas fixas mensais, número de dependentes e dívidas ativas. | Percorrer as cinco perguntas em diálogo real e validar categorias, números e respostas sobre dívidas. Uma entrevista incompleta não atualiza o cliente. |
| E12 | p. 3–4 | A entrevista calcula um score financeiro por fórmula ponderada e o resultado está no intervalo de 0 a 1000. | Conferir a fórmula implementada e rodar casos intermediários e de limites. A fórmula e os pesos do PDF são sugestões ajustáveis, portanto variações justificadas são aceitas. |
| E13 | p. 3 | A entrevista atualiza o score no próprio `clientes.csv`. | Comparar antes e depois de uma entrevista concluída, reabrir a base e conferir que a alteração pertence ao cliente autenticado. |
| E14 | p. 3 | Ao terminar a entrevista, o fluxo volta ao Crédito para nova análise. | Executar a sequência rejeição → entrevista → retorno a Crédito e comprovar que a análise usa o score atualizado. |
| E15 | p. 4 | Câmbio busca cotação atual do dólar ou de outra moeda solicitada em uma API externa. | Executar ao menos uma chamada de integração real e identificar provedor, moeda, momento e resultado. Teste com stub complementa a cobertura, mas por si só não comprova consulta real. |
| E16 | p. 4 | Câmbio apresenta a cotação e encerra cordialmente aquele atendimento de cotação. | Conferir que o valor mostrado corresponde à resposta da API, a moeda aparece e o fluxo dá a despedida na etapa certa. |
| E17 | p. 5 | Um pedido para sair, em qualquer momento, chama a função de encerramento e termina o loop. | Testar saída em Triagem, Crédito, Entrevista e Câmbio, incluindo operação pendente. Confirmar estado final e ausência de novas ações após a saída. |
| E18 | p. 5 | As respostas são respeitosas, objetivas e sem repetição desnecessária. | Inspecionar transcrições reais de uma sessão bem-sucedida e um erro por grupo de fluxos. Apontar o trecho concreto que sustenta o parecer. |
| E19 | p. 5 | Cada agente atua no próprio escopo, com transferências implícitas e identidade única para o cliente. | Conferir roteamento e transcrição real, incluindo Crédito → Entrevista → Crédito. Testar pedido fora do escopo e verificar que o agente não executa ação indevida. |
| E20 | p. 5 | Ferramentas apropriadas executam leitura e escrita CSV, cotação e cálculos sempre que possível. | Referenciar funções e testes que provam I/O e cálculo reais. Conferir que texto do modelo não substitui as operações. Justificar qualquer exceção concreta. |
| E21 | p. 5 | Cada agente trata falhas esperadas de forma controlada, com resposta clara ao cliente. | Exercitar entrada inválida na Triagem ou Entrevista, falha de CSV na Triagem ou Crédito, falha de atualização de score na Entrevista e API indisponível ou inválida em Câmbio. Verificar que há mensagem controlada e que a UI permanece utilizável ou encerra de forma prevista. |
| E22 | p. 5–6 | Código-fonte completo organizado em módulos e responsabilidades, publicado em repositório público do GitHub. | Conferir organização no checkout e verificar acesso ao URL e clone em ambiente independente. Se o repositório só estiver local ou for privado, manter o item falho até a publicação autorizada. |
| E23 | p. 5–6 | O README contém visão geral, arquitetura dos agentes, fluxos e dados, funcionalidades, dificuldades e soluções, escolhas e justificativas, tutorial de execução e testes. | Conferir os seis tópicos no próprio README e seguir as instruções num clone limpo. |
| E24 | p. 6 | Existe UI simples que simula atendimento bancário completo. | Abrir a própria UI num checkout limpo e percorrer Triagem, Crédito, Entrevista e Câmbio, com entradas e saídas observáveis. Streamlit é exemplo de implementação. |

## Piloto OMIE-01 e evidência adicional do Pipeline Studio

Os itens `P` pertencem ao piloto. Eles exercitam a base existente e não substituem nenhum requisito `E` do produto. Os itens `S` vêm do plano da entrevista no Studio e também não apagam pendências da Omie.

| ID | Origem | Critério | Prova mínima a conferir |
| --- | --- | --- | --- |
| P01 | Cartão OMIE-01 | O checkout da execução tem SHA e origem identificados. | Log ou manifesto de execução com comando, diretório e `git rev-parse HEAD`; indicar alterações locais e seus diffs, se houver. |
| P02 | Cartão OMIE-01 | A base real sincroniza as dependências travadas e a suíte atual passa. | Resultado de `uv sync --locked` e `uv run --locked pytest -q`, com códigos de saída e contagem efetivamente observada. |
| P03 | Cartão OMIE-01 | O ponto de entrada real mantém um pedido de consulta em Triagem e encerra após `sair`. | Comando do aplicativo, asserções sobre as duas respostas e saída observada. Este caso não prova autenticação nem análise de crédito. |
| P04 | Cartão OMIE-01 | Se a gravação estiver no escopo aprovado, existe mídia reproduzível da execução real. | Abrir o vídeo e vincular arquivo, cenário, comando, SHA e data. Gravação da infraestrutura ou do Kanban só prova que a captura funciona. |
| S01 | Plano do Studio | O relatório distingue autoria do agente, recomendação técnica e decisão humana. | Link, ID ou evento de Kanban com autor, data e decisão. Ausência de registro não comprova aprovação. |
| S02 | Plano da call | Os vídeos de negócio exigidos pelo cartão foram produzidos pela execução real e têm rastreabilidade. | Abrir as mídias, vincular casos a asserções e SHA e discriminar integrações simuladas. Vídeo de referência de Felipe não comprova execução automatizada. |

## Interpretações a manter públicas no relatório

- O PDF chama o desfecho de rejeição de `rejeitado` na especificação de CSV e utiliza também `reprovado` ao descrever o diálogo. A proposta é persistir `rejeitado`; o teste deve conferir a decisão e a oferta de entrevista, independentemente do termo amigável na interface.
- Frameworks, APIs de IA, Streamlit, provedores cambiais específicos e pesos numéricos são exemplos ou sugestões do PDF nas páginas 4, 6 e 7. O revisor avalia a conformidade de comportamento, sem tornar uma marca ou uma parametrização sugerida requisito obrigatório.
- A política de sintaxe de CPF fictício, o parsing da data, o comportamento exato no teto, o arredondamento e o reaproveitamento do pedido após a entrevista são decisões de projeto quando o PDF não determina a implementação. Cite o critério do cartão, registre a versão usada e verifique se a solução preserva todos os requisitos obrigatórios.
- O material do piloto pode usar a entrada de terminal. A UI e cada fluxo especializado precisam ser verificados na auditoria final. Não transfira um resultado do piloto para a solução completa.
