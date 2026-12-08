"""Identificação, dúvidas públicas e escolha de um serviço bancário."""

from collections.abc import Callable
import re

from langgraph.runtime import Runtime

from banco_agil.atendente import APRESENTACAO_ATENDENTE
from banco_agil.conversa_ia import EventoIdentificacao, acolhimento_valido
from banco_agil.fluxos.entrada import (
    OFERECE_CPF,
    RECUSA_IDENTIFICACAO,
    resposta_sim_nao,
)
from banco_agil.fluxos.estado import (
    ERRO_BASE,
    MAIS_OPCOES,
    AssuntoPublico,
    Atualizacao,
    EstadoTurno,
    Etapa,
    Fase,
    Ferramentas,
    Intencao,
    Sessao,
    avancar,
    responder_por_regra,
)
from banco_agil.integracoes import (
    Intencao as IntencaoLocal,
    interpretar_localmente,
    moedas_na_mensagem,
    texto_apos_recusa,
)
from banco_agil.linguagem import (
    CORRIGIR_CPF,
    ESCOLHA_SERVICO,
    PEDIDO_DE_ATENDIMENTO,
    PEDIDO_POLIDO,
    SAUDACAO,
    VOLTAR_OPCOES,
    pedido_de_aumento,
    resposta_publica,
    sem_saudacao_inicial,
    texto_simples,
    valor_na_etapa,
)
from banco_agil.negocio import DadosIndisponiveis, normalizar_cpf, normalizar_nascimento


