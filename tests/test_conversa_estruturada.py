import json
from unittest.mock import Mock

import pytest

from banco_agil import agente_ia
from banco_agil.fluxo import Etapa, processar_turno


def ativar_modelo(monkeypatch, resposta):
    monkeypatch.setenv("BANCO_AGIL_MODELO_LOCAL", "modelo-teste")
    transporte = Mock(return_value=resposta)
    monkeypatch.setattr(agente_ia, "_pedir_texto", transporte)
    return transporte


def test_turno_livre_envia_historico_e_usa_um_unico_json(monkeypatch):
    saida = "Entendi que você quer fazer uma pausa. Posso retomar quando você quiser."
    transporte = ativar_modelo(monkeypatch, json.dumps({"intencao": "conversa", "resposta": saida}))
    turno = processar_turno(
        mensagem="Podemos deixar para daqui a pouco?",
        contexto={"etapa": Etapa.CPF, "historico_ia": (("Quero entender os serviços.", "Certo."),)},
    )

    transporte.assert_called_once()
    mensagens = transporte.call_args.args[0]
    conteudo = json.loads(mensagens[1]["content"])
    assert conteudo["historico"] == [["Quero entender os serviços.", "Certo."]]
    assert conteudo["mensagem"] == "Podemos deixar para daqui a pouco?"
    contrato = transporte.call_args.kwargs["formato_resposta"]["schema"]
    assert contrato["required"] == ["intencao", "resposta"]
    assert not contrato["additionalProperties"]
    assert turno["resposta"] == saida
    assert turno["origem_resposta"] == "ia_local_e_regras"


def test_proposta_de_consulta_ignora_redacao_e_so_pede_confirmacao(monkeypatch):
    transporte = ativar_modelo(monkeypatch, json.dumps({
        "intencao": "consultar_limite",
        "resposta": "Consultei seu limite e ele é R$ 9.000,00.",
    }))
    banco = Mock()
    turno = processar_turno(
        mensagem="Quanto eu ainda tenho disponível?",
        contexto={"etapa": Etapa.ASSUNTO, "cpf": "01234567899"},
        banco=banco,
    )

    transporte.assert_called_once()
    banco.consultar_limite.assert_not_called()
    assert turno["contexto"]["opcoes_pendentes"] == ("consultar_limite",)
    assert turno["origem_resposta"] == "regras"
    assert "Você quer consultar" in turno["resposta"]
    assert "9000" not in turno["resposta"] and "9.000" not in turno["resposta"]


def test_numero_em_conversa_nao_vira_campo_de_identificacao(monkeypatch):
    saida = "Claro. O que você gostaria de entender primeiro?"
    transporte = ativar_modelo(monkeypatch, json.dumps({"intencao": "conversa", "resposta": saida}))
    turno = processar_turno(mensagem="Tenho 30 anos e queria uma orientação geral.")

    transporte.assert_called_once()
    mensagens = transporte.call_args.args[0]
    assert "30" not in json.loads(mensagens[1]["content"])["mensagem"]
    assert turno["resposta"] == saida
    assert not turno["contexto"].get("identificacao_solicitada")


def test_recusa_explicita_preserva_o_motivo_e_proximo_passo_do_banco(monkeypatch):
    transporte = ativar_modelo(monkeypatch, "Posso consultar a cotação atual sem identificação.")
    turno = processar_turno(
        mensagem="Não quero passar meu CPF, tem outro jeito?",
        contexto={
            "etapa": Etapa.CPF,
            "identificacao_solicitada": True,
            "assunto_identificacao": "cambio",
        },
    )

    transporte.assert_not_called()
    assert turno["contexto"]["identificacao_recusada"]
    assert not turno["contexto"].get("identificacao_solicitada")
    assert "único método de identificação" in turno["resposta"]
    assert "como funciona uma cotação" in turno["resposta"]


@pytest.mark.parametrize("proposta", [
    None,
    '{"intencao":"avancar_etapa","resposta":"Confirmei os dados."}',
    '{"intencao":"conversa","resposta":"Pode me informar seu CPF?"}',
    '{"intencao":"conversa","resposta":"Acesso confirmado.","cpf":"01234567899"}',
])
def test_proposta_invalida_usa_contingencia_sem_nova_chamada(monkeypatch, proposta):
    transporte = ativar_modelo(monkeypatch, proposta)
    turno = processar_turno(mensagem="Podemos deixar para daqui a pouco?")

    transporte.assert_called_once()
    assert turno["origem_resposta"] == "contingencia"
    assert turno["contexto"]["etapa"] == Etapa.CPF
    assert "cpf" not in turno["contexto"]
    assert not turno["contexto"].get("identificacao_solicitada")
    assert "CPF" not in turno["resposta"]
