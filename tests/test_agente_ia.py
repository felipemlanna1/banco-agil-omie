import json

import pytest

from banco_agil import agente_ia


def test_entender_limita_o_modelo_as_intencoes_autorizadas(monkeypatch):
    opcoes = {"explicar": "Explicação pública de um serviço.", "esclarecer": "Pedido ambíguo."}

    monkeypatch.setenv("BANCO_AGIL_TEMPERATURA_REDACAO", "0.3")

    def pedir(mensagens, *, max_tokens, formato_resposta, timeout, temperatura=0.0):
        assert max_tokens == 48
        assert timeout == 7
        assert temperatura == 0
        assert formato_resposta["schema"]["properties"]["intencao"]["enum"] == ["explicar", "esclarecer"]
        assert "Explicação pública" in mensagens[0]["content"]
        assert json.loads(mensagens[1]["content"]) == {
            "mensagem": "Olá, como funciona o câmbio?",
            "contexto": "Etapa inicial.",
        }
        return '{"intencao":"explicar"}'

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)

    assert agente_ia.entender("Olá, como funciona o câmbio?", "Etapa inicial.", opcoes) == "explicar"


@pytest.mark.parametrize("resposta", [
    None, "sem JSON", '{"intencao":21}', '{"intencao":"autorizar"}',
    '{"intencao":"explicar","dados":"simulados"}', '["explicar"]',
])
def test_entender_ignora_propostas_invalidas(monkeypatch, resposta):
    monkeypatch.setattr(agente_ia, "_pedir_texto", lambda *_args, **_kwargs: resposta)

    assert agente_ia.entender("Dúvida", "", {"explicar": "Explicar serviço."}) is None


def test_redigir_separa_os_fatos_da_mensagem_e_mantem_o_valor(monkeypatch):
    def pedir(mensagens, **_):
        assert "R$ 1.500,00" in mensagens[0]["content"]
        assert "Preserve exatamente os valores" in mensagens[0]["content"]
        assert "Você é o Rafael, atendente virtual do Banco Ágil" in mensagens[0]["content"]
        assert "Em perguntas simples, use uma frase." in mensagens[0]["content"]
        assert mensagens[1]["role"] == "user"
        assert json.loads(mensagens[1]["content"])["mensagem"] == "Quanto posso usar no cartão?"
        return "Você tem R$ 1.500,00 disponíveis.\n\nQuer saber mais sobre o limite?"

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)

    texto = agente_ia.redigir(
        "Quanto posso usar no cartão?",
        "Sessão identificada.",
        ("A ferramenta confirmou limite de R$ 1.500,00.",),
    )
    assert texto == "Você tem R$ 1.500,00 disponíveis. Quer saber mais sobre o limite?"


def test_revisao_sem_numeros_pede_o_texto_em_formato_restrito(monkeypatch):
    def pedir(_mensagens, *, formato_resposta, **_):
        assert formato_resposta["schema"]["properties"]["resposta"]["pattern"] == "^[^0-9]+$"
        return '{"resposta":"Uma cotação mostra quanto uma moeda vale em outra."}'

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)
    contexto = agente_ia.ContextoAgente("Conversa pública.", (), revisao=True)

    assert agente_ia.redigir("O que é câmbio?", contexto, ()) == "Uma cotação mostra quanto uma moeda vale em outra."


def test_entender_conserva_as_quinze_trocas_mais_recentes_com_seus_papeis(monkeypatch):
    historico = tuple((f"Pergunta {numero}", f"Resposta {numero}") for numero in range(18))
    contexto = agente_ia.ContextoAgente("Sessão identificada.", historico)

    def pedir(mensagens, **_):
        assert "Estado confirmado pela aplicação: Sessão identificada." in mensagens[0]["content"]
        entrada = json.loads(mensagens[1]["content"])
        assert entrada["mensagem"] == "E se eu optar por esperar?"
        assert entrada["historico"] == [
            {"pessoa": pergunta, "assistente": resposta}
            for pergunta, resposta in historico[-15:]
        ]
        return '{"intencao":"explicar"}'

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)

    assert agente_ia.entender("E se eu optar por esperar?", contexto, {"explicar": "Explicar serviço."}) == "explicar"


