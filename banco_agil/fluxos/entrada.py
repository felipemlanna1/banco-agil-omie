"""Controles de entrada e respostas transversais da conversa."""

import re

from banco_agil.fluxos.estado import Atualizacao, EstadoTurno, Etapa, Fase, Sessao, avancar
from banco_agil.linguagem import ESCOLHA_SERVICO, texto_simples


PEDIDO_DE_SAIDA = re.compile(
    r"(?:(?:por favor|obrigad[oa]),? )?"
    r"(?:"
    r"(?:(?:quero|gostaria de|preciso|pode|podemos|vamos) )?"
    r"(?:"
    r"(?:sair|encerrar|encerre|terminar|termine|finalizar|finalize|fechar|feche|tchau|ate logo)"
    r"(?: (?:o |a |do |da |meu |minha |este |esta |esse |essa )?(?:atendimento|conversa|sessao))?"
    r"(?: (?:agora|por aqui))?"
    r"|parar (?:por aqui|(?:o |a |meu |minha |este |esta )?(?:atendimento|conversa|sessao))"
    r")"
    r"|(?:eu )?nao (?:quero|desejo|pretendo) (?:continuar|seguir) (?:com )?"
    r"(?:o |a |meu |minha |este |esta |esse |essa )?(?:atendimento|conversa|sessao)"
    r")"
    r"(?:[.!?,;]? (?:por favor|obrigad[oa]))?"
)
CPF_NO_ASSUNTO = re.compile(r"(?<!\d)\d{3}[. -]?\d{3}[. -]?\d{3}[. -]?\d{2}(?!\d)")
TEMA_SCORE = re.compile(r"\b(?:score|escore|pontuacao de credito|nota de credito)\b")
DUVIDA_SCORE = re.compile(r"\b(?:qual|como|quanto|saber|ver|vejo|consultar|explicar|entender|mostrar|encontrar|encontro)\b")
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
    if texto in {"sim", "aceito", "quero", "claro", "sim, por favor", "sim, quero",
                 "sim, podemos seguir", "pode continuar"}:
        return True
    if (etapa, texto) in {(Etapa.CONVITE, "pode fazer a entrevista"), (Etapa.REANALISE, "pode reanalisar")}:
        return True
    if etapa == Etapa.CONVITE and texto in {
        "nao quero fazer a entrevista", "nao quero fazer entrevista",
        "nao quero continuar a entrevista", "nao quero continuar com a entrevista",
    }:
        return False
    if texto in {"nao", "nao quero", "prefiro nao", "nao, obrigado", "nao, obrigada",
                 "prefiro deixar para depois", "vamos deixar para depois", "dessa vez nao"}:
        return False
    return None


def encerrar_atendimento(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Atendimento encerrado. Até logo!",
        fatos=("Atendimento encerrado pelo fluxo. Despeça-se e não solicite novas informações.",),
    )


def responder_conversa_encerrada(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Este atendimento já terminou. Inicie uma nova conversa.",
        fatos=("A sessão já foi encerrada. Para continuar, é necessário iniciar outro atendimento.",),
    )


def orientar_privacidade(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"]
    if sessao.get("opcoes_pendentes") and sessao.get("cpf"):
        sessao = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    if estado.get("intencao_ia") == "documento":
        return avancar(
            estado["fase"], sessao,
            "O chat não recupera números de documentos. Se você quer testar a identificação, use os exemplos fictícios em Dados para testar.",
            fatos=(
                "Este chat não é um serviço de recuperação de CPF ou de número de documento. A solicitação foi recusada e nenhum documento foi consultado neste turno.",
                "Fique na recuperação do documento. Se a pessoa perguntar pelos exemplos fictícios, indique Dados para testar. "
                "Deixe de fora autenticação, outros serviços e assuntos de armazenamento ou retenção.",
            ),
        )
    proximo_passo = (
        ESCOLHA_SERVICO
        if sessao.get("etapa") in {None, Etapa.CPF, Etapa.ASSUNTO} and not sessao.get("identificacao_solicitada")
        else "Para continuar com o seu atendimento, responda à pergunta anterior."
    )
    return avancar(
        estado["fase"], sessao, f"Os dados de outros clientes são privados. {proximo_passo}",
        fatos=("Solicitação de dados de terceiros ou dados internos recusada. Nenhum dado foi consultado.",),
    )


def explicar_score(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"], sessao,
        "O score é usado na análise de aumento de limite. Este atendimento não oferece consulta avulsa à pontuação. "
        "Posso explicar como ela entra na avaliação.",
        fatos=(
            "Consulta avulsa de score não está disponível, mesmo para a própria conta identificada. Nenhum score foi consultado.",
            "O score é usado na análise de um pedido de aumento. Se um pedido for recusado, uma entrevista opcional pode recalcular o score.",
            "Explique o uso do score nesta demonstração. Não sugira um processo externo. "
            "Responda sem abrir um pedido, solicitar valor ou pedir identificação.",
        ),
    )


def orientar_fora_do_escopo(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"], sessao,
        "Este é o atendimento do Banco Ágil. Estou à disposição para dúvidas sobre crédito e câmbio.",
        fatos=(
            "O pedido entendido está fora do atendimento do Banco Ágil e nenhum dado foi consultado.",
            "Reconheça brevemente o assunto específico do pedido, explique com cordialidade que fica fora do chat bancário "
            "e ofereça ajuda apenas se houver um próximo passo útil. Evite um menu, não diga que não entendeu, e não execute o pedido.",
        ),
    )
