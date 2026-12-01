import json

import pytest

from banco_agil import conversa_ia, modelo_local
from banco_agil.fluxo import Etapa, Fase, processar_turno


def test_acolhimento_envia_o_evento_aprovado_sem_historico(monkeypatch):
    def pedir(mensagens, *, max_tokens):
        assert max_tokens == 48
        assert len(mensagens) == 2
        assert mensagens[-1] == {
            "role": "user", "content": "A pessoa prefere não se identificar e quer entender se existe outro jeito.",
        }
        return "Entendo sua escolha."

    monkeypatch.setattr(conversa_ia, "_pedir_texto", pedir)
    assert conversa_ia.redigir_acolhimento_identificacao("alternativa") == "Entendo sua escolha."


CPF_DEMO = "01234567899"
SAUDACAO = "Ola como estao as coisas?"
ESCLARECIMENTO = "Uai mas nem falei sobre isso"
RESPOSTA_SAUDACAO = "Oi! Tudo bem por aqui. E com você?"
RESPOSTA_ESCLARECIMENTO = "Você tem razão, eu me adiantei. Como você está?"


def ferramenta_inesperada(*_argumentos):
    pytest.fail("A conversa pública tentou chamar uma ferramenta indevidamente.")


class BancoProtegido:
    def __getattr__(self, _nome):
        ferramenta_inesperada()


def test_redige_mensagens_do_print_com_contexto_do_turno_anterior():
    chamadas = []

    def redigir(mensagem, anterior):
        chamadas.append((mensagem, anterior))
        return {SAUDACAO: RESPOSTA_SAUDACAO, ESCLARECIMENTO: RESPOSTA_ESCLARECIMENTO}[mensagem]

    ferramentas = {
        "banco": BancoProtegido(), "classificador": ferramenta_inesperada,
        "cotar": ferramenta_inesperada, "redator": redigir,
    }
    primeiro = processar_turno(mensagem=SAUDACAO, **ferramentas)
    segundo = processar_turno(
        mensagem=ESCLARECIMENTO, fase=primeiro["fase"], contexto=primeiro["contexto"],
        **ferramentas,
    )

    assert chamadas == [(SAUDACAO, None), (ESCLARECIMENTO, (SAUDACAO, RESPOSTA_SAUDACAO))]
    assert primeiro["resposta"] == RESPOSTA_SAUDACAO
    assert segundo["resposta"] == RESPOSTA_ESCLARECIMENTO
    for turno in (primeiro, segundo):
        assert turno["origem_resposta"] == "ia_local"
        assert turno["fase"] == Fase.TRIAGEM
        assert turno["contexto"]["etapa"] == Etapa.CPF
        assert "cpf" not in turno["contexto"]
        assert "cpf_candidato" not in turno["contexto"]


def test_resposta_de_regras_fica_disponivel_se_redator_nao_responder():
    chamadas = []

    def redigir(mensagem, anterior):
        chamadas.append((mensagem, anterior))

    turno = processar_turno(mensagem=SAUDACAO, banco=BancoProtegido(), redator=redigir)

    assert chamadas == [(SAUDACAO, None)]
    assert turno["resposta"].strip()
    assert turno["origem_resposta"] == "regras"
    assert turno["contexto"]["etapa"] == Etapa.CPF


@pytest.mark.parametrize("texto_do_modelo", [
    "Encontre detalhes em https://example.com.",
    "O valor é quinhentos reais, ou R$ 500,00.",
    "Seu pedido foi aprovado.",
])
def test_modelo_nao_publica_link_valor_ou_resultado_de_operacao(texto_do_modelo):
    padrao = processar_turno(mensagem=SAUDACAO, banco=BancoProtegido(), redator=lambda *_: None)
    turno = processar_turno(
        mensagem=SAUDACAO, banco=BancoProtegido(), redator=lambda *_: texto_do_modelo,
    )

    assert turno["resposta"] == padrao["resposta"]
    assert turno["origem_resposta"] == "regras"
    assert turno["contexto"] == padrao["contexto"]


