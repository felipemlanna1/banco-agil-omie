import pytest

from banco_agil.fluxo import Fase, processar_turno


def test_novo_atendimento_responde_e_comeca_na_triagem():
    turno = processar_turno(mensagem="")

    assert turno["fase"] == Fase.TRIAGEM
    assert turno["resposta"].strip()


def test_pedido_de_credito_permanece_na_triagem():
    turno = processar_turno(mensagem="Quero consultar meu limite")

    assert turno["fase"] == Fase.TRIAGEM
    assert turno["resposta"].strip()


@pytest.mark.parametrize("mensagem", ["quero encerrar", "sair", "  QUERO ENCERRAR!  "])
def test_comando_de_saida_encerra_o_atendimento(mensagem):
    turno = processar_turno(mensagem=mensagem, fase=Fase.TRIAGEM)

    assert turno["fase"] == Fase.ENCERRADO
    assert turno["resposta"].strip()


def test_mensagem_posterior_nao_reabre_atendimento():
    saida = processar_turno(mensagem="sair")
    turno = processar_turno(mensagem="Olá novamente", fase=saida["fase"])

    assert turno["fase"] == Fase.ENCERRADO
