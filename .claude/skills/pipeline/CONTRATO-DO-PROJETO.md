# Contrato de engenharia do Banco Ágil

Este contrato vale para todos os cartões e para os quatro papéis do Pipeline Studio. O enunciado original define a entrega. A [matriz de aceite](ACEITE-OMIE.md) identifica seus requisitos e a evidência esperada. O cartão delimita a mudança autorizada. O executor de desenvolvimento usa GPT‑6.2 Sol Ultra. A aplicação decide as regras bancárias em Python e tem seu próprio ponto de configuração para o modelo conversacional.

## Entrada para qualquer fase

- Leia o cartão, o perfil do seu papel, este contrato e a matriz de aceite. Localize o código, as dependências da tarefa e as evidências que já existem no checkout.
- Declare o identificador do cartão, o SHA, a fase e quais requisitos `E`, `P` e `S` se aplicam. Se houver contradição, requisito essencial sem interpretação ou dependência ausente, registre a evidência e bloqueie a fase.
- Respeite a worktree do cartão. Use dados fictícios. Preserve mudanças locais que não estejam no escopo. Transição de regra, autorização externa, publicação e acesso a dados reais exigem uma decisão humana registrada.

## Regras técnicas do produto

| Área | Regra para implementar e revisar | Teste que demonstra a regra |
| --- | --- | --- |
| LangGraph e Python | Declare estado, transições e o contrato de entrada e saída. Uma invocação processa um turno. Confirme a autenticação antes de despachar. Dê a cada agente apenas as operações previstas no seu papel. Um pedido para sair termina a conversa inteira em qualquer etapa. | Exercite os caminhos válidos e os bloqueados. Teste que o limite de crédito e a API de câmbio ficam inacessíveis antes da autenticação. Demonstre que nenhum novo efeito ocorre após `encerrado`. [Graph API do LangGraph](https://docs.langchain.com/oss/python/langgraph/graph-api) |
| Chat Streamlit | Mantenha o estado de cada sessão e submeta cada mensagem uma vez. A UI renderiza e coleta texto. Validação, decisões e efeitos pertencem ao grafo e aos serviços Python. | Crie duas sessões e comprove isolamento. Teste reinício e reexecução da UI para detectar solicitação duplicada. [Session State do Streamlit](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state) |
| CSV, dinheiro e autenticação | Preserve os cabeçalhos do enunciado, CPF como texto e data/hora da solicitação em ISO 8601 com fuso. Use `Decimal` para valores e compare o teto na fronteira documentada. Mantenha sementes separadas dos arquivos de execução e preserve o histórico. Atualizações precisam ser verificáveis no CSV produzido. CPF, nascimento e respostas financeiras ficam no processamento local. | Use diretório temporário, fixture de CPF com zero à esquerda, valor exatamente no teto e acima dele. Teste arquivo ausente, falha de escrita e persistência após reabrir. [Decimal](https://docs.python.org/3/library/decimal.html) · [Arquivos temporários do pytest](https://docs.pytest.org/en/stable/how-to/tmp_path.html) |
| LLM e ferramentas | Use esquema tipado para o resultado do modelo e valide o conteúdo e a autorização no código. Passe somente o contexto necessário. Cálculo, escrita, verificação de identidade e cotação usam as ferramentas correspondentes. | Cubra resposta válida, schema inválido, intenção fora do escopo e serviço indisponível. Confirme que a operação fica bloqueada se o resultado do modelo for incompatível com o estado. |
| Câmbio e falhas externas | Chame a API com par validado, timeout finito e resposta verificada. Exiba fonte e horário do provedor. Trate ausência de dados, moeda inválida e indisponibilidade de forma clara. | Registre uma consulta real e um teste controlado de falha. Verifique se o preço exibido corresponde ao recebido. |
| QA e execução reproduzível | Use versões travadas. Cubra o ponto normal de entrada e os casos negativos do cartão. Em vídeo, use a interface real, ligue a captura ao mesmo checkout e finalize o contexto do navegador para salvar o arquivo. O piloto pode reproduzir o stdout real do terminal com a origem identificada. | Registre comando, códigos de saída, assertions, SHA, mudanças locais, artefato e seu hash quando houver vídeo. Separe dependências reais e simuladas. [Gravação no Playwright](https://playwright.dev/docs/videos) |

## Saída de cada papel

| Papel | Arquivo no cartão | O que precisa estar escrito |
| --- | --- | --- |
| Analista | `ticket-analysis.md` | Requisito e página, escopo testável, critérios numerados, dependências, riscos, plano de evidência e pergunta para a aprovação humana. `PASS` significa que o plano está pronto para revisão. |
| Implementador | `implementation-report.md` | Arquivos e funções afetados, caminho da entrada ao efeito, o que fiz, como e por quê, comandos efetivamente rodados, regressões possíveis e condições para reconsiderar a escolha. Inclua duas alternativas viáveis por decisão relevante e o trade-off concreto. |
| QA | `e2e-report.md` | Resultado observado por critério, cenários positivos e negativos, comando, contagem, código de saída, outputs verificáveis e vínculo com vídeo, SHA e escopo real da gravação. Informe falhas e lacunas. |
| Revisor | `review-report.md` | Confira de forma independente o diff, os testes e o artefato. Para cada requisito obrigatório, marque `PASSOU` ou `FALHOU` e aponte a prova. A aprovação exige aceite integral do cartão. No fechamento, audite `E01` a `E24`. Termine com o veredito exato. |

Cada relatório começa com uma única linha `Overall: PASS`, `Overall: FAIL` ou `Overall: CHANGES REQUESTED`. Uma fase sem seu relatório, com prova obrigatória ausente ou com resultado de erro deve parar. A revisão termina em linha própria com `Veredito: APROVADO` ou `Veredito: BLOQUEADO`. A recomendação do agente fica em primeira pessoa e referencia a decisão humana do Kanban apenas quando houver registro de quem decidiu, quando e com qual efeito. O botão de aprovação fica com a pessoa responsável.
