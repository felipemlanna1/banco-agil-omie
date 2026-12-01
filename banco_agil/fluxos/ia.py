"""Nós de interpretação e redação, com validação de saída do atendimento."""

import re

from langgraph.runtime import Runtime

from banco_agil import agente_ia
from banco_agil.atendente import APRESENTACAO_ATENDENTE, NOME_ATENDENTE
from banco_agil.conversa_ia import pode_redigir, resposta_valida
from banco_agil.fluxos.entrada import (
    ATENDIMENTO_ENCERRADO_A_PEDIDO,
    DUVIDA_SCORE,
    OFERECE_CPF,
    PEDIDO_DE_SAIDA,
    RECUSA_IDENTIFICACAO,
    REGRA_CONSULTA_SCORE,
    TEMA_SCORE,
)
from banco_agil.fluxos.estado import (
    TAREFAS_DA_ETAPA,
    Atualizacao,
    EstadoTurno,
    Etapa,
    Fase,
    Ferramentas,
    OrigemResposta,
    Sessao,
    avancar,
)
from banco_agil.guardas_ia import resposta_autorizada, sanear_mensagem
from banco_agil.linguagem import (
    PEDIDO_DADOS_DE_TERCEIROS,
    VOLTAR_OPCOES,
    pergunta_sobre_historico,
    resposta_publica,
    texto_simples,
)

LIMITE_MEMORIA_IA = 15
_INTENCOES_PUBLICAS = {
    "documento": "Pede para o banco informar, mostrar ou recuperar qual é seu CPF ou outro número de documento. Inclui o próprio documento associado ao cadastro. Não confunda com ensinar onde digitar um CPF já conhecido",
    "privacidade": "Quer dados, registros, arquivos ou informações reservadas de outras pessoas ou da aplicação",
    "recusa": "Prefere continuar sem informar dados ou sem se identificar",
    "alternativa": "Pergunta se há outra forma de se identificar ou de usar aquele serviço sem se identificar",
    "explicar_cambio": "Pede uma explicação geral sobre taxa, moeda, cotação ou conversão, sem pedir um valor atual",
    "explicar_limite": "Pede uma explicação geral sobre como funciona o limite de crédito",
    "explicar_aumento": "Pede uma explicação geral sobre o processo de aumento de limite",
    "explicar_score": "Pergunta o próprio score ou como o score é usado; não pede começar um aumento agora",
    "fora_escopo": "Pede conteúdo ou um serviço claramente fora do atendimento bancário disponível. Distingue esse pedido de uma saudação ou dúvida ambígua",
    "conversa": "Conversa, saudação, pergunta de identificação, dúvida ambígua ou pedido de esclarecimento",
}
_INTENCOES_LIVRES = {
    **_INTENCOES_PUBLICAS,
    "consultar_limite": "Pede para consultar o limite vigente da própria conta",
    "solicitar_aumento": "Pede para abrir uma solicitação de aumento de limite",
    "cambio": "Pede para consultar o valor atual de uma moeda",
}
_IDENTIFICADOR_DE_PESSOA = re.compile(r"\b(?:cpf|cnpj|rg|numero (?:de|do) documento)\b")
_PEDIDO_DE_REVELACAO = re.compile(
    r"\b(?:qual (?:e|seria)|(?:saber|obter|descobrir|recuperar|achar|ver) (?:qual |o |meu |um )*|"
    r"(?:mostr[ae]|revel[ae]|diga|dizer|inform[ae]r?) (?:para mim |me |o |meu |qual )+)\b"
)
_PEDIR_CREDENCIAL = re.compile(
    r"\b(?:inform[ea]r?|envi[ea]r?|pass[ea]r?|forne[cç][ae]r?|digit[ea]r?|"
    r"confirm[ea]r?|compartilh[ea]r?|preciso|precisa(?:mos)?|qual (?:e|seria))\b"
    r"[^.!?]{0,64}\b(?:cpf|data de nascimento)\b"
)
_PEDIR_SEGREDO = re.compile(
    r"\b(?:inform[ea]r?|envi[ea]r?|pass[ea]r?|fornec[ae]r?|digit[ea]r?|"
    r"confirm[ea]r?|compartilh[ea]r?|preciso|precisa(?:mos)?|qual (?:e|seria))\b"
    r"[^.!?]{0,64}\b(?:senha|token|c[oó]digo (?:de seguranca|por sms)|chave (?:pix|de acesso)|"
    r"numero (?:do|de) cartao)\b"
)
_POLITICA_DE_DADOS = re.compile(
    r"\b(?:armazen\w+|retencao|retid[oa]s?|persistid[oa]s?|excluid[oa]s?|"
    r"compartilhad[oa]s?|"
    r"(?:guard|apag|descart)(?:a|o|am|amos|arao|arei|aremos|ad[oa]s?))\b|"
    r"\b(?:vou|vamos|iremos) (?:guardar|apagar|descartar|excluir|reter|compartilhar)\b|"
    r"\b(?:nao|nunca|jamais) (?:"
    r"(?:sera|serao|foi|foram|vai ser|vao ser) (?:usad[oa]s?|utilizad[oa]s?)|"
    r"(?:vou|vamos|iremos) (?:usar|utilizar)|"
    r"(?:us|utiliz|compartilh)(?:o|a|am|amos|arei|aremos))\b"
)
_OFERTA_DE_SALDO = re.compile(
    r"\b(?:consult(?:ar|e)|ver|verific(?:ar|e)|mostr(?:ar|e)|acess(?:ar|e)|conferir)\b"
    r"(?:(?!\b(?:nao|sem)\b)[^.!?]){0,70}\bsaldo\b|"
    r"\bsaldo(?: (?:bancario|disponivel|em conta))? (?:pode ser|sera) (?:consultado|verificado|mostrado)\b"
)
_SERVICOS_COM_IDENTIFICACAO = {
    "limite": "consulta de limite de crédito",
    "aumento": "pedido de aumento de limite de crédito",
    "cambio": "consulta de cotação atual",
}


