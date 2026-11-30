from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
import re
from typing import Literal, NotRequired, Protocol, TypedDict, cast
from unicodedata import combining, normalize

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from banco_agil.integracoes import (
    CotacaoIndisponivel,
    consultar_cotacao,
    extrair_moeda,
    identificar_intencao,
)
from banco_agil.negocio import (
    BancoCsv,
    DadosIndisponiveis,
    calcular_score,
    ler_dinheiro,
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


class Sessao(TypedDict, total=False):
    etapa: Etapa
    falhas: int
    cpf_candidato: str
    cpf: str
    limite_pendente: Decimal
    renda: Decimal
    emprego: str
    despesas: Decimal
    dependentes: int


Destino = Literal["fim", "triagem", "credito", "entrevista", "cambio", "encerrar", "ja_encerrado"]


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


class EstadoTurno(TypedDict):
    mensagem: str
    fase: Fase
    contexto: Sessao
    resposta: NotRequired[str]
    destino: NotRequired[Destino]
    acao: NotRequired[str]
    moeda: NotRequired[str | None]


class ResultadoTurno(TypedDict):
    fase: Fase
    resposta: str
    contexto: Sessao


class Atualizacao(TypedDict, total=False):
    fase: Fase
    resposta: str
    contexto: Sessao
    destino: Destino
    acao: str
    moeda: str | None


MAIS_OPCOES = "Você pode consultar o limite, solicitar um aumento ou pedir uma cotação. Como posso ajudar?"
PERGUNTA_NASCIMENTO = "Agora informe sua data de nascimento, no formato DD/MM/AAAA."
PERGUNTA_VALOR = "Qual limite total você gostaria de ter? Informe o valor em reais, por exemplo R$ 3.000,00."
PERGUNTA_MOEDA = "Qual moeda deseja consultar em reais? Por exemplo, dólar (USD), euro (EUR) ou libra (GBP)."
ERRO_BASE = "Não consegui acessar os dados agora. Você pode tentar novamente em instantes ou digitar 'sair'."
PEDIDO_DE_SAIDA = re.compile(
    r"(?:(?:por favor|obrigad[oa]),? )?"
    r"(?:(?:quero|gostaria de|preciso|pode|podemos|vamos) )?"
    r"(?:sair|encerrar|encerre|terminar|termine|finalizar|finalize|fechar|feche|tchau|ate logo)"
    r"(?: (?:o |a |do |da )?(?:atendimento|conversa|sessao))?"
    r"(?: (?:agora|por aqui))?"
    r"(?:,? (?:por favor|obrigad[oa]))?"
)
ETAPAS_CREDITO = frozenset({Etapa.VALOR, Etapa.CONVITE, Etapa.REANALISE})
PERGUNTAS_ENTREVISTA = {
    Etapa.RENDA: "Qual é sua renda mensal em reais?",
    Etapa.EMPREGO: "Qual é o seu tipo de emprego: formal, autônomo ou desempregado?",
    Etapa.DESPESAS: "Qual é o total de suas despesas fixas mensais em reais?",
    Etapa.DEPENDENTES: "Quantos dependentes você tem? Informe um número inteiro a partir de zero.",
    Etapa.DIVIDAS: "Você tem dívidas ativas? Responda sim ou não.",
}
PASTA_DADOS = Path(__file__).resolve().parents[1] / ".dados"


def texto_simples(mensagem: str) -> str:
    caracteres = (char for char in normalize("NFKD", mensagem.casefold()) if not combining(char))
    texto = "".join(caracteres).strip().rstrip(".!?").strip()
    return " ".join(texto.split())


def resposta_sim_nao(mensagem: str) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {"sim", "aceito", "quero", "claro", "sim, por favor", "sim, quero", "tenho", "sim, tenho"}:
        return True
    if texto in {"nao", "nao quero", "prefiro nao", "nao, obrigado", "nao, obrigada", "sem dividas", "nao tenho"}:
        return False
    return None


def resposta_sobre_dividas(mensagem: str) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {"sim", "tenho", "sim, tenho", "tenho dividas", "tenho dividas ativas"}:
        return True
    if texto in {"nao", "nao tenho", "nao, nao tenho", "nao tenho dividas", "nao tenho dividas ativas", "sem dividas"}:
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
    if PEDIDO_DE_SAIDA.fullmatch(texto_simples(estado["mensagem"])):
        return "encerrar"
    if not sessao.get("cpf"):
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


def responder_triagem(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    sessao = estado["contexto"]
    ferramentas = runtime.context

    if sessao.get("cpf"):
        if not mensagem:
            return avancar(Fase.TRIAGEM, sessao, MAIS_OPCOES)
        intencao = ferramentas.classificar(mensagem)
        if intencao.acao in {"consultar_limite", "solicitar_aumento"}:
            return {"destino": "credito", "acao": intencao.acao}
        if intencao.acao == "cambio":
            return {"destino": "cambio", "acao": intencao.acao, "moeda": intencao.moeda}
        return avancar(Fase.TRIAGEM, sessao, f"Ainda não identifiquei o que você precisa. {MAIS_OPCOES}")

    if sessao.get("etapa") == Etapa.NASCIMENTO and sessao.get("cpf_candidato"):
        try:
            nascimento = normalizar_nascimento(mensagem)
        except ValueError:
            return avancar(Fase.TRIAGEM, sessao, f"Essa data não parece válida. {PERGUNTA_NASCIMENTO}")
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
            Fase.TRIAGEM, {"etapa": Etapa.CPF, "falhas": falhas},
            f"Não consegui confirmar os dados informados. Você tem mais {restante}. Informe seu CPF para tentar novamente.",
        )

    if not mensagem:
        return avancar(Fase.TRIAGEM, sessao, "Olá! Você está no Banco Ágil. Informe seu CPF para começar. Pode digitar 'sair' a qualquer momento.")
    try:
        cpf = normalizar_cpf(mensagem)
    except ValueError:
        return avancar(Fase.TRIAGEM, sessao, "Estamos na triagem. Informe um CPF com 11 dígitos para começar.")
    return avancar(Fase.TRIAGEM, {**sessao, "etapa": Etapa.NASCIMENTO, "cpf_candidato": cpf}, PERGUNTA_NASCIMENTO)


def registrar_pedido(estado: EstadoTurno, banco: BancoCsv, valor: Decimal) -> Atualizacao:
    sessao = estado["contexto"]
    livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    try:
        pedido = banco.solicitar_aumento(sessao["cpf"], valor)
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
            valor = ler_dinheiro(mensagem)
        except ValueError:
            return avancar(Fase.CREDITO, sessao, f"Não consegui interpretar o valor. {PERGUNTA_VALOR}")
        return registrar_pedido(estado, banco, valor)

    if etapa in {Etapa.CONVITE, Etapa.REANALISE}:
        escolha = resposta_sim_nao(mensagem)
        if escolha is None:
            return avancar(Fase.CREDITO, sessao, "Responda sim para continuar ou não para voltar às opções.")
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
            sessao["renda"] = ler_dinheiro(mensagem)
            proxima = Etapa.EMPREGO
        elif etapa == Etapa.EMPREGO:
            emprego = texto_simples(mensagem)
            if emprego not in {"formal", "autonomo", "desempregado"}:
                raise ValueError("Emprego inválido")
            sessao["emprego"] = "autônomo" if emprego == "autonomo" else emprego
            proxima = Etapa.DESPESAS
        elif etapa == Etapa.DESPESAS:
            sessao["despesas"] = ler_dinheiro(mensagem)
            proxima = Etapa.DEPENDENTES
        elif etapa == Etapa.DEPENDENTES:
            if not mensagem.isascii() or not mensagem.isdecimal() or len(mensagem) > 3:
                raise ValueError("Dependentes inválidos")
            sessao["dependentes"] = int(mensagem)
            proxima = Etapa.DIVIDAS
        else:
            tem_dividas = resposta_sobre_dividas(mensagem)
            if tem_dividas is None:
                raise ValueError("Resposta inválida")
            score = calcular_score(sessao["renda"], sessao["emprego"], sessao["despesas"], sessao["dependentes"], tem_dividas)
            runtime.context.banco.atualizar_score(sessao["cpf"], score)
            limite = sessao["limite_pendente"]
            return avancar(
                Fase.CREDITO, {"cpf": sessao["cpf"], "etapa": Etapa.REANALISE, "limite_pendente": limite},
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
    moeda = estado.get("moeda") if estado.get("acao") == "cambio" else extrair_moeda(estado["mensagem"])
    espera_moeda = Sessao(cpf=sessao["cpf"], etapa=Etapa.MOEDA)
    if moeda is None:
        return avancar(Fase.CAMBIO, espera_moeda, PERGUNTA_MOEDA)
    try:
        cotacao = runtime.context.cotar(moeda)
    except (CotacaoIndisponivel, ValueError):
        return avancar(Fase.CAMBIO, espera_moeda, f"A cotação dessa moeda está indisponível no momento. {PERGUNTA_MOEDA}")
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
_fluxo.add_node("credito", responder_credito)
_fluxo.add_node("entrevista", responder_entrevista)
_fluxo.add_node("cambio", responder_cambio)
_fluxo.add_node("encerrar", encerrar_atendimento)
_fluxo.add_node("ja_encerrado", responder_conversa_encerrada)
_fluxo.add_conditional_edges(START, rotear_turno, {fase: fase for fase in ("triagem", "credito", "entrevista", "cambio", "encerrar", "ja_encerrado")})
_fluxo.add_conditional_edges("triagem", destino_interno, {"credito": "credito", "cambio": "cambio", "fim": END})
_fluxo.add_conditional_edges("credito", destino_interno, {"entrevista": "entrevista", "fim": END})
for _no in ("entrevista", "cambio", "encerrar", "ja_encerrado"):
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
) -> ResultadoTurno:
    """Processa uma mensagem sem compartilhar contexto com outras conversas."""
    sessao = cast(Sessao, dict(contexto or {"etapa": Etapa.CPF}))
    ferramentas = Ferramentas(banco or BancoCsv(PASTA_DADOS), classificador or identificar_intencao, cotar or consultar_cotacao)
    resultado = _grafo.invoke({"mensagem": mensagem, "fase": fase, "contexto": sessao}, context=ferramentas)
    return {"fase": resultado["fase"], "resposta": resultado["resposta"], "contexto": resultado["contexto"]}