PERGUNTA_NASCIMENTO = (
    "Agora só falta a data de nascimento fictícia de Dados para testar. Envie no formato DD/MM/AAAA."
)
_ROTULO_CPF = re.compile(r"^(?:meu )?cpf(?: ficticio)?(?:(?: e)? *[:=] *| e | (?=[0-9]))")
_ROTULO_NASCIMENTO = re.compile(
    r"^(?:(?:eu )?nasci (?:em|no dia)|(?:minha )?(?:data de )?nascimento(?: e| foi)?)[ :=]+"
)
_RECUSA_CURTA_IDENTIFICACAO = re.compile(
    r"(?:nao|nao quero|nao vou|prefiro nao|dispenso)(?:,? obrigad[oa])?"
)
_PERGUNTA_IDENTIFICACAO_ALTERNATIVA = re.compile(
    r"\b(?:(?:tem|existe|ha) (?:algum |alguma )?)?"
    r"(?:outro (?:jeito|modo|metodo|documento)|outra (?:forma|maneira|opcao))\b"
)
_IDENTIFICACAO_SEM_DOCUMENTO = re.compile(
    r"\bsem (?:(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) )?"
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as) ){0,2}(?:cpf|data de nascimento|dados pessoais)\b"
)
_RETOMAR_IDENTIFICACAO = re.compile(
    r"(?:eu )?(?:quero|posso|vou|prefiro|podemos|gostaria de|preciso) "
    r"(?:me identificar|me autenticar|usar os dados (?:de teste|ficticios))(?:,? por favor)?"
)
_ACEITAR_EXPLICACAO_PUBLICA = re.compile(
    r"(?:sim(?:,? pode)?|quero|pode|claro|por favor|como funciona|(?:sim,? |quero que voce |pode |me )?"
    r"(?:explica|explicar|explique)(?: (?:isso|melhor|como funciona))?)(?:,? por favor)?"
)
_TEMA_CAMBIO = re.compile(r"\b(?:cambio|cotacao|moeda|dolar|euro|libra|iene)\b")
_TEMA_AUMENTO = re.compile(r"\b(?:aument\w*|elevar|subir|ampliar|novo)\b")
_TEMA_LIMITE = re.compile(r"\b(?:limite|cartao|credito)\b")
_OPERACOES_IDENTIFICADAS = {
    "cambio": "Para consultar uma cotação atual",
    "limite": "Para consultar o limite da conta",
    "aumento": "Para solicitar aumento de limite",
}
_OFERTAS_PUBLICAS = {
    "cambio": "Posso explicar como funciona uma cotação. Quer que eu explique?",
    "limite": "Posso explicar o que é limite de crédito. Quer que eu explique?",
    "aumento": "Posso explicar como funciona o pedido de aumento. Quer que eu explique?",
}
_OFERTA_PUBLICA_GERAL = (
    "Posso explicar como funciona a identificação ou tirar dúvidas gerais sobre câmbio e crédito."
)
_EXPLICACAO_PUBLICA_IDENTIFICACAO = (
    "A demonstração verifica se o CPF e a data de nascimento fictícios pertencem ao mesmo cadastro antes de acessar os serviços. "
    "Podemos continuar com dúvidas gerais sobre câmbio ou crédito."
)
_EXPLICACOES_PUBLICAS = {
    "cambio": "Uma cotação mostra quanto uma moeda vale em outra. Ela ajuda a estimar em reais o preço de algo que custa em moeda estrangeira.",
    "limite": "O limite de crédito é o valor máximo disponível para usar no crédito da sua conta. A parte que você já usou reduz o limite disponível.",
    "aumento": "Um pedido de aumento informa quanto limite você gostaria de ter. O banco avalia o pedido antes de alterar o limite.",
}
ACOES_CLIENTE = {
    "consultar_limite": "consultar seu limite",
    "solicitar_aumento": "pedir um aumento de limite",
    "cambio": "ver a cotação de uma moeda",
}
_ASSUNTOS_DA_INTENCAO: dict[str, AssuntoPublico] = {
    "consultar_limite": "limite",
    "solicitar_aumento": "aumento",
    "cambio": "cambio",
    "explicar_limite": "limite",
    "explicar_aumento": "aumento",
    "explicar_cambio": "cambio",
}
_PEDIDO_EXPLICACAO_PUBLICA = re.compile(
    r"^(?:como (?:funciona|funcionam)\b|como (?:faco (?:para |pra )?|posso )"
    r"(?:ver|consultar|pedir|solicitar|aumentar)\b|o que (?:e|sao|significa)\b|"
    rf"(?:{PEDIDO_POLIDO})?(?:me )?(?:explique|explica[r]?|entender)\b)"
)
_PEDIDO_DIRETO_LIMITE = re.compile(
    rf"(?:{PEDIDO_POLIDO})?(?:(?:consultar|consulte|ver|conferir|saber|qual (?:e|seria))"
    r"(?: (?:(?:o meu|meu|o) )?limite(?: de credito)?(?: vigente| atual| do meu cartao| da minha conta)?)?"
    r"|quanto (?:ainda )?(?:tenho|posso usar|posso gastar) (?:no |do |de )(?:meu )?(?:cartao|limite))"
    r"(?:,? por favor)?"
)
_PEDIDO_DIRETO_CAMBIO = re.compile(
    rf"(?:{PEDIDO_POLIDO})?(?:(?:consultar|ver|saber) )?(?:(?:uma|a) )?"
    r"(?:cambio|cotacao)(?:,? por favor)?"
)
_CONFIRMACAO_COM_PEDIDO = re.compile(r"^sim,?\s+(?P<pedido>.+)$")
ESCOLHAS = {
    "1": 0,
    "opcao 1": 0,
    "primeira": 0,
    "a primeira": 0,
    "primeira opcao": 0,
    "2": 1,
    "opcao 2": 1,
    "segunda": 1,
    "a segunda": 1,
    "segunda opcao": 1,
    "3": 2,
    "opcao 3": 2,
    "terceira": 2,
    "a terceira": 2,
    "terceira opcao": 2,
}


def assunto_publico_identificacao(texto: str) -> AssuntoPublico | None:
    tem_cambio = _TEMA_CAMBIO.search(texto) or moedas_na_mensagem(texto)
    tem_limite = _TEMA_LIMITE.search(texto)
    if tem_cambio and not tem_limite:
        return "cambio"
    if tem_limite and not tem_cambio:
        return "aumento" if _TEMA_AUMENTO.search(texto) else "limite"
    return None


def contexto_de_identificacao(etapa: Etapa, sessao: Sessao) -> Sessao:
    novo = Sessao(etapa=etapa)
    if "falhas" in sessao:
        novo["falhas"] = sessao["falhas"]
    if "assunto_identificacao" in sessao:
        novo["assunto_identificacao"] = sessao["assunto_identificacao"]
    return novo


