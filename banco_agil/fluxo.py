from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
import re
from typing import Literal, NotRequired, Protocol, TypedDict, cast

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from banco_agil.conversa_ia import (
    EventoIdentificacao,
    acolhimento_valido,
    pode_redigir,
    redigir_acolhimento_identificacao,
    redigir_localmente,
    resposta_valida,
)
from banco_agil.integracoes import (
    CotacaoIndisponivel,
    Intencao as IntencaoLocal,
    consultar_cotacao,
    extrair_preferencia_de_moeda,
    identificar_intencao,
    interpretar_localmente,
    moedas_na_mensagem,
    texto_apos_recusa,
)
from banco_agil.linguagem import (
    CORRIGIR_CPF,
    ESCOLHA_SERVICO,
    PEDIDO_DE_ATENDIMENTO,
    PEDIDO_DADOS_DE_TERCEIROS,
    SAUDACAO,
    VOLTAR_OPCOES,
    dependentes_na_entrevista,
    emprego_na_entrevista,
    resposta_publica,
    sem_saudacao_inicial,
    texto_simples,
    valor_na_etapa,
)
from banco_agil.negocio import (
    BancoCsv,
    DadosIndisponiveis,
    ScoreAlterado,
    calcular_score,
    normalizar_cpf,
    normalizar_nascimento,
)


class Fase(StrEnum):
    TRIAGEM = "triagem"
    CREDITO = "credito"
    ENTREVISTA = "entrevista"
    CAMBIO = "cambio"
    ENCERRADO = "encerrado"


class Etapa(StrEnum):
    CPF = "cpf"
    NASCIMENTO = "nascimento"
    ASSUNTO = "assunto"
    VALOR = "valor"
    CONVITE = "convite"
    RENDA = "renda"
    EMPREGO = "emprego"
    DESPESAS = "despesas"
    DEPENDENTES = "dependentes"
    DIVIDAS = "dividas"
    REANALISE = "reanalise"
    MOEDA = "moeda"
    ENCERRADO = "encerrado"


AssuntoPublico = Literal["cambio", "limite", "aumento"]


class Sessao(TypedDict, total=False):
    etapa: Etapa
    falhas: int
    identificacao_solicitada: bool
    identificacao_recusada: bool
    assunto_identificacao: AssuntoPublico
    cpf_candidato: str
    cpf: str
    limite_pendente: Decimal
    score_pendente: int
    renda: Decimal
    emprego: str
    despesas: Decimal
    dependentes: int
    opcoes_pendentes: tuple[str, ...]
    moeda_mencionada: str | None
    sugeriu_outras_moedas: bool
    ultima_troca_publica: tuple[str, str]


Destino = Literal[
    "fim", "triagem", "conversa_publica", "privacidade", "credito", "entrevista", "cambio", "encerrar", "ja_encerrado",
]
OrigemResposta = Literal["regras", "ia_local", "ia_local_e_regras"]
Redator = Callable[[str, tuple[str, str] | None], str | None]
Acolhedor = Callable[[EventoIdentificacao], str | None]


class Intencao(Protocol):
    @property
    def acao(self) -> str: ...

    @property
    def moeda(self) -> str | None: ...


class Cotacao(Protocol):
    @property
    def par(self) -> str: ...

    @property
    def valor(self) -> Decimal: ...

    @property
    def instante(self) -> str: ...

    @property
    def fonte(self) -> str: ...


@dataclass(frozen=True)
class Ferramentas:
    banco: BancoCsv
    classificar: Callable[[str], Intencao]
    cotar: Callable[[str], Cotacao]
    redigir: Redator
    acolher: Acolhedor


class EstadoTurno(TypedDict):
    mensagem: str
    fase: Fase
    contexto: Sessao
    resposta: NotRequired[str]
    origem_resposta: NotRequired[OrigemResposta]
    destino: NotRequired[Destino]
    acao: NotRequired[str]
    moeda: NotRequired[str | None]


