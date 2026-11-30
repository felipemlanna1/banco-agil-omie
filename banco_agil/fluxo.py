from enum import StrEnum
from typing import Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph


class Fase(StrEnum):
    TRIAGEM = "triagem"
    ENCERRADO = "encerrado"


class EstadoTurno(TypedDict):
    mensagem: str
    fase: Fase
    resposta: NotRequired[str]


class ResultadoTurno(TypedDict):
    fase: Fase
    resposta: str


PEDIDOS_DE_SAIDA = {"sair", "encerrar", "quero sair", "quero encerrar"}


def rotear_turno(estado: EstadoTurno) -> Literal["triagem", "encerrar", "ja_encerrado"]:
    if estado["fase"] == Fase.ENCERRADO:
        return "ja_encerrado"

    mensagem = estado["mensagem"].strip().casefold().rstrip(".?!").strip()
    if mensagem in PEDIDOS_DE_SAIDA:
        return "encerrar"

    return "triagem"


def responder_triagem(estado: EstadoTurno) -> ResultadoTurno:
    if not estado["mensagem"].strip():
        resposta = "Olá! Você está no Banco Ágil. Digite uma mensagem ou 'sair'."
    else:
        resposta = "Recebi sua mensagem. O atendimento está na etapa de triagem."

    return {"fase": Fase.TRIAGEM, "resposta": resposta}


def encerrar_atendimento(_estado: EstadoTurno) -> ResultadoTurno:
    return {"fase": Fase.ENCERRADO, "resposta": "Atendimento encerrado. Até logo!"}


def responder_conversa_encerrada(_estado: EstadoTurno) -> ResultadoTurno:
    return {
        "fase": Fase.ENCERRADO,
        "resposta": "Este atendimento já terminou. Inicie uma nova conversa.",
    }


_fluxo = StateGraph(EstadoTurno)
_fluxo.add_node("triagem", responder_triagem)
_fluxo.add_node("encerrar", encerrar_atendimento)
_fluxo.add_node("ja_encerrado", responder_conversa_encerrada)
_fluxo.add_conditional_edges(START, rotear_turno)
_fluxo.add_edge("triagem", END)
_fluxo.add_edge("encerrar", END)
_fluxo.add_edge("ja_encerrado", END)
_grafo = _fluxo.compile()


def processar_turno(*, mensagem: str, fase: Fase = Fase.TRIAGEM) -> ResultadoTurno:
    """Executa o grafo para uma mensagem e devolve a próxima fase e a resposta."""
    resultado = _grafo.invoke({"mensagem": mensagem, "fase": fase})
    return {"fase": resultado["fase"], "resposta": resultado["resposta"]}
