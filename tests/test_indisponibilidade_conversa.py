from decimal import Decimal
from unittest.mock import Mock

import pytest

from banco_agil.fluxo import Etapa, Fase, processar_turno
from banco_agil.negocio import BancoCsv, DadosIndisponiveis


CPF_FICTICIO = "01234567899"


@pytest.mark.parametrize(
    ("fase", "sessao", "mensagem", "operacao", "orientacao", "fase_esperada"),
    [
        (
            Fase.TRIAGEM,
            {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF_FICTICIO, "falhas": 1},
            "20/05/1990", "autenticar", "reenviar sua data de nascimento", Fase.TRIAGEM,
        ),
        (
            Fase.TRIAGEM,
            {"etapa": Etapa.ASSUNTO, "cpf": CPF_FICTICIO},
            "consultar limite", "consultar_limite", "consultar seu limite novamente", Fase.CREDITO,
        ),
        (
            Fase.CREDITO,
            {"etapa": Etapa.VALOR, "cpf": CPF_FICTICIO},
            "3000", "solicitar_aumento", "repetir esta etapa", Fase.CREDITO,
        ),
        (
            Fase.CREDITO,
            {"etapa": Etapa.REANALISE, "cpf": CPF_FICTICIO, "limite_pendente": Decimal("3000"), "score_pendente": 570},
            "sim", "solicitar_aumento", "repetir esta etapa", Fase.CREDITO,
        ),
        (
            Fase.ENTREVISTA,
            {
                "etapa": Etapa.DIVIDAS,
                "cpf": CPF_FICTICIO,
                "renda": Decimal("6000"),
                "emprego": "formal",
                "despesas": Decimal("2000"),
                "dependentes": 1,
                "limite_pendente": Decimal("3000"),
            },
            "não", "atualizar_score", "reenviar a última resposta", Fase.ENTREVISTA,
        ),
    ],
    ids=("autenticacao", "consulta", "aumento", "reanalise", "entrevista"),
)
def test_falha_do_banco_mantem_aviso_estado_e_retentativa(fase, sessao, mensagem, operacao, orientacao, fase_esperada):
    banco = Mock(spec=BancoCsv)
    executar = getattr(banco, operacao)
    executar.side_effect = DadosIndisponiveis("Falha de teste em clientes.csv")
    redator = Mock(return_value="Em que mais posso ajudar?")

    turno = processar_turno(
        mensagem=mensagem, fase=fase, contexto=sessao, banco=banco,
        interprete=Mock(return_value=None), redator_integral=redator,
    )

    executar.assert_called_once()
    redator.assert_not_called()
    assert turno["fase"] == fase_esperada
    assert turno["origem_resposta"] == "regras"
    assert turno["resposta"].startswith("Não consegui acessar os dados agora.")
    assert orientacao in turno["resposta"]
    assert "clientes.csv" not in turno["resposta"]
    assert {campo: valor for campo, valor in turno["contexto"].items() if campo != "historico_ia"} == sessao
    assert turno["contexto"]["historico_ia"][-1][1] == turno["resposta"]
    assert CPF_FICTICIO not in repr(turno["contexto"]["historico_ia"])
    assert "20/05/1990" not in repr(turno["contexto"]["historico_ia"])