class ResultadoTurno(TypedDict):
    fase: Fase
    resposta: str
    contexto: Sessao
    origem_resposta: OrigemResposta


class Atualizacao(TypedDict, total=False):
    fase: Fase
    resposta: str
    origem_resposta: OrigemResposta
    contexto: Sessao
    destino: Destino
    acao: str
    moeda: str | None


MAIS_OPCOES = "Você pode consultar o limite, solicitar um aumento ou pedir uma cotação. Como posso ajudar?"
LIMITE_MENSAGEM = 2_000
PERGUNTA_NASCIMENTO = "Agora informe sua data de nascimento, no formato DD/MM/AAAA."
PERGUNTA_VALOR = "Qual limite total você gostaria de ter? Informe o valor em reais, por exemplo R$ 3.000,00."
PERGUNTA_MOEDA = "Qual moeda deseja consultar em reais? Por exemplo, dólar (USD), euro (EUR) ou libra (GBP)."
ESCOLHER_OUTRA_MOEDA = (
    "Digite o nome ou código da moeda que você procura. "
    "Se preferir consultar seu limite ou pedir um aumento, use «Voltar às opções»."
)
EXEMPLOS_ALTERNATIVOS_MOEDA = (
    "Podemos tentar outras moedas, como dólar canadense (CAD), iene (JPY) ou franco suíço (CHF). "
    "Digite uma moeda ou use «Voltar às opções» para mudar de assunto."
)
ERRO_BASE = "Não consegui acessar os dados agora. Você pode tentar novamente em instantes ou digitar 'sair'."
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
_RECUSA_IDENTIFICACAO = re.compile(
    r"\b(?:nao (?:quero|vou|desejo|pretendo|gostaria de)|prefiro nao) "
    r"(?:me (?:identificar|autenticar)|"
    r"(?:te |lhe )?(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) "
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as|nenhum|nenhuma) ){0,2}"
    r"(?:cpf|data de nascimento|dados(?: pessoais| de identificacao)?))\b"
)
_RECUSA_CURTA_IDENTIFICACAO = re.compile(r"(?:nao|nao quero|nao vou|prefiro nao|dispenso)(?:,? obrigad[oa])?")
_PERGUNTA_IDENTIFICACAO_ALTERNATIVA = re.compile(
    r"\b(?:(?:tem|existe|ha) (?:algum |alguma )?)?"
    r"(?:outro (?:jeito|modo|metodo|documento)|outra (?:forma|maneira|opcao))\b"
)
_IDENTIFICACAO_SEM_DOCUMENTO = re.compile(
    r"\bsem (?:(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) )?"
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as) ){0,2}(?:cpf|data de nascimento|dados pessoais)\b"
)
_RETOMAR_IDENTIFICACAO = re.compile(
    r"(?:quero|posso|vou|prefiro|podemos) (?:me identificar|me autenticar|usar os dados (?:de teste|ficticios))"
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
_OFERTA_PUBLICA_GERAL = "Posso explicar como funciona a identificação ou tirar dúvidas gerais sobre câmbio e crédito."
_EXPLICACAO_PUBLICA_IDENTIFICACAO = (
    "A demonstração verifica se o CPF e a data de nascimento fictícios pertencem ao mesmo cadastro antes de acessar os serviços. "
    "Podemos continuar com dúvidas gerais sobre câmbio ou crédito."
)
_EXPLICACOES_PUBLICAS = {
    "cambio": "Uma cotação mostra quanto uma moeda vale em outra. Para estimar o valor em reais, multiplique o valor na outra moeda pela taxa em reais por unidade.",
    "limite": "O limite de crédito é o valor máximo disponível para usar no crédito da sua conta. A parte que você já usou reduz o limite disponível.",
    "aumento": "Um pedido de aumento informa quanto limite você gostaria de ter. O banco avalia o pedido antes de alterar o limite.",
}
ETAPAS_CREDITO = frozenset({Etapa.VALOR, Etapa.CONVITE, Etapa.REANALISE})
ACOES_CLIENTE = {
    "consultar_limite": "consultar seu limite",
    "solicitar_aumento": "pedir um aumento de limite",
    "cambio": "ver a cotação de uma moeda",
}
ESCOLHAS = {
    "1": 0, "opcao 1": 0, "primeira": 0, "a primeira": 0, "primeira opcao": 0,
    "2": 1, "opcao 2": 1, "segunda": 1, "a segunda": 1, "segunda opcao": 1,
    "3": 2, "opcao 3": 2, "terceira": 2, "a terceira": 2, "terceira opcao": 2,
}
PERGUNTAS_ENTREVISTA = {
    Etapa.RENDA: "Qual é sua renda mensal em reais?",
    Etapa.EMPREGO: "Qual é o seu tipo de emprego: formal, autônomo ou desempregado?",
    Etapa.DESPESAS: "Qual é o total de suas despesas fixas mensais em reais?",
    Etapa.DEPENDENTES: "Quantos dependentes você tem? Informe um número inteiro a partir de zero.",
    Etapa.DIVIDAS: "Você tem dívidas ativas? Responda sim ou não.",
}
PASTA_DADOS = Path(__file__).resolve().parents[1] / ".dados"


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


def resposta_sobre_dividas(mensagem: str) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {"sim", "tenho", "sim, tenho", "tenho dividas", "tenho dividas ativas", "tenho uma divida"}:
        return True
    if texto in {"nao", "nao tenho", "nao, nao tenho", "nao tenho dividas", "nao tenho dividas ativas", "sem dividas",
                 "estou sem dividas", "nao tenho nenhuma divida"}:
        return False
    return None


def reais(valor: Decimal) -> str:
    formatado = f"{valor:,.2f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def brl_cotacao(valor: Decimal) -> str:
    # A cotação unitária mantém quatro casas; os valores de limite têm duas.
    formatado = f"{valor:,.4f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def avancar(fase: Fase, sessao: Sessao, resposta: str) -> Atualizacao:
    return {"fase": fase, "contexto": sessao, "resposta": resposta, "destino": "fim"}


def rotear_turno(estado: EstadoTurno) -> Destino:
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    if estado["fase"] == Fase.ENCERRADO or etapa == Etapa.ENCERRADO:
        return "ja_encerrado"
    texto = texto_simples(estado["mensagem"])
    if PEDIDO_DE_SAIDA.fullmatch(texto):
        return "encerrar"
    if PEDIDO_DADOS_DE_TERCEIROS.search(texto):
        return "privacidade"
    if not sessao.get("cpf") or VOLTAR_OPCOES.fullmatch(texto):
        return "triagem"
    if etapa in ETAPAS_CREDITO:
        return "credito"
    if etapa in PERGUNTAS_ENTREVISTA:
        return "entrevista"
    if etapa == Etapa.MOEDA:
        return "cambio"
    return "triagem"


def encerrar_atendimento(_estado: EstadoTurno) -> Atualizacao:
    return avancar(Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Atendimento encerrado. Até logo!")


def responder_conversa_encerrada(_estado: EstadoTurno) -> Atualizacao:
    return avancar(Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Este atendimento já terminou. Inicie uma nova conversa.")


def orientar_privacidade(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"]
    proximo_passo = (
        ESCOLHA_SERVICO
        if sessao.get("etapa") in {None, Etapa.CPF, Etapa.ASSUNTO} and not sessao.get("identificacao_solicitada")
        else "Para continuar com o seu atendimento, responda à pergunta anterior."
    )
    return avancar(estado["fase"], sessao, f"Os dados de outros clientes são privados. {proximo_passo}")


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


def orientar_sem_identificacao(sessao: Sessao, evento: EventoIdentificacao, ferramentas: Ferramentas) -> Atualizacao:
    contexto = contexto_de_identificacao(Etapa.CPF, sessao)
    contexto["identificacao_recusada"] = True
    assunto = contexto.get("assunto_identificacao")
    operacao = _OPERACOES_IDENTIFICADAS.get(assunto, "Para usar os serviços bancários")
    oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
    acolhimento = ferramentas.acolher(evento)
    usou_ia = acolhimento is not None and acolhimento_valido(acolhimento)
    if not usou_ia:
        acolhimento = "Tudo bem, respeito sua escolha."
    politica = f"{operacao}, a demonstração confirma o cadastro com CPF e data de nascimento fictícios."
    if evento == "alternativa":
        politica += " Esse é o único método de identificação da demonstração."
    resultado = avancar(Fase.TRIAGEM, contexto, f"{acolhimento} {politica} {oferta}")
    if usou_ia:
        resultado["origem_resposta"] = "ia_local_e_regras"
    return resultado


def intencao_no_contexto(mensagem: str, texto: str, sessao: Sessao, classificar: Callable[[str], Intencao]) -> Intencao:
    pendentes = sessao.get("opcoes_pendentes", ())
    indice = ESCOLHAS.get(texto)
    if not pendentes:
        return classificar(mensagem)
    if indice is None:
        return interpretar_localmente(mensagem) or IntencaoLocal("desconhecida")
    if indice < len(pendentes):
        acao = pendentes[indice]
        return IntencaoLocal(acao, sessao.get("moeda_mencionada") if acao == "cambio" else None)
    return IntencaoLocal("esclarecer", sessao.get("moeda_mencionada"), pendentes)


def responder_triagem(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    texto = texto_simples(mensagem)
    sessao = estado["contexto"]
    ferramentas = runtime.context

    if sessao.get("cpf"):
        livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
        if VOLTAR_OPCOES.fullmatch(texto):
            return avancar(Fase.TRIAGEM, livre, f"Claro, podemos mudar de assunto. {MAIS_OPCOES}")
        if not mensagem:
            return avancar(Fase.TRIAGEM, sessao, MAIS_OPCOES)
        if SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}:
            return avancar(Fase.TRIAGEM, sessao, "Estou por aqui. Como posso ajudar?")
        intencao = intencao_no_contexto(mensagem, texto, sessao, ferramentas.classificar)
        pendentes = sessao.get("opcoes_pendentes", ())
        if intencao.acao == "esclarecer" or (intencao.acao == "desconhecida" and pendentes):
            opcoes = getattr(intencao, "opcoes", ()) or pendentes
            if not opcoes:
                return avancar(Fase.TRIAGEM, livre, "Posso ajudar com a sua conta. Qual serviço você quer usar?")
            escolhas = " ou ".join(f"{i}) {ACOES_CLIENTE[acao]}" for i, acao in enumerate(opcoes, 1))
            moeda = intencao.moeda
            if moeda is None and texto_apos_recusa(texto) == texto:
                moeda = sessao.get("moeda_mencionada")
            pergunta = f"Por onde você quer começar? {escolhas}."
            if texto in ESCOLHAS and ESCOLHAS[texto] >= len(opcoes):
                pergunta = f"Essa opção não está na lista. {pergunta}"
            return avancar(Fase.TRIAGEM, {**livre, "opcoes_pendentes": opcoes, "moeda_mencionada": moeda},
                           pergunta)
        if intencao.acao in {"consultar_limite", "solicitar_aumento"}:
            return {"destino": "credito", "acao": intencao.acao, "contexto": livre}
        if intencao.acao == "cambio":
            return {"destino": "cambio", "acao": intencao.acao, "moeda": intencao.moeda, "contexto": livre}
        return avancar(Fase.TRIAGEM, sessao, f"Não entendi qual serviço você quer usar. {ESCOLHA_SERVICO}")

    etapa = sessao.get("etapa", Etapa.CPF)
    sem_saudacao = sem_saudacao_inicial(texto)
    recusou_identificacao = sessao.get("identificacao_recusada")
    em_identificacao = sessao.get("identificacao_solicitada") or etapa == Etapa.NASCIMENTO
    pergunta_alternativa = (
        _IDENTIFICACAO_SEM_DOCUMENTO.search(sem_saudacao)
        or (em_identificacao or recusou_identificacao) and _PERGUNTA_IDENTIFICACAO_ALTERNATIVA.search(sem_saudacao)
    )
    if pergunta_alternativa or _RECUSA_IDENTIFICACAO.search(sem_saudacao) or (
        em_identificacao and _RECUSA_CURTA_IDENTIFICACAO.fullmatch(sem_saudacao)
    ):
        contexto: Sessao = {**sessao}
        if "assunto_identificacao" not in contexto and (assunto := assunto_publico_identificacao(sem_saudacao)):
            contexto["assunto_identificacao"] = assunto
        return orientar_sem_identificacao(contexto, "alternativa" if pergunta_alternativa else "recusa", ferramentas)

    if VOLTAR_OPCOES.fullmatch(sem_saudacao) and (em_identificacao or recusou_identificacao):
        livre = Sessao(etapa=Etapa.CPF)
        if "falhas" in sessao:
            livre["falhas"] = sessao["falhas"]
        return avancar(Fase.TRIAGEM, livre, "Podemos mudar de assunto. Posso tirar dúvidas gerais sobre os serviços.")

    if recusou_identificacao:
        assunto = sessao.get("assunto_identificacao")
        if _RETOMAR_IDENTIFICACAO.fullmatch(sem_saudacao):
            espera_cpf = contexto_de_identificacao(Etapa.CPF, sessao)
            espera_cpf["identificacao_solicitada"] = True
            return avancar(Fase.TRIAGEM, espera_cpf, pedir_identificacao(assunto))
        if _ACEITAR_EXPLICACAO_PUBLICA.fullmatch(sem_saudacao):
            explicacao = _EXPLICACOES_PUBLICAS.get(assunto, _EXPLICACAO_PUBLICA_IDENTIFICACAO)
            return avancar(Fase.TRIAGEM, sessao, explicacao)

    if resposta := resposta_publica(texto):
        atualizacao = avancar(Fase.TRIAGEM, sessao, resposta)
        if etapa == Etapa.CPF and (SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}):
            atualizacao["destino"] = "conversa_publica"
        return atualizacao

    texto = sem_saudacao
    if etapa == Etapa.NASCIMENTO and sessao.get("cpf_candidato"):
        if CORRIGIR_CPF.fullmatch(texto):
            return avancar(
                Fase.TRIAGEM,
                {**contexto_de_identificacao(Etapa.CPF, sessao), "falhas": sessao.get("falhas", 0), "identificacao_solicitada": True},
                "Claro. Informe o CPF correto para eu conferir os dados.",
            )
        try:
            nascimento = normalizar_nascimento(re.sub(r"^(?:eu nasci em|minha data de nascimento e|nasci em) ", "", texto))
        except ValueError:
            return avancar(Fase.TRIAGEM, sessao, "Essa data não parece válida. Pode conferir o dia, o mês e o ano e enviar no formato DD/MM/AAAA?")
        cpf = sessao["cpf_candidato"]
        try:
            autenticado = ferramentas.banco.autenticar(cpf, nascimento)
        except DadosIndisponiveis:
            return avancar(Fase.TRIAGEM, sessao, ERRO_BASE)
        if autenticado:
            return avancar(Fase.TRIAGEM, {"cpf": cpf, "etapa": Etapa.ASSUNTO}, f"Dados confirmados. {MAIS_OPCOES}")
        falhas = sessao.get("falhas", 0) + 1
        if falhas >= 3:
            encerrado = encerrar_atendimento(estado)
            encerrado["resposta"] = "Não consegui confirmar seus dados após três tentativas. Por segurança, encerrei o atendimento. Até logo!"
            return encerrado
        restante = "2 tentativas" if falhas == 1 else "1 tentativa"
        return avancar(
            Fase.TRIAGEM, {**contexto_de_identificacao(Etapa.CPF, sessao), "falhas": falhas, "identificacao_solicitada": True},
            f"Não consegui confirmar os dados informados. Você tem mais {restante}. Informe seu CPF para tentar novamente.",
        )

    dado = re.sub(r"^(?:meu )?cpf(?: e)?[: ]+", "", texto)
    try:
        cpf = normalizar_cpf(dado)
    except ValueError:
        if dado != texto or re.fullmatch(r"[0-9. -]+", dado):
            if recusou_identificacao:
                return avancar(Fase.TRIAGEM, sessao, "Podemos continuar com informações gerais. Se quiser se identificar, diga «Quero me identificar».")
            resposta = "O CPF deve ter 11 dígitos. Pode conferir o número e enviar de novo?"
        elif PEDIDO_DE_ATENDIMENTO.search(texto):
            assunto = assunto_publico_identificacao(texto)
            if assunto:
                sessao = {**sessao, "assunto_identificacao": assunto}
            if recusou_identificacao:
                oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
                return avancar(Fase.TRIAGEM, sessao, f"{oferta} Se mudar de ideia, diga «Quero me identificar».")
            resposta = pedir_identificacao(assunto)
        else:
            resposta_publica_padrao = (
                _OFERTAS_PUBLICAS.get(sessao.get("assunto_identificacao"), _OFERTA_PUBLICA_GERAL)
                if recusou_identificacao else ESCOLHA_SERVICO
            )
            return {"destino": "conversa_publica", "resposta": resposta_publica_padrao}
        return avancar(Fase.TRIAGEM, {**sessao, "identificacao_solicitada": True}, resposta)
    iniciou_identificacao = contexto_de_identificacao(Etapa.NASCIMENTO, sessao)
    iniciou_identificacao["cpf_candidato"] = cpf
    return avancar(Fase.TRIAGEM, iniciou_identificacao, PERGUNTA_NASCIMENTO)


def redigir_conversa_publica(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    sessao = estado["contexto"]
    resposta = estado["resposta"]
    if not pode_redigir(mensagem):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    ultima_troca = sessao.get("ultima_troca_publica")
    redigida = runtime.context.redigir(mensagem, ultima_troca)
    if redigida is None or not resposta_valida(redigida):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    return {
        **avancar(Fase.TRIAGEM, {**sessao, "ultima_troca_publica": (mensagem, redigida)}, redigida),
        "origem_resposta": "ia_local",
    }


def registrar_pedido(estado: EstadoTurno, banco: BancoCsv, valor: Decimal) -> Atualizacao:
    sessao = estado["contexto"]
    livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    try:
        if sessao.get("etapa") == Etapa.REANALISE and "score_pendente" in sessao:
            pedido = banco.solicitar_aumento(sessao["cpf"], valor, score_esperado=sessao["score_pendente"])
        else:
            pedido = banco.solicitar_aumento(sessao["cpf"], valor)
    except ScoreAlterado as erro:
        return avancar(
            Fase.CREDITO, {**sessao, "score_pendente": erro.score_atual},
            f"Seu score mudou para {erro.score_atual} desde a última pergunta. Quer reanalisar o pedido de {reais(valor)} com esse score? Responda sim ou não.",
        )
    except ValueError:
        return avancar(Fase.CREDITO, {**livre, "etapa": Etapa.VALOR}, "O valor precisa ser maior que o limite vigente. Qual será o novo limite total?")
    except DadosIndisponiveis:
        return avancar(Fase.CREDITO, sessao, ERRO_BASE)
    if pedido.status == "aprovado":
        return avancar(Fase.CREDITO, livre, f"Seu pedido foi aprovado. Seu novo limite é {reais(pedido.novo_limite)}. Posso ajudar com algo mais?")
    return avancar(
        Fase.CREDITO, {**livre, "etapa": Etapa.CONVITE, "limite_pendente": valor},
        f"Seu pedido de {reais(valor)} foi rejeitado para o score atual. Posso fazer uma breve entrevista para atualizar seu score. Você quer continuar? Responda sim ou não.",
    )


def responder_credito(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
    banco = runtime.context.banco
    etapa = sessao.get("etapa")
    mensagem = estado["mensagem"]

    if etapa == Etapa.VALOR:
        try:
            valor = valor_na_etapa(mensagem, "valor")
        except ValueError:
            return avancar(Fase.CREDITO, sessao, "Não consegui interpretar o valor. Pode informar só o novo limite em reais, como R$ 3.000,00?")
        return registrar_pedido(estado, banco, valor)

    if etapa in {Etapa.CONVITE, Etapa.REANALISE}:
        escolha = resposta_sim_nao(mensagem, etapa)
        if escolha is None:
            assunto = "da entrevista" if etapa == Etapa.CONVITE else "da reanálise"
            return avancar(Fase.CREDITO, sessao, f"Preciso da sua confirmação antes {assunto}. Responda sim para continuar ou não para voltar às opções.")
        if not escolha:
            return avancar(Fase.CREDITO, {"cpf": sessao["cpf"], "etapa": Etapa.ASSUNTO}, f"Tudo bem. {MAIS_OPCOES}")
        if etapa == Etapa.CONVITE:
            return {"destino": "entrevista", "acao": "iniciar_entrevista"}
        return registrar_pedido(estado, banco, sessao["limite_pendente"])

    if estado.get("acao") == "solicitar_aumento":
        return avancar(Fase.CREDITO, {**sessao, "etapa": Etapa.VALOR}, PERGUNTA_VALOR)

    try:
        limite = banco.consultar_limite(sessao["cpf"])
    except DadosIndisponiveis:
        return avancar(Fase.CREDITO, sessao, ERRO_BASE)
    return avancar(Fase.CREDITO, sessao, f"Seu limite vigente é {reais(limite)}. Posso ajudar com algo mais?")


def responder_entrevista(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"].copy()
    mensagem = estado["mensagem"].strip()
    etapa = sessao.get("etapa", Etapa.RENDA)
    if estado.get("acao") == "iniciar_entrevista":
        return avancar(Fase.ENTREVISTA, {**sessao, "etapa": Etapa.RENDA}, PERGUNTAS_ENTREVISTA[Etapa.RENDA])

    try:
        if etapa == Etapa.RENDA:
            sessao["renda"] = valor_na_etapa(mensagem, "renda")
            proxima = Etapa.EMPREGO
        elif etapa == Etapa.EMPREGO:
            sessao["emprego"] = emprego_na_entrevista(mensagem)
            proxima = Etapa.DESPESAS
        elif etapa == Etapa.DESPESAS:
            sessao["despesas"] = valor_na_etapa(mensagem, "despesas")
            proxima = Etapa.DEPENDENTES
        elif etapa == Etapa.DEPENDENTES:
            sessao["dependentes"] = dependentes_na_entrevista(mensagem)
            proxima = Etapa.DIVIDAS
        else:
            tem_dividas = resposta_sobre_dividas(mensagem)
            if tem_dividas is None:
                raise ValueError("Resposta inválida")
            score = calcular_score(sessao["renda"], sessao["emprego"], sessao["despesas"], sessao["dependentes"], tem_dividas)
            runtime.context.banco.atualizar_score(sessao["cpf"], score)
            limite = sessao["limite_pendente"]
            return avancar(
                Fase.CREDITO, {
                    "cpf": sessao["cpf"], "etapa": Etapa.REANALISE,
                    "limite_pendente": limite, "score_pendente": score,
                },
                f"Entrevista concluída. Seu score foi atualizado para {score}. Quer reanalisar o pedido de {reais(limite)} com o novo score? Responda sim ou não.",
            )
    except ValueError:
        return avancar(Fase.ENTREVISTA, sessao, f"Não consegui interpretar essa resposta. {PERGUNTAS_ENTREVISTA[etapa]}")
    except DadosIndisponiveis:
        return avancar(Fase.ENTREVISTA, sessao, f"{ERRO_BASE} {PERGUNTAS_ENTREVISTA[etapa]}")

    sessao["etapa"] = proxima
    return avancar(Fase.ENTREVISTA, sessao, PERGUNTAS_ENTREVISTA[proxima])


def responder_cambio(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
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
            return avancar(Fase.CAMBIO, espera_moeda, pergunta)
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
        return avancar(Fase.CAMBIO, espera_moeda, "A cotação dessa moeda está indisponível no momento. Qual moeda quer consultar enquanto isso?")
    encerrado = encerrar_atendimento(estado)
    encerrado["resposta"] = (
        f"Cotação de {cotacao.par}: {brl_cotacao(cotacao.valor)} por unidade. "
        f"Fonte: {cotacao.fonte} · atualização: {cotacao.instante}. Obrigado pela consulta. Até logo!"
    )
    return encerrado


def destino_interno(estado: EstadoTurno) -> Destino:
    return estado.get("destino", "fim")


_fluxo = StateGraph(EstadoTurno, context_schema=Ferramentas)
_fluxo.add_node("triagem", responder_triagem)
_fluxo.add_node("conversa_publica", redigir_conversa_publica)
_fluxo.add_node("privacidade", orientar_privacidade)
_fluxo.add_node("credito", responder_credito)
_fluxo.add_node("entrevista", responder_entrevista)
_fluxo.add_node("cambio", responder_cambio)
_fluxo.add_node("encerrar", encerrar_atendimento)
_fluxo.add_node("ja_encerrado", responder_conversa_encerrada)
_fluxo.add_conditional_edges(START, rotear_turno, {
    fase: fase for fase in ("triagem", "privacidade", "credito", "entrevista", "cambio", "encerrar", "ja_encerrado")
})
_fluxo.add_conditional_edges(
    "triagem", destino_interno, {"conversa_publica": "conversa_publica", "credito": "credito", "cambio": "cambio", "fim": END},
)
_fluxo.add_conditional_edges("credito", destino_interno, {"entrevista": "entrevista", "fim": END})
for _no in ("conversa_publica", "privacidade", "entrevista", "cambio", "encerrar", "ja_encerrado"):
    _fluxo.add_edge(_no, END)
_grafo = _fluxo.compile()


def processar_turno(
    *,
    mensagem: str,
    fase: Fase = Fase.TRIAGEM,
    contexto: Mapping[str, object] | None = None,
    banco: BancoCsv | None = None,
    classificador: Callable[[str], Intencao] | None = None,
    cotar: Callable[[str], Cotacao] | None = None,
    redator: Redator | None = None,
    acolhedor: Acolhedor | None = None,
) -> ResultadoTurno:
    """Processa uma mensagem sem compartilhar contexto com outras conversas."""
    sessao = cast(Sessao, dict(contexto or {"etapa": Etapa.CPF}))
    if len(mensagem) > LIMITE_MENSAGEM:
        if fase != Fase.ENCERRADO and sessao.get("etapa") != Etapa.ENCERRADO:
            return {
                "fase": fase,
                "resposta": f"Sua mensagem passou de {LIMITE_MENSAGEM} caracteres. Envie uma mensagem mais curta.",
                "contexto": sessao,
                "origem_resposta": "regras",
            }
        mensagem = ""
    ferramentas = Ferramentas(
        banco or BancoCsv(PASTA_DADOS),
        classificador or identificar_intencao,
        cotar or consultar_cotacao,
        redator or redigir_localmente,
        acolhedor or redigir_acolhimento_identificacao,
    )
    resultado = _grafo.invoke({"mensagem": mensagem, "fase": fase, "contexto": sessao}, context=ferramentas)
    return {
        "fase": resultado["fase"],
        "resposta": resultado["resposta"],
        "contexto": resultado["contexto"],
        "origem_resposta": resultado.get("origem_resposta", "regras"),
    }