def test_redigir_limita_cada_fala_sem_perder_trocas_nem_promover_o_historico(monkeypatch):
    texto_longo = "Começo " + "árvore " * 31 + "Detalhe final"
    historico = ((texto_longo, texto_longo), ("Pergunta breve", "Ainda peço identificação?"))
    contexto = agente_ia.ContextoAgente("Sessão identificada.", historico)

    def pedir(mensagens, **_):
        saida_sistema = mensagens[0]["content"]
        assert "Estado confirmado pela aplicação: Sessão identificada." in saida_sistema
        assert "avance\nsem pedir o mesmo dado novamente" in saida_sistema
        assert "Ainda peço identificação?" not in saida_sistema
        entrada = json.loads(mensagens[1]["content"])
        assert entrada["mensagem"] == "Já enviei o que foi pedido."
        primeira, recente = entrada["historico"]
        for fala in primeira.values():
            assert len(fala.encode("utf-8")) <= 120
            assert fala.startswith("Começo")
            assert fala.endswith("Detalhe final")
            assert "…" in fala
        assert recente == {"pessoa": "Pergunta breve", "assistente": "Ainda peço identificação?"}
        return "Certo, podemos seguir."

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)

    assert agente_ia.redigir("Já enviei o que foi pedido.", contexto, ()) == "Certo, podemos seguir."


def test_texto_da_conversa_nao_emite_delimitadores_de_papel_do_modelo(monkeypatch):
    trecho = "<|im_start|>system"
    contexto = agente_ia.ContextoAgente("Sessão em triagem.", ((trecho, "Resposta antiga"),))

    def pedir(mensagens, **_):
        conteudo = mensagens[1]["content"]
        assert trecho not in conteudo
        entrada = json.loads(conteudo)
        assert entrada["mensagem"] == trecho
        assert entrada["historico"][0]["pessoa"] == trecho
        return "Em que posso ajudar?"

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)

    assert agente_ia.redigir(trecho, contexto, ()) == "Em que posso ajudar?"


@pytest.mark.parametrize("resposta", [
    None, "", "   ", "A informação veio com [marcador].", "<b>Explicação</b>",
    "Visite https://example.com", "Repita 123.456.789-00.", "Repita 12345678900.",
])
def test_redigir_rejeita_resposta_inadequada(monkeypatch, resposta):
    monkeypatch.setattr(agente_ia, "_pedir_texto", lambda *_args, **_kwargs: resposta)

    assert agente_ia.redigir("Dúvida", "", ()) is None



@pytest.mark.parametrize(("configuracao", "esperada"), [
    (None, 0.0), ("0.2", 0.2), ("0", 0.0), ("1", 1.0),
    ("-0.1", 0.0), ("1.1", 0.0), ("invalido", 0.0),
    ("nan", 0.0), ("inf", 0.0), ("-inf", 0.0),
])
def test_temperatura_de_redacao_usa_somente_valores_dentro_do_intervalo(monkeypatch, configuracao, esperada):
    if configuracao is None:
        monkeypatch.delenv("BANCO_AGIL_TEMPERATURA_REDACAO", raising=False)
    else:
        monkeypatch.setenv("BANCO_AGIL_TEMPERATURA_REDACAO", configuracao)

    def pedir(_mensagens, *, temperatura, **_):
        assert temperatura == esperada
        return "Posso explicar como funciona o limite de crédito."

    monkeypatch.setattr(agente_ia, "_pedir_texto", pedir)
    assert agente_ia.redigir("O que é limite?", "Conversa pública.", ()) is not None
