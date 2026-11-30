from email.message import Message
from io import BytesIO
from urllib.error import HTTPError
from urllib.request import HTTPHandler, HTTPSHandler, ProxyHandler, Request, build_opener
from urllib.response import addinfourl

import pytest

from banco_agil import http_json


_AWESOMEAPI = "https://economia.awesomeapi.com.br/json/last/USD-BRL"
_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/modelo:generateContent"


@pytest.fixture
def resposta_ficticia(monkeypatch):
    def instalar(corpo, status=200, localizacao=None):
        arquivo = BytesIO(corpo)
        chamadas = []

        class RespostaLocal(HTTPSHandler, HTTPHandler):
            def https_open(self, requisicao):
                chamadas.append(requisicao)
                cabecalhos = Message()
                if localizacao is not None:
                    cabecalhos["Location"] = localizacao
                resposta = addinfourl(arquivo, cabecalhos, requisicao.full_url, status)
                resposta.msg = "Resposta fictícia"
                return resposta

            http_open = https_open

        abridor = build_opener(ProxyHandler({}), RespostaLocal(), http_json._SemRedirecionamento())
        monkeypatch.setattr(http_json, "_abridor", abridor)
        return arquivo, chamadas

    return instalar


@pytest.mark.parametrize("url", [_AWESOMEAPI, _GEMINI])
def test_ler_json_consome_objeto_e_fecha_resposta(url, resposta_ficticia):
    arquivo, chamadas = resposta_ficticia(b'{"resultado": {"confirmado": true}}')
    assert http_json.ler_json(Request(url), 3.5) == {"resultado": {"confirmado": True}}
    assert len(chamadas) == 1 and chamadas[0].timeout == 3.5 and arquivo.closed


@pytest.mark.parametrize("url", [
    "http://economia.awesomeapi.com.br/",
    "https://outro-provedor.example.test/",
    "https://economia.awesomeapi.com.br.example.test/",
    "https://economia.awesomeapi.com.br:8443/",
    "https://conta@generativelanguage.googleapis.com/",
])
def test_ler_json_rejeita_destinos_imprevistos_antes_de_abrir(url, resposta_ficticia):
    _, chamadas = resposta_ficticia(b"{}")
    with pytest.raises(ValueError, match="Destino HTTPS externo"):
        http_json.ler_json(Request(url), 5)
    assert chamadas == []


def test_ler_json_preserva_host_da_requisicao_e_recusa_troca_de_autoridade(resposta_ficticia):
    req = Request(_AWESOMEAPI)
    resposta_ficticia(b"{}")
    assert http_json.ler_json(req, 5) == {}
    _, chamadas = resposta_ficticia(b"{}")
    assert http_json.ler_json(req, 5) == {}
    assert len(chamadas) == 1

    _, chamadas = resposta_ficticia(b"{}")
    req.add_header("Host", "outro-provedor.example.test")
    with pytest.raises(ValueError, match="Destino HTTPS externo"):
        http_json.ler_json(req, 5)
    assert chamadas == []


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_ler_json_recusa_redirecionamento_e_fecha_a_resposta(status, resposta_ficticia):
    arquivo, chamadas = resposta_ficticia(b"{}", status=status, localizacao="https://outro-provedor.example.test/")
    requisicao = Request(_AWESOMEAPI, headers={"x-api-key": "chave-ficticia"})
    with pytest.raises(HTTPError, match="Redirecionamento externo não permitido") as falha:
        http_json.ler_json(requisicao, 5)
    assert falha.value.code == status
    assert [chamada.full_url for chamada in chamadas] == [_AWESOMEAPI]
    assert arquivo.closed


def test_ler_json_rejeita_resposta_acima_do_limite(resposta_ficticia):
    limite = http_json._LIMITE_RESPOSTA_BYTES
    aceita, _ = resposta_ficticia(b"{}" + b" " * (limite - 2))
    assert http_json.ler_json(Request(_AWESOMEAPI), 5) == {}
    assert aceita.closed

    excede, _ = resposta_ficticia(b"{}" + b" " * (limite - 1))
    with pytest.raises(ValueError, match="limite de bytes"):
        http_json.ler_json(Request(_AWESOMEAPI), 5)
    assert excede.closed


@pytest.mark.parametrize("corpo,mensagem", [
    (b"[1, 2]", "objeto JSON"),
    (b"{", "JSON inválido"),
    (b'{"valor": NaN}', "JSON inválido"),
])
def test_ler_json_rejeita_contrato_invalido(corpo, mensagem, resposta_ficticia):
    arquivo, _ = resposta_ficticia(corpo)
    with pytest.raises(ValueError, match=mensagem):
        http_json.ler_json(Request(_AWESOMEAPI), 5)
    assert arquivo.closed
