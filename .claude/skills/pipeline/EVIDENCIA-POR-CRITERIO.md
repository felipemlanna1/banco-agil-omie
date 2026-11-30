# Vídeo por critério de aceite

**Um critério obrigatório tem um vídeo próprio.** Use o ID da matriz do enunciado (`E01` a `E24`) ou do piloto (`P01` a `P04`). Requisitos de processo e critérios adicionais usam os IDs `S01` ou `AC01`, conforme o cartão. Cada vídeo aponta para a prova observada, o contexto, o SHA e o comando, arquivo ou trecho de código que sustenta a conclusão.

| Papel | Saída para a evidência |
| --- | --- |
| Analista | Escreva `Critérios com vídeo: E03, AC01` em uma linha própria, com os IDs reais do cartão separados por vírgula. Descreva, por ID, a ação a executar, o resultado esperado e o motivo de escolher vídeo de execução ou de código. A pessoa aprova essa lista junto ao escopo. |
| Implementador | Aponte caminhos e funções que demonstram a regra. Para decisões relevantes, compare pelo menos duas outras abordagens e registre por que cada alternativa faria sentido. |
| QA | Grave o comportamento real para critérios de execução. Para critérios estruturais, capture o código real do mesmo SHA e destaque a regra verificável. Salve a captura na subpasta `evidence` do cartão. Escreva legenda e narração curtas em português explicando o que se vê e como funciona. Distinga teste real, simulação e inspeção de código. |
| Revisor | Abra a prova de cada critério obrigatório. Confira no vídeo a premissa, a ação e o resultado, ou a linha de código que sustenta o critério estrutural. Confira SHA, legenda, locução do ElevenLabs e o resultado do teste quando houver. Prova parcial ou ausente fica bloqueada. |

Grave a execução para triagem, tentativas, crédito, entrevista e câmbio. Inspecione o código para contratos de estado, validações e configuração. Se o requisito atravessar código e execução, mostre ambos no mesmo vídeo do critério. Um replay do stdout real é válido para o piloto de terminal e deve ser identificado assim. Use dados fictícios e oculte chaves, sessões, nomes de clientes e outros valores que não façam parte da prova.

## Arquivo do QA

Crie `evidence/criteria-plan.json` na pasta de relatórios do cartão, com o seguinte formato. As fontes de imagem ou vídeo ficam dentro da própria pasta de evidências.

```json
{
  "card": "OMIE-01",
  "criteria": [{
    "id": "P03",
    "title": "Triagem e saída no terminal",
    "kind": "execucao",
    "source": "capturas/P03.webm",
    "caption": "A consulta permanece na triagem. O comando sair encerra o atendimento.",
    "narration": "O roteador mantém o pedido na triagem. Em seguida, o comando sair fecha a sessão.",
    "proof": {"status": "verified", "sha": "SHA completo testado", "source": "Comando e resultado registrados"}
  }]
}
```

O Studio renderiza o MP4 e a legenda de cada ID. O vídeo final tem a locução gerada pelo ElevenLabs. Se a chave estiver indisponível, a prévia aparece como **narração pendente**. O gate exige que todo critério obrigatório tenha vídeo narrado, legenda e prova verificada. Essa conferência complementa a revisão do conteúdo por uma pessoa e pelo revisor do cartão.
