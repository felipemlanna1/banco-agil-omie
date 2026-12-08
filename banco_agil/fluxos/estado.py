"""Estado e contratos compartilhados pelos nós de atendimento."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Literal, NotRequired, Protocol, TypedDict

from banco_agil.agente_ia import AnaliseConversa, ContextoAgente
from banco_agil.conversa_ia import EventoIdentificacao
from banco_agil.negocio import BancoCsv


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
    CONFIRMAR_VALOR = "confirmar_valor"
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
    valor_entrevista_pendente: Decimal
    emprego: str
    emprego_pendente: str
    despesas: Decimal
    dependentes: int
    opcoes_pendentes: tuple[str, ...]
    moeda_mencionada: str | None
    sugeriu_outras_moedas: bool
    ultima_troca_publica: tuple[str, str]
    historico_ia: tuple[tuple[str, str], ...]


Destino = Literal[
    "fim",
    "triagem",
    "conversa_publica",
    "privacidade",
    "fora_escopo",
    "explicar_score",
    "credito",
    "entrevista",
    "cambio",
    "encerrar",
    "ja_encerrado",
    "retomar_conversa",
]
OrigemResposta = Literal["regras", "ia_local", "ia_local_e_regras", "contingencia"]
Redator = Callable[[str, tuple[str, str] | None], str | None]
Acolhedor = Callable[[EventoIdentificacao], str | None]
Interprete = Callable[[str, ContextoAgente, Mapping[str, str]], str | None]
AnalisadorConversa = Callable[[str, ContextoAgente, Mapping[str, str]], AnaliseConversa | None]
RedatorIntegral = Callable[[str, ContextoAgente, tuple[str, ...]], str | None]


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
    entender: Interprete | None
    redigir_turno: RedatorIntegral | None
    analisar_conversa: AnalisadorConversa | None = None


class EstadoTurno(TypedDict):
    mensagem: str
    fase: Fase
    contexto: Sessao
    resposta: NotRequired[str]
    origem_resposta: NotRequired[OrigemResposta]
    destino: NotRequired[Destino]
    acao: NotRequired[str]
    moeda: NotRequired[str | None]
    intencao_ia: NotRequired[str]
    analise_ia: NotRequired[AnaliseConversa | None]
    mensagem_ia: NotRequired[str]
    historico_ia: NotRequired[tuple[tuple[str, str], ...]]
    fatos: NotRequired[tuple[str, ...]]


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
    intencao_ia: str
    analise_ia: AnaliseConversa | None
    mensagem_ia: str
    historico_ia: tuple[tuple[str, str], ...]
    fatos: tuple[str, ...]


MAIS_OPCOES = (
    "Você pode consultar o limite, solicitar um aumento ou pedir uma cotação. Como posso ajudar?"
)
LIMITE_MENSAGEM = 2_000
ERRO_BASE = "Não consegui acessar os dados agora."


TAREFAS_DA_ETAPA = {
    Etapa.NASCIMENTO: "Próximo dado solicitado pelo fluxo: data de nascimento fictícia no formato DD/MM/AAAA.",
    Etapa.VALOR: "Próximo dado solicitado pelo fluxo: novo limite total desejado em reais.",
    Etapa.CONFIRMAR_VALOR: "A solicitação só pode ser registrada após a confirmação do valor informado.",
    Etapa.CONVITE: "A entrevista é opcional e exige confirmação expressa antes de começar.",
    Etapa.RENDA: "Campo atual da entrevista: renda mensal em reais.",
    Etapa.EMPREGO: "Campo atual da entrevista: tipo de emprego formal, autônomo ou desempregado.",
    Etapa.DESPESAS: "Campo atual da entrevista: total de despesas fixas mensais em reais.",
    Etapa.DEPENDENTES: "Campo atual da entrevista: quantidade inteira de dependentes.",
    Etapa.DIVIDAS: "Campo atual da entrevista: possui dívidas ativas, sim ou não.",
    Etapa.REANALISE: "Uma nova análise do pedido só pode acontecer após confirmação expressa.",
    Etapa.MOEDA: "Campo atual: nome ou código de uma única moeda. A cotação ainda não foi obtida.",
}


def avancar(
    fase: Fase, sessao: Sessao, resposta: str, *, fatos: tuple[str, ...] = ()
) -> Atualizacao:
    return {
        "fase": fase,
        "contexto": sessao,
        "resposta": resposta,
        "destino": "fim",
        "fatos": fatos,
    }


def responder_por_regra(
    fase: Fase, sessao: Sessao, resposta: str, *,
    origem: Literal["regras", "ia_local_e_regras"] = "regras",
) -> Atualizacao:
    """Entrega a resposta obrigatória definida pelo fluxo."""
    return {**avancar(fase, sessao, resposta), "origem_resposta": origem}
