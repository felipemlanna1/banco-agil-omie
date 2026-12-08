"""Monta o LangGraph e oferece a API de atendimento ao chat e à CLI."""

from collections.abc import Callable, Mapping
from pathlib import Path
import re
from typing import cast

from langgraph.graph import END, START, StateGraph

from banco_agil import agente_ia
from banco_agil.conversa_ia import redigir_acolhimento_identificacao, redigir_localmente
from banco_agil.fluxos.cambio import responder_cambio
from banco_agil.fluxos.credito import (
    ETAPAS_CREDITO,
    PERGUNTAS_ENTREVISTA,
    responder_credito,
    responder_entrevista,
)
from banco_agil.fluxos.entrada import (
    CPF_NO_ASSUNTO,
    DUVIDA_SCORE,
    PEDIDO_DE_SAIDA,
    TEMA_SCORE,
    encerrar_atendimento,
    explicar_score,
    orientar_fora_do_escopo,
    orientar_privacidade,
    responder_conversa_encerrada,
    retomar_conversa,
)
from banco_agil.fluxos.estado import (
    LIMITE_MENSAGEM,
    Acolhedor,
    Cotacao,
    Destino,
    EstadoTurno,
    Etapa,
    Fase,
    Ferramentas,
    Intencao,
    Interprete,
    Redator,
    RedatorIntegral,
    ResultadoTurno,
    Sessao,
)
from banco_agil.fluxos.ia import (
    interpretar_com_ia,
    redigir_conversa_publica,
    redigir_resposta_do_turno,
)
from banco_agil.fluxos.triagem import ACOES_CLIENTE, responder_triagem
from banco_agil.integracoes import consultar_cotacao, identificar_intencao
from banco_agil.linguagem import (
    PEDIDO_DADOS_DE_TERCEIROS,
    VOLTAR_OPCOES,
    pergunta_sobre_historico,
    texto_simples,
)
from banco_agil.negocio import BancoCsv


__all__ = ["ACOES_CLIENTE", "LIMITE_MENSAGEM", "Etapa", "Fase", "ResultadoTurno", "processar_turno"]


PASTA_DADOS = Path(__file__).resolve().parents[1] / ".dados"


def rotear_turno(estado: EstadoTurno) -> Destino:
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    if estado["fase"] == Fase.ENCERRADO or etapa == Etapa.ENCERRADO:
        return "ja_encerrado"
    texto = texto_simples(estado["mensagem"])
    if PEDIDO_DE_SAIDA.fullmatch(texto):
        return "encerrar"
    cpf = sessao.get("cpf")
    if PEDIDO_DADOS_DE_TERCEIROS.search(texto) or estado.get("intencao_ia") in {
        "documento",
        "privacidade",
    }:
        return "privacidade"
    if cpf and any(re.sub(r"\D", "", alvo) != cpf for alvo in CPF_NO_ASSUNTO.findall(texto)):
        return "privacidade"
    if estado.get("intencao_ia") == "explicar_score" or (
        TEMA_SCORE.search(texto) and DUVIDA_SCORE.search(texto)
    ):
        return "explicar_score"
    if pergunta_sobre_historico(texto):
        return "retomar_conversa"
    if estado.get("intencao_ia") == "fora_escopo":
        return "fora_escopo"
    if not sessao.get("cpf") or VOLTAR_OPCOES.fullmatch(texto):
        return "triagem"
    if etapa in ETAPAS_CREDITO:
        return "credito"
    if etapa in PERGUNTAS_ENTREVISTA:
        return "entrevista"
    if etapa == Etapa.MOEDA:
        return "cambio"
    return "triagem"


def destino_interno(estado: EstadoTurno) -> Destino:
    return estado.get("destino", "fim")


_fluxo = StateGraph(EstadoTurno, context_schema=Ferramentas)
_fluxo.add_node("interpretar", interpretar_com_ia)
_fluxo.add_node("redigir_resposta", redigir_resposta_do_turno)
_fluxo.add_node("triagem", responder_triagem)
_fluxo.add_node("conversa_publica", redigir_conversa_publica)
_fluxo.add_node("privacidade", orientar_privacidade)
_fluxo.add_node("explicar_score", explicar_score)
_fluxo.add_node("fora_escopo", orientar_fora_do_escopo)
_fluxo.add_node("credito", responder_credito)
_fluxo.add_node("entrevista", responder_entrevista)
_fluxo.add_node("cambio", responder_cambio)
_fluxo.add_node("encerrar", encerrar_atendimento)
_fluxo.add_node("ja_encerrado", responder_conversa_encerrada)
_fluxo.add_node("retomar_conversa", retomar_conversa)
_fluxo.add_edge(START, "interpretar")
_fluxo.add_conditional_edges(
    "interpretar",
    rotear_turno,
    {
        fase: fase
        for fase in (
            "triagem",
            "privacidade",
            "explicar_score",
            "fora_escopo",
            "credito",
            "entrevista",
            "cambio",
            "encerrar",
            "ja_encerrado",
            "retomar_conversa",
        )
    },
)
_fluxo.add_conditional_edges(
    "triagem",
    destino_interno,
    {
        "conversa_publica": "conversa_publica",
        "credito": "credito",
        "cambio": "cambio",
        "fim": "redigir_resposta",
    },
)
_fluxo.add_conditional_edges(
    "credito", destino_interno, {"entrevista": "entrevista", "fim": "redigir_resposta"}
)
for _no in (
    "conversa_publica",
    "privacidade",
    "explicar_score",
    "fora_escopo",
    "entrevista",
    "cambio",
    "encerrar",
    "ja_encerrado",
    "retomar_conversa",
):
    _fluxo.add_edge(_no, "redigir_resposta")
_fluxo.add_edge("redigir_resposta", END)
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
    interprete: Interprete | None = None,
    redator_integral: RedatorIntegral | None = None,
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
    ia_ativa = agente_ia.ia_configurada() and redator is None and acolhedor is None
    composicao = redator_integral or (agente_ia.redigir if ia_ativa else None)
    analise_integrada = ia_ativa and interprete is None and redator_integral is None
    ferramentas = Ferramentas(
        banco or BancoCsv(PASTA_DADOS),
        classificador or identificar_intencao,
        cotar or consultar_cotacao,
        redator or redigir_localmente,
        acolhedor or ((lambda _evento: None) if composicao else redigir_acolhimento_identificacao),
        interprete or (agente_ia.entender if ia_ativa and not analise_integrada else None),
        composicao,
        agente_ia.analisar_conversa if analise_integrada else None,
    )
    resultado = _grafo.invoke(
        {
            "mensagem": mensagem,
            "fase": fase,
            "contexto": sessao,
        },
        context=ferramentas,
    )
    return {
        "fase": resultado["fase"],
        "resposta": resultado["resposta"],
        "contexto": resultado["contexto"],
        "origem_resposta": resultado.get("origem_resposta", "regras"),
    }
