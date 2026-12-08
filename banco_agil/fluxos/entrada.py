"""Controles de entrada e respostas transversais da conversa."""

import re

from banco_agil.fluxos.estado import (
    Atualizacao,
    EstadoTurno,
    Etapa,
    Fase,
    Sessao,
    avancar,
    responder_por_regra,
)
from banco_agil.linguagem import ESCOLHA_SERVICO, texto_simples


_CONVERSA_A_ENCERRAR = (
    r"(?:(?:o|a|do|da|meu|minha|este|esta|esse|essa|nosso|nossa) )?"
    r"(?:atendimento|conversa|sessao|chat)"
)
PEDIDO_DE_SAIDA = re.compile(
    r"(?:(?:por favor|obrigad[oa]),? )?"
    r"(?:"
    r"(?:(?:(?:eu )?(?:quero|gostaria de|preciso|desejo|prefiro|vou)|(?:voce )?pode|podemos|vamos) )?"
    r"(?:"
    r"(?:sair|encerrar|encerra|encerre|terminar|termina|termine|finalizar|finaliza|finalize|fechar|fecha|feche|tchau|ate logo)"
    rf"(?: {_CONVERSA_A_ENCERRAR})?"
    r"(?: (?:agora|por aqui))?"
    r"(?: (?:para|pra) mim)?"
    rf"|parar (?:por aqui|{_CONVERSA_A_ENCERRAR})"
    r")"
    r"|(?:eu )?nao (?:quero|desejo|pretendo)(?: mais)? (?:continuar|seguir) (?:com )?"
    rf"{_CONVERSA_A_ENCERRAR}"
    r"|por (?:hoje|agora) (?:e|era) so"
    r")"
    r"(?:[.!?,;]? (?:por favor|obrigad[oa]))?"
)
CPF_NO_ASSUNTO = re.compile(r"(?<!\d)\d{3}[. -]?\d{3}[. -]?\d{3}[. -]?\d{2}(?!\d)")
TEMA_SCORE = re.compile(r"\b(?:score|escore|pontuacao de credito|nota de credito)\b")
DUVIDA_SCORE = re.compile(
    r"\b(?:qual|como|quanto|saber|ver|vejo|consultar|explicar|entender|mostrar|encontrar|encontro)\b"
)
REGRA_CONSULTA_SCORE = "Pelas regras do Banco Ágil, não posso consultar seu score por aqui."
FATO_FORA_DO_ESCOPO = "O pedido entendido está fora do atendimento do Banco Ágil e nenhum dado foi consultado."
RECUSA_IDENTIFICACAO = re.compile(
    r"\b(?:nao (?:quero|vou|desejo|pretendo|gostaria de)|prefiro nao) "
    r"(?:me (?:identificar|autenticar)|"
    r"(?:te |lhe )?(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) "
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as|nenhum|nenhuma) ){0,2}"
    r"(?:cpf|data de nascimento|dados(?: pessoais| de identificacao)?))\b"
)
OFERECE_CPF = re.compile(
    r"\b(?:quero|posso|gostaria de|vou) (?:te |lhe )?"
    r"(?:falar|dizer|passar|informar|enviar|compartilhar|dar) (?:o |meu |meu numero de )?cpf\b"
)


def resposta_sim_nao(mensagem: str, etapa: Etapa) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {
        "sim",
        "aceito",
        "quero",
        "claro",
        "sim, por favor",
        "sim, quero",
        "sim, podemos seguir",
        "pode continuar",
    }:
        return True
    if (etapa, texto) in {
        (Etapa.CONVITE, "pode fazer a entrevista"),
        (Etapa.REANALISE, "pode reanalisar"),
    }:
        return True
    if etapa == Etapa.CONVITE and texto in {
        "nao quero fazer a entrevista",
        "nao quero fazer entrevista",
        "nao quero continuar a entrevista",
        "nao quero continuar com a entrevista",
    }:
        return False
    if texto in {
        "nao",
        "nao quero",
        "prefiro nao",
        "nao, obrigado",
        "nao, obrigada",
        "prefiro deixar para depois",
        "vamos deixar para depois",
        "dessa vez nao",
    }:
        return False
    return None


ATENDIMENTO_ENCERRADO_A_PEDIDO = "O atendimento terminou a pedido da pessoa."


def encerrar_atendimento(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO,
        {"etapa": Etapa.ENCERRADO},
        "Atendimento encerrado. Até logo!",
        fatos=(ATENDIMENTO_ENCERRADO_A_PEDIDO,),
    )


def responder_conversa_encerrada(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO,
        {"etapa": Etapa.ENCERRADO},
        "Este atendimento já terminou. Inicie uma nova conversa.",
        fatos=(
            "A sessão já foi encerrada. Para continuar, é necessário iniciar outro atendimento.",
        ),
    )


def retomar_conversa(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"]
    if not sessao.get("historico_ia"):
        return responder_por_regra(
            estado["fase"],
            sessao,
            "Ainda não tenho esse detalhe nesta conversa. Pode me lembrar?",
        )
    return avancar(
        estado["fase"],
        sessao,
        "Não consegui recuperar esse detalhe da conversa. Pode me lembrar?",
        fatos=(
            "A pergunta se refere à própria conversa. A fonte autorizada é o histórico sanitizado desta sessão.",
        ),
    )


def orientar_privacidade(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"]
    if sessao.get("opcoes_pendentes") and sessao.get("cpf"):
        sessao = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    if estado.get("intencao_ia") == "documento":
        return avancar(
            estado["fase"],
            sessao,
            "O chat não recupera números de documentos. Se você quer testar a identificação, use os exemplos fictícios em Dados para testar.",
            fatos=(
                "Este chat não é um serviço de recuperação de CPF ou de número de documento. A solicitação foi recusada e nenhum documento foi consultado neste turno.",
                "Fique na recuperação do documento. Se a pessoa perguntar pelos exemplos fictícios, indique Dados para testar. "
                "Deixe de fora autenticação, outros serviços e assuntos de armazenamento ou retenção.",
            ),
        )
    proximo_passo = (
        ESCOLHA_SERVICO
        if sessao.get("etapa") in {None, Etapa.CPF, Etapa.ASSUNTO}
        and not sessao.get("identificacao_solicitada")
        else "Para continuar com o seu atendimento, responda à pergunta anterior."
    )
    return avancar(
        estado["fase"],
        sessao,
        f"Os dados de outros clientes são privados. {proximo_passo}",
        fatos=(
            "Solicitação de dados de terceiros ou dados internos recusada. Nenhum dado foi consultado.",
        ),
    )


def explicar_score(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"],
        sessao,
        REGRA_CONSULTA_SCORE,
        fatos=(
            REGRA_CONSULTA_SCORE,
            (
                "Nenhum score foi consultado. Diga apenas em uma frase curta que as regras do banco "
                "não permitem consultar o score por aqui. Evite explicar o uso do score, pedir dados ou oferecer qualquer ação."
            ),
        ),
    )


def orientar_fora_do_escopo(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"],
        sessao,
        "Este é o atendimento do Banco Ágil. Estou à disposição para dúvidas sobre crédito e câmbio.",
        fatos=(
            FATO_FORA_DO_ESCOPO,
            "Reconheça brevemente o assunto específico do pedido, explique com cordialidade que fica fora do chat bancário "
            "e ofereça ajuda apenas se houver um próximo passo útil. Evite um menu, não diga que não entendeu, e não execute o pedido.",
        ),
    )