def pedir_identificacao(assunto: AssuntoPublico | None) -> str:
    operacao = _OPERACOES_IDENTIFICADAS.get(assunto, "Para usar os serviços bancários")
    return (
        f"{operacao}, preciso conferir se o CPF e a data de nascimento pertencem ao mesmo cadastro de teste. "
        "Pode me informar seu CPF? Use o CPF fictício em Dados para testar."
    )


def pedido_explicito_de_identificacao(texto: str) -> bool:
    return _RETOMAR_IDENTIFICACAO.fullmatch(sem_saudacao_inicial(texto)) is not None


def entrada_de_identificacao(texto: str) -> bool:
    """Reconhece o envio de uma credencial, sem identificar a pessoa."""
    if not any(caractere.isdecimal() for caractere in texto):
        return False
    return not any(caractere.isalpha() for caractere in texto) or bool(
        _ROTULO_CPF.match(texto) or _ROTULO_NASCIMENTO.match(texto)
    )


def orientar_sem_identificacao(
    sessao: Sessao, evento: EventoIdentificacao, ferramentas: Ferramentas
) -> Atualizacao:
    contexto = contexto_de_identificacao(Etapa.CPF, sessao)
    contexto["identificacao_recusada"] = True
    assunto = contexto.get("assunto_identificacao")
    operacao = _OPERACOES_IDENTIFICADAS.get(assunto, "Para usar os serviços bancários")
    oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
    acolhimento = ferramentas.acolher(evento)
    usou_ia = acolhimento is not None and acolhimento_valido(acolhimento)
    if not usou_ia:
        acolhimento = "Tudo bem, respeito sua escolha."
    politica = (
        f"{operacao}, a demonstração confirma o cadastro com CPF e data de nascimento fictícios."
    )
    if evento == "alternativa":
        politica += " Esse é o único método de identificação da demonstração."
    resultado = responder_por_regra(Fase.TRIAGEM, contexto, f"{acolhimento} {politica} {oferta}")
    if usou_ia:
        resultado["origem_resposta"] = "ia_local_e_regras"
    return resultado


def explicacao_publica_no_contexto(
    texto: str, proposta: str | None
) -> tuple[AssuntoPublico, str] | None:
    tema = assunto_publico_identificacao(texto) if _PEDIDO_EXPLICACAO_PUBLICA.match(texto) else None
    if not tema and proposta and proposta.startswith("explicar_"):
        tema = _ASSUNTOS_DA_INTENCAO[proposta]
    return (tema, _EXPLICACOES_PUBLICAS[tema]) if tema else None


def fatos_da_explicacao(tema: AssuntoPublico, conteudo: str) -> tuple[str, ...]:
    fatos = (
        f"Explicação pública de {tema}. {conteudo}",
        "Conecte a explicação à situação mencionada na conversa, sem números, preços ou taxas de exemplo. "
        "Nenhuma cotação nem informação da conta foi consultada.",
    )
    if tema == "cambio":
        return (
            *fatos,
            "Explique a relação entre as moedas, sem fornecer fórmulas ou instruções de cálculo.",
        )
    if tema == "aumento":
        return (
            *fatos,
            "O pedido é avaliado usando o score e a tabela de limites. Não atribua outros critérios ao Banco Ágil.",
        )
    return fatos


def pedido_direto(texto: str, intencao: IntencaoLocal) -> bool:
    if intencao.acao == "consultar_limite":
        return _PEDIDO_DIRETO_LIMITE.fullmatch(texto) is not None
    if intencao.acao == "solicitar_aumento":
        return pedido_de_aumento(texto) is not None
    return intencao.acao == "cambio" and (
        intencao.moeda is not None
        or _PEDIDO_DIRETO_CAMBIO.fullmatch(texto) is not None
        or len(moedas_na_mensagem(texto)) > 1
    )