@pytest.mark.parametrize("mensagem", [
    "Meu contato é cliente@exemplo.com. Como vai?",
    "Meu telefone é (11) 98765-4321. Como vai?",
    "Oi, eu nasci em 20/05/1990.",
    "Oi, meu CPF é 012.345.678-99. Como vai?",
])
def test_redator_nao_recebe_dados_sensiveis_em_texto_livre(mensagem):
    turno = processar_turno(mensagem=mensagem, banco=BancoProtegido(), redator=ferramenta_inesperada)

    assert turno["origem_resposta"] == "regras"
    assert turno["fase"] == Fase.TRIAGEM
    assert "cpf" not in turno["contexto"]


def test_solicitacao_e_autenticacao_seguem_pelas_regras_sem_redator():
    tentativas = []

    class BancoObservado(BancoProtegido):
        def autenticar(self, cpf, data):
            tentativas.append((cpf, data))
            return True

    ferramentas = {"banco": BancoObservado(), "redator": ferramenta_inesperada}
    pedido = processar_turno(mensagem="Quero consultar meu limite", **ferramentas)
    cpf = processar_turno(mensagem="012.345.678-99", contexto=pedido["contexto"], **ferramentas)

    assert tentativas == []
    assert pedido["contexto"]["etapa"] == Etapa.CPF
    assert "CPF" in pedido["resposta"]
    assert cpf["contexto"]["etapa"] == Etapa.NASCIMENTO
    assert cpf["contexto"]["cpf_candidato"] == CPF_DEMO
    assert "nascimento" in cpf["resposta"]

    nascimento = processar_turno(mensagem="20/05/1990", contexto=cpf["contexto"], **ferramentas)

    assert tentativas == [(CPF_DEMO, "1990-05-20")]
    assert nascimento["contexto"]["etapa"] == Etapa.ASSUNTO
    assert nascimento["contexto"]["cpf"] == CPF_DEMO
    assert all(turno["origem_resposta"] == "regras" for turno in (pedido, cpf, nascimento))


@pytest.mark.parametrize(("motivo", "esperado"), [("stop", RESPOSTA_ESCLARECIMENTO), ("length", None)])
def test_adaptador_local_envia_a_ultima_troca_e_descarta_resposta_truncada(monkeypatch, motivo, esperado):
    class Resposta:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, limite):
            assert limite == 16_384
            return json.dumps({"choices": [{
                "finish_reason": motivo, "message": {"content": f" {RESPOSTA_ESCLARECIMENTO} "},
            }]}).encode()

    class Conexao:
        fechada = False

        def __init__(self, host, porta, *, timeout):
            assert (host, porta, timeout) == ("127.0.0.1", 8566, 12)

        def request(self, metodo, caminho, *, body, headers):
            assert (metodo, caminho) == ("POST", "/v1/chat/completions")
            assert headers == {"Content-Type": "application/json"}
            dados = json.loads(body)
            assert dados["model"] == "modelo-teste"
            assert dados["temperature"] == 0
            assert dados["messages"][0]["role"] == "system"
            assert "corrigindo um mal-entendido" in dados["messages"][0]["content"]
            assert dados["messages"][1:] == [
                {"role": "user", "content": SAUDACAO},
                {"role": "assistant", "content": RESPOSTA_SAUDACAO},
                {"role": "user", "content": ESCLARECIMENTO},
            ]

        def getresponse(self):
            return Resposta()

        def close(self):
            type(self).fechada = True

    monkeypatch.setenv("BANCO_AGIL_MODELO_LOCAL", "modelo-teste")
    monkeypatch.setattr(modelo_local, "HTTPConnection", Conexao)

    assert conversa_ia.redigir_localmente(ESCLARECIMENTO, (SAUDACAO, RESPOSTA_SAUDACAO)) == esperado
    assert Conexao.fechada


def test_grafo_usa_resposta_de_regras_quando_inferencia_local_esta_indisponivel(monkeypatch):
    class ConexaoIndisponivel:
        fechada = False

        def __init__(self, *_args, **_kwargs):
            pass

        def request(self, *_args, **_kwargs):
            raise TimeoutError

        def close(self):
            type(self).fechada = True

    monkeypatch.setenv("BANCO_AGIL_MODELO_LOCAL", "modelo-teste")
    monkeypatch.setattr(modelo_local, "HTTPConnection", ConexaoIndisponivel)

    turno = processar_turno(mensagem=SAUDACAO, banco=BancoProtegido())

    assert turno["origem_resposta"] == "contingencia"
    assert turno["contexto"]["etapa"] == Etapa.CPF
    assert ConexaoIndisponivel.fechada
