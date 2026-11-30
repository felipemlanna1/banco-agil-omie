import json
from decimal import Decimal

import pytest

from banco_agil import integracoes


def test_reconhece_moedas_e_intencoes_localmente(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert integracoes.identificar_intencao("quero aumentar meu limite").acao == "solicitar_aumento"
    assert integracoes.identificar_intencao("consultar limite").acao == "consultar_limite"
    assert integracoes.identificar_intencao("cotação do dólar canadense").moeda == "CAD"
    assert integracoes.identificar_intencao("cotação atual").moeda is None


@pytest.mark.parametrize("modelo", ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3-flash-preview"])
def test_interpretacao_opcional_usa_esquema_e_valida_saida(monkeypatch, modelo):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-local")
    monkeypatch.setenv("GEMINI_MODEL", modelo)

    def resposta(req, timeout):
        assert req.full_url.endswith(f"/{modelo}:generateContent")
        corpo = json.loads(req.data)
        esquema = corpo["generationConfig"]["responseJsonSchema"]
        assert esquema["required"] == ["acao"]
        assert list(esquema["properties"]) == ["acao"]
        assert timeout == 5
        return {"candidates": [{"content": {"parts": [{"text": '{"acao":"cambio","moeda":"USD"}'}]}}]}

    monkeypatch.setattr(integracoes, "_ler_json", resposta)
    assert integracoes.identificar_intencao("Quanto vale o dinheiro dos Estados Unidos?") == integracoes.Intencao("cambio")


def test_interpretacao_protege_dados_e_trata_falha(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-local")
    chamadas = []

    def falhar(req, timeout):
        chamadas.append(req)
        raise TimeoutError

    monkeypatch.setattr(integracoes, "_ler_json", falhar)
    assert integracoes.identificar_intencao("sou 012.345.678-99").acao == "desconhecida"
    assert chamadas == []
    assert integracoes.identificar_intencao("preciso de uma informação").acao == "desconhecida"
    assert len(chamadas) == 1


def test_cotacao_interpreta_resposta_com_horario(monkeypatch):
    def resposta(req, timeout):
        assert req.full_url.endswith("/USD-BRL")
        assert timeout == 5
        return {"USDBRL": {"code": "USD", "codein": "BRL", "bid": "5.5432", "timestamp": "1618315045"}}

    monkeypatch.setattr(integracoes, "_ler_json", resposta)
    cotacao = integracoes.consultar_cotacao("dólar")
    assert (cotacao.par, cotacao.valor, cotacao.fonte) == ("USD/BRL", Decimal("5.5432"), "AwesomeAPI")
    assert "horário de Brasília" in cotacao.instante


@pytest.mark.parametrize("retorno", ({}, {"USDBRL": {"code": "USD", "codein": "BRL", "bid": "NaN"}}))
def test_cotacao_rejeita_payload_invalido(monkeypatch, retorno):
    monkeypatch.setattr(integracoes, "_ler_json", lambda *_: retorno)
    with pytest.raises(integracoes.CotacaoIndisponivel):
        integracoes.consultar_cotacao("USD")


@pytest.mark.parametrize("taxa", ["0", "-1", "1E+100000000", "1E-100000000", "1." + "2" * 64])
def test_cotacao_rejeita_taxa_fora_da_faixa_ou_precisao(monkeypatch, taxa):
    retorno = {"USDBRL": {"code": "USD", "codein": "BRL", "bid": taxa, "timestamp": "1618315045"}}
    monkeypatch.setattr(integracoes, "_ler_json", lambda *_: retorno)
    with pytest.raises(integracoes.CotacaoIndisponivel):
        integracoes.consultar_cotacao("USD")