def intencao_no_contexto(
    mensagem: str,
    texto: str,
    sessao: Sessao,
    proposta: str | None,
    classificar: Callable[[str], Intencao],
) -> IntencaoLocal:
    pendentes = sessao.get("opcoes_pendentes", ())
    if len(pendentes) == 1:
        acao = pendentes[0]
        if texto in {"sim", "sim, pode", "sim, por favor", "confirmo", "pode confirmar"}:
            return IntencaoLocal(acao)
        if confirmacao := _CONFIRMACAO_COM_PEDIDO.fullmatch(texto):
            pedido = confirmacao["pedido"]
            nomeada = interpretar_localmente(pedido)
            if nomeada and nomeada.acao == acao and pedido_direto(pedido, nomeada):
                return nomeada
            return IntencaoLocal("desconhecida")
    if len(pendentes) > 1 and (indice := ESCOLHAS.get(texto)) is not None:
        if indice >= len(pendentes):
            return IntencaoLocal("esclarecer", sessao.get("moeda_mencionada"), pendentes)
        acao = pendentes[indice]
        return IntencaoLocal(acao, sessao.get("moeda_mencionada") if acao == "cambio" else None)

    sem_saudacao = sem_saudacao_inicial(texto)
    preferencia = texto_apos_recusa(sem_saudacao)
    if preferencia is None or texto in ESCOLHAS:
        return IntencaoLocal("desconhecida")
    local = interpretar_localmente(sem_saudacao)
    if local and (local.acao == "esclarecer" or pedido_direto(preferencia, local)):
        return local
    if pendentes:
        return IntencaoLocal("desconhecida")

    # Só um pedido inequívoco ou uma escolha expressa pode iniciar a operação.
    if local and local.acao in ACOES_CLIENTE and proposta is None:
        proposta = local.acao
    elif local is None and proposta is None:
        sugestao = classificar(mensagem)
        proposta = sugestao.acao
        if proposta == "esclarecer":
            opcoes = tuple(
                dict.fromkeys(
                    acao
                    for acao in getattr(sugestao, "opcoes", ())
                    if isinstance(acao, str) and acao in ACOES_CLIENTE
                )
            )
            return IntencaoLocal("esclarecer", opcoes=opcoes)
    if proposta in ACOES_CLIENTE:
        return IntencaoLocal("esclarecer", opcoes=(proposta,))
    return IntencaoLocal("desconhecida")