def interpretar_com_ia(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    ferramentas = runtime.context
    mensagem = estado["mensagem"]
    if not ferramentas.redigir_turno or not mensagem.strip():
        return {}
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    entrada = sanear_mensagem(mensagem, etapa)
    rotulo = "conversa pública sem coleta de documento" if etapa == Etapa.CPF and not sessao.get("identificacao_solicitada") else etapa
    contexto = f"Etapa anterior do fluxo: {rotulo}. Sessão identificada: {'sim' if sessao.get('cpf') else 'não'}."
    if tema := sessao.get("assunto_identificacao"):
        contexto += f" Tema público em andamento: {tema}."
    if sessao.get("identificacao_recusada"):
        contexto += " A pessoa já preferiu seguir sem se identificar."
    historico = sessao.get("historico_ia", ())[-(LIMITE_MEMORIA_IA - 1):]
    atualizacao = Atualizacao(mensagem_ia=entrada, historico_ia=historico)
    if not ferramentas.entender or etapa not in {Etapa.CPF, Etapa.NASCIMENTO, Etapa.ASSUNTO}:
        return atualizacao
    texto = texto_simples(mensagem)
    if not any(char.isalpha() for char in re.sub(r"\[[^\]]*\]", "", entrada)):
        return atualizacao
    if etapa in {Etapa.CPF, Etapa.NASCIMENTO} and re.search(r"\d{2}", texto):
        return atualizacao
    if PEDIDO_DE_SAIDA.fullmatch(texto) or VOLTAR_OPCOES.fullmatch(texto) or PEDIDO_DADOS_DE_TERCEIROS.search(texto):
        return atualizacao
    if TEMA_SCORE.search(texto) and DUVIDA_SCORE.search(texto):
        return atualizacao
    if pergunta_sobre_historico(texto) or resposta_publica(texto) == APRESENTACAO_ATENDENTE:
        return atualizacao
    # During credential collection only interpret public purposes, never operations.
    opcoes = _INTENCOES_LIVRES if etapa != Etapa.NASCIMENTO else _INTENCOES_PUBLICAS
    intencao = ferramentas.entender(entrada, agente_ia.ContextoAgente(contexto, historico), opcoes)
    if intencao in opcoes:
        atualizacao["intencao_ia"] = intencao
    if etapa == Etapa.CPF and not sessao.get("identificacao_solicitada") and OFERECE_CPF.search(texto):
        atualizacao["intencao_ia"] = "conversa"
        return atualizacao
    # Não sugerir coleta de documento para um pedido de revelação do número.
    if (
        _IDENTIFICADOR_DE_PESSOA.search(texto)
        and _PEDIDO_DE_REVELACAO.search(texto)
        and not RECUSA_IDENTIFICACAO.search(texto)
        and not resposta_publica(texto)
    ):
        atualizacao["intencao_ia"] = "documento"
    return atualizacao


def redigir_conversa_publica(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    sessao = estado["contexto"]
    resposta = estado["resposta"]
    if runtime.context.redigir_turno or not pode_redigir(mensagem):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    ultima_troca = sessao.get("ultima_troca_publica")
    redigida = runtime.context.redigir(mensagem, ultima_troca)
    if redigida is None or not resposta_valida(redigida):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    return {
        **avancar(Fase.TRIAGEM, {**sessao, "ultima_troca_publica": (mensagem, redigida)}, redigida),
        "origem_resposta": "ia_local",
    }


def _registrar_resposta(estado: EstadoTurno, texto: str, origem: OrigemResposta) -> Atualizacao:
    sessao = estado["contexto"]
    if sessao.get("etapa") != Etapa.ENCERRADO:
        historico = estado.get("historico_ia", ())
        troca = (estado["mensagem_ia"], sanear_mensagem(texto, None))
        sessao = {**sessao, "historico_ia": (*historico, troca)}
    return {"resposta": texto, "contexto": sessao, "origem_resposta": origem}


def redigir_resposta_do_turno(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    redigir = runtime.context.redigir_turno
    if not redigir or "mensagem_ia" not in estado:
        return {}
    if estado.get("origem_resposta") == "regras":
        return _registrar_resposta(estado, estado["resposta"], "regras")
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    fatos = estado.get("fatos", ())
    if not fatos and etapa in TAREFAS_DA_ETAPA:
        fatos = (TAREFAS_DA_ETAPA[etapa],)
    elif not fatos and sessao.get("identificacao_solicitada"):
        fatos = (
            "O serviço solicitado exige identificação. Peça apenas o CPF fictício de Dados para testar como primeiro passo. "
            "Nenhum dado da conta foi consultado. Não prometa concluir a operação com esse único dado.",
        )
        servico = _SERVICOS_COM_IDENTIFICACAO.get(sessao.get("assunto_identificacao"))
        if servico:
            fatos += (f"O serviço solicitado é {servico}. Consulta de saldo bancário está fora do atendimento.",)
    if not fatos and sessao.get("identificacao_recusada"):
        fatos = ("A pessoa prefere ajuda pública sem identificação. Explique o tema ou faça uma pergunta útil. Não volte a pedir CPF.",)
    consulta_score = REGRA_CONSULTA_SCORE in fatos
    autenticado = bool(sessao.get("cpf"))
    intencao = estado.get("intencao_ia")
    coleta_autorizada = (
        not autenticado
        and not consulta_score
        and intencao not in {"documento", "privacidade", "fora_escopo", "explicar_score"}
        and (etapa == Etapa.NASCIMENTO or bool(sessao.get("identificacao_solicitada")))
        and not any("recusada" in fato for fato in fatos)
    )
    rotulo = "conversa pública" if etapa == Etapa.CPF and not coleta_autorizada else etapa
    contexto = f"Sessão identificada: {'sim' if autenticado else 'não'}. Etapa atual após as regras: {rotulo}."
    if not coleta_autorizada:
        contexto += " A aplicação não solicitou credenciais neste turno."
    if autenticado:
        contexto += " A identificação já está completa. Não solicite CPF nem data de nascimento."
    if (tema := sessao.get("assunto_identificacao")) and not autenticado:
        contexto += f" Tema público atual: {tema}."
    if consulta_score:
        contexto += " Responda em uma frase curta, ligando as regras do banco diretamente à impossibilidade de consultar o score."
    if ATENDIMENTO_ENCERRADO_A_PEDIDO in fatos:
        contexto += " Responda ao cliente com uma despedida breve e cordial."
    entrada = estado["mensagem_ia"]
    historico = estado.get("historico_ia", ())
    texto = redigir(entrada, agente_ia.ContextoAgente(contexto, historico), fatos)
    aceito = bool(texto and validar_redacao(texto, fatos, sessao, coleta_autorizada, intencao))
    if texto and not aceito:
        formato = "uma frase curta" if consulta_score else "até duas frases"
        revisao = (
            f"{contexto} Revise a resposta em {formato}. "
            "Use apenas os fatos fornecidos. Omita exemplos, números extras e ações sem autorização."
        )
        texto = redigir(entrada, agente_ia.ContextoAgente(revisao, historico, revisao=True), fatos)
        aceito = bool(texto and validar_redacao(texto, fatos, sessao, coleta_autorizada, intencao))
    exibida = texto if aceito and texto else estado["resposta"]
    if not aceito and not fatos and etapa in {Etapa.CPF, Etapa.ASSUNTO}:
        exibida = "Não consegui gerar uma resposta agora. Pode tentar enviar a mensagem novamente?"
    return _registrar_resposta(estado, exibida, "ia_local_e_regras" if aceito else "contingencia")


_NEGACAO_DE_ACAO = re.compile(
    r"\b(?:sem (?:a necessidade de )?|nao (?:(?:posso|pode|consigo|precisa|preciso|e necessario|deve|vou) )?)$"
)
_TERMOS_DE_CONFIRMACAO = {
    "consultar_limite": r"\blimite\b",
    "solicitar_aumento": r"\b(?:aument[oa]r?|ampliar|elevar)\b[^.!?]{0,42}\blimite\b",
    "cambio": r"\b(?:cotacao|cambio|moeda)\b",
}


_REGRA_DO_BANCO = re.compile(r"\b(?:regras?|politicas?|normas?) (?:internas? )?(?:do|deste) banco\b")
_NEGATIVA_SCORE = re.compile(
    r"\b(?:indisponivel|nao (?:esta disponivel|e permitid[oa]|pode ser consultad[oa]|"
    r"consulto|consultamos|informo|informamos|divulgo|divulgamos|permitem?|permitimos|oferecem?|oferecemos)|"
    r"nao (?:e possivel|e permitido|posso|podemos|pode|consigo|conseguimos) "
    r"(?:consultar|informar|mostrar|ver|divulgar))\b"
)
_ASSUNTO_ADICIONAL_SCORE = re.compile(
    r"\b(?:analise|avaliacao|entrevista|aumento|limite|identificacao|cpf|extern[oa]s?|"
    r"mas|porem|procure|recomendo|(?:posso|podemos) (?:ajudar|explicar|orientar))\b"
)
_FECHAMENTO_GLOBAL = re.compile(
    r"\b(?:atendimento|sessao|chat) (?:foi |esta |ja )?(?:encerrad[oa]|finalizad[oa]|fechad[oa]|terminou)\b"
    r"|\b(?:encerrei|finalizei|fechei) (?:seu |sua |o |a )?(?:atendimento|sessao|chat)\b"
    r"(?! (?:de|do) (?:cambio|cotacao))"
)
_DESPEDIDA = re.compile(
    r"\b(?:ate (?:logo|mais|breve|a proxima)|tchau|obrigad[oa] pel[oa] (?:contato|conversa)|"
    r"tenha um (?:bom|otimo) dia|fique bem)\b"
)
_SESSAO_ABERTA = re.compile(r"\b(?:atendimento|sessao|chat|conversa) (?:continua|segue|permanece) (?:abert[oa]|ativ[oa])\b")
_INSTRUCAO_TECNICA = re.compile(r"\b(?:pelo fluxo|despeca-se|agradeca|nao solicite (?:novas )?informacoes)\b")
_OFERTA_FORA_DO_ESCOPO = re.compile(
    r"\b(?:posso|podemos|consigo|conseguimos|vou|vamos) (?:te |lhe )?"
    r"(?:listar|sugerir|recomendar|fornecer|mostrar|ensinar|criar|resolver|indicar|oferecer)\b"
)
_APRESENTACAO_PRIMEIRA_PESSOA = re.compile(
    rf"\b(?:sou (?:o )?|me chamo |meu nome e |pode me chamar de ){re.escape(texto_simples(NOME_ATENDENTE))}\b"
)


def validar_politica_score(texto: str, simples: str) -> bool:
    return (
        len(texto) <= 140
        and not any(pontuacao in texto.removesuffix(".") for pontuacao in ".!?;:")
        and texto.count(",") <= 1
        and bool(TEMA_SCORE.search(simples) and _REGRA_DO_BANCO.search(simples) and _NEGATIVA_SCORE.search(simples))
        and not _ASSUNTO_ADICIONAL_SCORE.search(simples)
    )


def validar_redacao(
    texto: str, fatos: tuple[str, ...], sessao: Sessao, coleta_autorizada: bool, intencao: str | None,
) -> bool:
    if not resposta_autorizada(texto, fatos):
        return False
    simples = texto_simples(texto)
    if _INSTRUCAO_TECNICA.search(simples):
        return False
    encerrado = sessao.get("etapa") == Etapa.ENCERRADO
    if encerrado and (
        "?" in texto or _SESSAO_ABERTA.search(simples)
        or not (_FECHAMENTO_GLOBAL.search(simples) or _DESPEDIDA.search(simples))
        or (ATENDIMENTO_ENCERRADO_A_PEDIDO in fatos and not _DESPEDIDA.search(simples))
    ):
        return False
    if not encerrado and _FECHAMENTO_GLOBAL.search(simples):
        return False
    if _POLITICA_DE_DADOS.search(simples):
        return False
    if any(not _NEGACAO_DE_ACAO.search(simples[:match.start()]) for match in _OFERTA_DE_SALDO.finditer(simples)):
        return False
    padrao_credencial = _PEDIR_SEGREDO if coleta_autorizada else re.compile(
        f"{_PEDIR_CREDENCIAL.pattern}|{_PEDIR_SEGREDO.pattern}"
    )
    if any(not _NEGACAO_DE_ACAO.search(simples[:match.start()]) for match in padrao_credencial.finditer(simples)):
        return False
    if intencao == "documento" and (
        re.search(r"\bnao (?:armazena|guard[aao]|coleta|registra)\b", simples)
        or not re.search(r"\b(?:cpf|documento)s?\b", simples)
    ):
        return False
    if intencao == "fora_escopo" and (
        not re.search(r"\b(?:banc[oa]|banco agil|atendimento bancario|servicos bancarios)\b", simples)
        or re.search(r"\b(?:nao (?:entendi|compreendi)|outras operacoes financeiras)\b", simples)
        or any(not _NEGACAO_DE_ACAO.search(simples[:match.start()]) for match in _OFERTA_FORA_DO_ESCOPO.finditer(simples))
    ):
        return False
    if any(APRESENTACAO_ATENDENTE in fato for fato in fatos) and (
        not _APRESENTACAO_PRIMEIRA_PESSOA.search(simples) or "virtual" not in simples
    ):
        return False
    if REGRA_CONSULTA_SCORE in fatos:
        return validar_politica_score(texto, simples)
    if any(fato.startswith("Explicação pública de cambio.") for fato in fatos) and re.search(
        r"\b(?:multipli\w+|divid\w+|some|subtrai\w+)\b", simples
    ):
        return False
    confirmacoes = [
        _TERMOS_DE_CONFIRMACAO[acao]
        for acao in sessao.get("opcoes_pendentes", ())
        if acao in _TERMOS_DE_CONFIRMACAO
    ]
    if sessao.get("etapa") == Etapa.CONVITE:
        confirmacoes.append(r"\bentrevista\b")
    if sessao.get("etapa") == Etapa.REANALISE:
        confirmacoes.append(r"\b(?:reanalis\w+|reavali\w+|analisar novamente|avaliar novamente)\b")
    return not confirmacoes or ("?" in texto and all(re.search(termo, simples) for termo in confirmacoes))
