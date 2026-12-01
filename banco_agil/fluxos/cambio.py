"""Escolha da moeda e consulta autorizada da cotação."""

from decimal import Decimal
import re

from langgraph.runtime import Runtime

from banco_agil.fluxos.entrada import orientar_privacidade
from banco_agil.fluxos.estado import Atualizacao, EstadoTurno, Etapa, Fase, Ferramentas, Sessao, avancar, responder_por_regra
from banco_agil.integracoes import CotacaoIndisponivel, extrair_preferencia_de_moeda, moedas_na_mensagem, texto_apos_recusa
from banco_agil.linguagem import texto_simples


PERGUNTA_MOEDA = "Qual moeda deseja consultar em reais? Por exemplo, dólar (USD), euro (EUR) ou libra (GBP)."
ESCOLHER_OUTRA_MOEDA = (
    "Digite o nome ou código da moeda que você procura. "
    "Se preferir consultar seu limite ou pedir um aumento, use «Voltar às opções»."
)
EXEMPLOS_ALTERNATIVOS_MOEDA = (
    "Podemos tentar outras moedas, como dólar canadense (CAD), iene (JPY) ou franco suíço (CHF). "
    "Digite uma moeda ou use «Voltar às opções» para mudar de assunto."
)
DESISTENCIA_CAMBIO = re.compile(
    r"(?:nao|nao quero(?: mais| (?:a |uma )?cotacao)?|dispenso|deix[ae] (?:pra|para) la|"
    r"(?:quero |pode )?cancelar(?: (?:a |essa )?cotacao)?)"
    r"(?:,? (?:obrigad[oa]|por favor))?"
)
RECUSA_EXEMPLOS_CAMBIO = re.compile(
    r"(?:(?:nao,? )?(?:quero )?nenhuma(?: (?:dessas|destas|das (?:moedas|opcoes)))?|"
    r"(?:quero |prefiro )?outra moeda|outras opcoes)"
    r"(?:,? (?:obrigad[oa]|por favor)|"
    r"(?:[.,;] *(?:mas )?| mas )(?:(?:so|somente|apenas) )?(?P<preferencia>.+))?"
)


def brl_cotacao(valor: Decimal) -> str:
    # A cotação unitária mantém quatro casas; os valores de limite têm duas.
    formatado = f"{valor:,.4f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def responder_cambio(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    espera_moeda = Sessao(cpf=sessao["cpf"], etapa=Etapa.MOEDA)
    sugeriu_outras = sessao.get("sugeriu_outras_moedas", False)
    if sugeriu_outras:
        espera_moeda["sugeriu_outras_moedas"] = True
    mensagem = estado["mensagem"]
    if estado.get("acao") == "cambio":
        moeda = estado.get("moeda")
    else:
        texto = texto_simples(mensagem)
        if DESISTENCIA_CAMBIO.fullmatch(texto):
            livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
            return avancar(Fase.TRIAGEM, livre, "Tudo bem, deixamos o câmbio de lado. Como posso ajudar?")
        recusa_exemplos = RECUSA_EXEMPLOS_CAMBIO.fullmatch(texto)
        preferencia = recusa_exemplos["preferencia"] if recusa_exemplos else texto_apos_recusa(texto)
        moeda = extrair_preferencia_de_moeda(preferencia) if preferencia is not None else None
        if recusa_exemplos and moeda is None:
            espera_moeda["sugeriu_outras_moedas"] = True
            pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else EXEMPLOS_ALTERNATIVOS_MOEDA
            fatos = (
                "A pessoa rejeitou os exemplos. Peça nome ou código livre e ofereça voltar aos serviços."
                if sugeriu_outras else
                "A pessoa rejeitou os exemplos. Sugira CAD, JPY ou CHF e aguarde uma escolha."
            )
            return avancar(Fase.CAMBIO, espera_moeda, pergunta, fatos=(fatos,))
        if preferencia != texto and moeda is None:
            pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else (
                "Tudo bem, deixamos essa cotação de lado. Qual moeda você prefere consultar? "
                "Para voltar às opções, diga 'mudar de assunto'."
            )
            return avancar(Fase.CAMBIO, espera_moeda, pergunta)
    if moeda is None:
        alternativas = moedas_na_mensagem(mensagem)
        if len(alternativas) > 1:
            return avancar(Fase.CAMBIO, espera_moeda, f"Você mencionou {', '.join(sorted(alternativas))}. Qual moeda prefere consultar?")
        pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else PERGUNTA_MOEDA
        return avancar(Fase.CAMBIO, espera_moeda, pergunta)
    try:
        cotacao = runtime.context.cotar(moeda)
    except (CotacaoIndisponivel, ValueError):
        return responder_por_regra(
            Fase.CAMBIO, espera_moeda,
            "A cotação dessa moeda está indisponível agora. Você pode tentar novamente ou escolher outra moeda.",
        )
    resposta = (
        f"Cotação de {cotacao.par}: {brl_cotacao(cotacao.valor)} por unidade. "
        f"Fonte: {cotacao.fonte} · atualização: {cotacao.instante}. Obrigado pela consulta. Estou por aqui se precisar."
    )
    fatos = (
        f"Cotação de {cotacao.par}: {brl_cotacao(cotacao.valor)} por unidade. Fonte: {cotacao.fonte}. Atualização: {cotacao.instante}.",
        "Só a consulta de câmbio foi concluída. A sessão continua autenticada e aceita outro pedido. Agradeça sem encerrar toda a conversa.",
    )
    livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    return avancar(Fase.TRIAGEM, livre, resposta, fatos=fatos)