def responder_triagem(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    texto = texto_simples(mensagem)
    sessao = estado["contexto"]
    ferramentas = runtime.context

    if sessao.get("cpf"):
        livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
        if pedido_explicito_de_identificacao(texto):
            return responder_por_regra(
                Fase.TRIAGEM, sessao, "Sua identificação já está confirmada. Como posso ajudar?"
            )
        if VOLTAR_OPCOES.fullmatch(texto):
            return avancar(Fase.TRIAGEM, livre, f"Claro, podemos mudar de assunto. {MAIS_OPCOES}")
        if not mensagem:
            return avancar(Fase.TRIAGEM, sessao, MAIS_OPCOES)
        if SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}:
            return avancar(Fase.TRIAGEM, sessao, "Estou por aqui. Como posso ajudar?")
        proposta = estado.get("intencao_ia")
        if proposta is None and "analise_ia" in estado:
            proposta = "conversa"
        sem_saudacao = sem_saudacao_inicial(texto)
        pendentes = sessao.get("opcoes_pendentes", ())
        direto = texto_apos_recusa(sem_saudacao)
        if (
            direto
            and pendentes == ("solicitar_aumento",)
            and (confirmacao := _CONFIRMACAO_COM_PEDIDO.fullmatch(direto))
        ):
            direto = confirmacao["pedido"]
        pedido = pedido_de_aumento(direto) if direto else None
        if explicacao := explicacao_publica_no_contexto(sem_saudacao, None if pedido else proposta):
            tema, conteudo = explicacao
            return avancar(Fase.TRIAGEM, livre, conteudo, fatos=fatos_da_explicacao(tema, conteudo))
        if resposta := resposta_publica(texto):
            return avancar(
                Fase.TRIAGEM,
                livre,
                resposta,
                fatos=(f"Informação pública do atendimento. {resposta}",),
            )
        if len(pendentes) == 1 and resposta_sim_nao(mensagem, Etapa.CONVITE) is False:
            return avancar(
                Fase.TRIAGEM,
                livre,
                "Tudo bem, deixei esse pedido de lado. Qual serviço você prefere?",
            )
        intencao = intencao_no_contexto(mensagem, texto, sessao, proposta, ferramentas.classificar)
        if intencao.acao == "esclarecer" or (intencao.acao == "desconhecida" and pendentes):
            opcoes = intencao.opcoes or pendentes
            if not opcoes:
                return avancar(
                    Fase.TRIAGEM,
                    livre,
                    "Posso ajudar com a sua conta. Qual serviço você quer usar?",
                )
            if len(opcoes) == 1:
                return avancar(
                    Fase.TRIAGEM,
                    {**livre, "opcoes_pendentes": opcoes},
                    f"Você quer {ACOES_CLIENTE[opcoes[0]]}? Responda sim ou não.",
                    fatos=(
                        f"Peça confirmação antes de {ACOES_CLIENTE[opcoes[0]]}. Nenhum dado foi consultado.",
                    ),
                )
            moeda = intencao.moeda
            if moeda is None and texto_apos_recusa(texto) == texto:
                moeda = sessao.get("moeda_mencionada")
            escolhas = " ou ".join(
                f"{i}) {ACOES_CLIENTE[acao]}" for i, acao in enumerate(opcoes, 1)
            )
            pergunta = f"Por onde você quer começar? {escolhas}."
            if texto in ESCOLHAS and ESCOLHAS[texto] >= len(opcoes):
                pergunta = f"Essa opção não está na lista. {pergunta}"
            return avancar(
                Fase.TRIAGEM,
                {**livre, "opcoes_pendentes": opcoes, "moeda_mencionada": moeda},
                pergunta,
                fatos=(
                    "Existem pedidos distintos. Pergunte por onde começar: "
                    + " ou ".join(ACOES_CLIENTE[item] for item in opcoes),
                ),
            )
        if intencao.acao in {"consultar_limite", "solicitar_aumento"}:
            resultado: Atualizacao = {"destino": "credito", "acao": intencao.acao, "contexto": livre}
            if intencao.acao == "solicitar_aumento" and pedido and pedido["valor"] is not None:
                try:
                    livre["limite_pendente"] = valor_na_etapa(pedido["valor"], "valor")
                except ValueError:
                    resultado["acao"] = "corrigir_valor_do_pedido"
            return resultado
        if intencao.acao == "cambio":
            return {
                "destino": "cambio",
                "acao": intencao.acao,
                "moeda": intencao.moeda,
                "contexto": livre,
            }
        return avancar(
            Fase.TRIAGEM, sessao, f"Não entendi qual serviço você quer usar. {ESCOLHA_SERVICO}"
        )

    etapa = sessao.get("etapa", Etapa.CPF)
    sem_saudacao = sem_saudacao_inicial(texto)
    recusou_identificacao = sessao.get("identificacao_recusada")
    em_identificacao = sessao.get("identificacao_solicitada") or etapa == Etapa.NASCIMENTO
    intencao_ia = estado.get("intencao_ia")
    pedido_reconhecido = intencao_ia in ACOES_CLIENTE or (
        estado.get("analise_ia") is None and PEDIDO_DE_ATENDIMENTO.search(sem_saudacao)
    )
    pedido = pedido_de_aumento(sem_saudacao)
    if not em_identificacao and OFERECE_CPF.search(sem_saudacao) and not re.search(r"\d", mensagem):
        return avancar(
            Fase.TRIAGEM,
            sessao,
            "Por enquanto, pode guardar seu CPF. Para dúvidas gerais, é só me contar o que está tentando resolver.",
            fatos=(
                "A pessoa ofereceu informar o CPF, mas a aplicação não está pedindo identificação. Não solicite esse dado.",
                "Para uma dúvida geral, a pessoa pode explicar o que precisa sem enviar documentos. Acolha com respeito.",
            ),
        )
    pergunta_alternativa = (
        _IDENTIFICACAO_SEM_DOCUMENTO.search(sem_saudacao)
        or (em_identificacao or recusou_identificacao)
        and _PERGUNTA_IDENTIFICACAO_ALTERNATIVA.search(sem_saudacao)
        or intencao_ia == "alternativa"
    )
    if (
        pergunta_alternativa
        or intencao_ia == "recusa"
        or RECUSA_IDENTIFICACAO.search(sem_saudacao)
        or (em_identificacao and _RECUSA_CURTA_IDENTIFICACAO.fullmatch(sem_saudacao))
    ):
        contexto: Sessao = {**sessao}
        if "assunto_identificacao" not in contexto and (
            assunto := assunto_publico_identificacao(sem_saudacao)
        ):
            contexto["assunto_identificacao"] = assunto
        return orientar_sem_identificacao(
            contexto, "alternativa" if pergunta_alternativa else "recusa", ferramentas
        )

    if explicacao := explicacao_publica_no_contexto(sem_saudacao, None if pedido else intencao_ia):
        tema, conteudo = explicacao
        return avancar(Fase.TRIAGEM, sessao, conteudo, fatos=fatos_da_explicacao(tema, conteudo))

    if VOLTAR_OPCOES.fullmatch(sem_saudacao) and (em_identificacao or recusou_identificacao):
        livre = Sessao(etapa=Etapa.CPF)
        if "falhas" in sessao:
            livre["falhas"] = sessao["falhas"]
        return avancar(
            Fase.TRIAGEM,
            livre,
            "Podemos mudar de assunto. Posso tirar dúvidas gerais sobre os serviços.",
        )

    if pedido_explicito_de_identificacao(texto):
        if etapa == Etapa.NASCIMENTO:
            return responder_por_regra(Fase.TRIAGEM, sessao, PERGUNTA_NASCIMENTO)
        espera_cpf = contexto_de_identificacao(Etapa.CPF, sessao)
        espera_cpf["identificacao_solicitada"] = True
        return responder_por_regra(
            Fase.TRIAGEM, espera_cpf, pedir_identificacao(espera_cpf.get("assunto_identificacao"))
        )

    if recusou_identificacao:
        assunto = sessao.get("assunto_identificacao")
        if _ACEITAR_EXPLICACAO_PUBLICA.fullmatch(sem_saudacao):
            explicacao = _EXPLICACOES_PUBLICAS.get(assunto, _EXPLICACAO_PUBLICA_IDENTIFICACAO)
            return avancar(
                Fase.TRIAGEM,
                sessao,
                explicacao,
                fatos=(f"Foi aceita uma explicação pública. {explicacao}",),
            )

    if resposta := resposta_publica(texto):
        fatos = (
            (APRESENTACAO_ATENDENTE, "Responda em uma frase e na primeira pessoa.")
            if resposta == APRESENTACAO_ATENDENTE
            else ()
        )
        atualizacao = avancar(Fase.TRIAGEM, sessao, resposta, fatos=fatos)
        if etapa == Etapa.CPF and (
            SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}
        ):
            atualizacao["destino"] = "conversa_publica"
        return atualizacao

    texto = sem_saudacao
    if etapa == Etapa.NASCIMENTO and sessao.get("cpf_candidato"):
        if CORRIGIR_CPF.fullmatch(texto):
            return responder_por_regra(
                Fase.TRIAGEM,
                {
                    **contexto_de_identificacao(Etapa.CPF, sessao),
                    "falhas": sessao.get("falhas", 0),
                    "identificacao_solicitada": True,
                },
                "Claro. Informe o CPF correto para eu conferir os dados.",
            )
        dado_cpf = _ROTULO_CPF.sub("", texto, count=1)
        if dado_cpf != texto or _parece_cpf(dado_cpf):
            try:
                repetido = normalizar_cpf(dado_cpf) == sessao["cpf_candidato"]
            except ValueError:
                repetido = False
            resposta = (
                "Recebi o CPF. Agora só preciso da data de nascimento fictícia, no formato DD/MM/AAAA."
                if repetido
                else "Estou aguardando a data de nascimento no formato DD/MM/AAAA. Para trocar o CPF, diga «Quero corrigir meu CPF»."
            )
            return responder_por_regra(Fase.TRIAGEM, sessao, resposta)
        try:
            nascimento = normalizar_nascimento(_ROTULO_NASCIMENTO.sub("", texto, count=1))
        except ValueError:
            return responder_por_regra(
                Fase.TRIAGEM,
                sessao,
                "Essa data de nascimento não é válida. Confira o dia, o mês e o ano em Dados para testar e envie no formato DD/MM/AAAA.",
            )
        cpf = sessao["cpf_candidato"]
        try:
            autenticado = ferramentas.banco.autenticar(cpf, nascimento)
        except DadosIndisponiveis:
            return responder_por_regra(
                Fase.TRIAGEM,
                sessao,
                f"{ERRO_BASE} Pode reenviar sua data de nascimento em instantes?",
            )
        if autenticado:
            identificada = Sessao(cpf=cpf, etapa=Etapa.ASSUNTO)
            return responder_por_regra(
                Fase.TRIAGEM,
                identificada,
                f"Dados confirmados. {MAIS_OPCOES}",
            )
        falhas = sessao.get("falhas", 0) + 1
        if falhas >= 3:
            return responder_por_regra(
                Fase.ENCERRADO,
                Sessao(etapa=Etapa.ENCERRADO),
                "Não consegui confirmar seus dados após três tentativas. Por segurança, encerrei o atendimento. Até logo!",
            )
        restante = "2 tentativas" if falhas == 1 else "1 tentativa"
        return responder_por_regra(
            Fase.TRIAGEM,
            {
                **contexto_de_identificacao(Etapa.CPF, sessao),
                "falhas": falhas,
                "identificacao_solicitada": True,
            },
            f"Não consegui confirmar os dados informados. Você tem mais {restante}. Informe seu CPF para tentar novamente.",
        )

    dado = _ROTULO_CPF.sub("", texto, count=1)
    if em_identificacao and ("/" in dado or "-" in dado):
        try:
            normalizar_nascimento(_ROTULO_NASCIMENTO.sub("", texto, count=1))
        except ValueError:
            pass
        else:
            return responder_por_regra(
                Fase.TRIAGEM,
                sessao,
                "Nesta etapa, envie primeiro o CPF fictício de Dados para testar. Depois eu peço a data de nascimento.",
            )
    try:
        cpf = normalizar_cpf(dado)
    except ValueError:
        if dado != texto or re.fullmatch(r"[0-9. -]+", dado):
            if recusou_identificacao:
                return avancar(
                    Fase.TRIAGEM,
                    sessao,
                    "Podemos continuar com informações gerais. Se quiser se identificar, diga «Quero me identificar».",
                )
            return responder_por_regra(
                Fase.TRIAGEM,
                {**sessao, "identificacao_solicitada": True},
                "Confira o CPF fictício em Dados para testar. Envie com a pontuação original ou só os 11 dígitos.",
            )
        elif pedido or pedido_reconhecido:
            assunto = "aumento" if pedido else (
                assunto_publico_identificacao(texto) or _ASSUNTOS_DA_INTENCAO.get(intencao_ia)
            )
            if assunto:
                sessao = {**sessao, "assunto_identificacao": assunto}
            if recusou_identificacao:
                oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
                return avancar(
                    Fase.TRIAGEM,
                    sessao,
                    f"{oferta} Se mudar de ideia, diga «Quero me identificar».",
                )
            resposta = pedir_identificacao(assunto)
        else:
            resposta_publica_padrao = (
                _OFERTAS_PUBLICAS.get(sessao.get("assunto_identificacao"), _OFERTA_PUBLICA_GERAL)
                if recusou_identificacao
                else ESCOLHA_SERVICO
            )
            return {"destino": "conversa_publica", "resposta": resposta_publica_padrao}
        return avancar(Fase.TRIAGEM, {**sessao, "identificacao_solicitada": True}, resposta)
    iniciou_identificacao = contexto_de_identificacao(Etapa.NASCIMENTO, sessao)
    iniciou_identificacao["cpf_candidato"] = cpf
    return responder_por_regra(Fase.TRIAGEM, iniciou_identificacao, PERGUNTA_NASCIMENTO)


def _parece_cpf(texto: str) -> bool:
    digitos = texto.replace(".", "").replace("-", "").replace(" ", "")
    return len(digitos) == 11 and digitos.isdecimal()
