import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import texto_para_historico
from banco_agil import entrada_estruturada
from banco_agil.fluxo import Etapa, Fase


APP = Path(__file__).resolve().parents[1] / "app.py"
SUGESTOES_PUBLICAS = {"Me identificar", "Entender o limite", "Entender o câmbio"}


def test_historico_mascara_identificadores_ao_lado_de_texto_livre():
    bruto = "CPF 012.345.678-99, nascimento 20/05/1990, e-mail maria@example.com e (11) 91234-5678."
    assert texto_para_historico(bruto, "assunto") == (
        "CPF [CPF informado], nascimento [data informada], e-mail [e-mail informado] e [telefone informado]."
    )
    assert texto_para_historico("trabalho como autônomo", "emprego") == "[ocupação informada]"
    assert texto_para_historico("tenho 2 filhos", "dependentes") == "[dependentes informados]"


@pytest.mark.parametrize(
    ("etapa", "mensagem", "esperada"),
    [
        (Etapa.CPF, "Oi, tudo bem?", "Oi, tudo bem?"),
        (Etapa.CPF, "Quais serviços vocês oferecem?", "Quais serviços vocês oferecem?"),
        (Etapa.CPF, "O CPF é 11 dígitos?", "O CPF é 11 dígitos?"),
        (Etapa.CPF, "Meu CPF é 012.345.678-99", "Meu CPF é [CPF informado]"),
        (Etapa.CPF, "Meu CPF fictício é: 012.345.678-99", "Meu CPF fictício é: [CPF informado]"),
        (Etapa.CPF, "Meu CPF é 012.345, digitei só o começo", "Meu CPF é [CPF informado], digitei só o começo"),
        (Etapa.CPF, "012.345.", "[CPF informado]"),
        (Etapa.NASCIMENTO, "Por que vocês pedem a data de nascimento?", "Por que vocês pedem a data de nascimento?"),
        (Etapa.NASCIMENTO, "Vocês pedem a data de nascimento 2 vezes?", "Vocês pedem a data de nascimento 2 vezes?"),
        (Etapa.NASCIMENTO, "Eu nasci em 20/05/1990", "Eu nasci em [data informada]"),
        (Etapa.NASCIMENTO, "Eu nasci no dia 20 / 05 / 1990", "Eu nasci no dia [data informada]"),
        (Etapa.NASCIMENTO, "Eu nasci em 20 de maio de 1990", "Eu nasci em [data informada]"),
        (Etapa.NASCIMENTO, "20/05", "[data informada]"),
        (Etapa.NASCIMENTO, "Minha data de nascimento é 20/05, falta o ano", "Minha data de nascimento é [data informada], falta o ano"),
        (Etapa.NASCIMENTO, "Me explique os 2 passos", "Me explique os 2 passos"),
        (Etapa.CPF, "<strong>Olá</strong>", "<strong>Olá</strong>"),
        (Etapa.CPF, "Meu celular é 912345678, posso continuar?", "Meu celular é [telefone informado], posso continuar?"),
    ],
)
def test_historico_distingue_mensagens_de_valores_de_identificacao(etapa, mensagem, esperada):
    assert texto_para_historico(mensagem, etapa) == esperada


def autenticar(ui):
    ui.chat_input[0].set_value("01234567899").run()
    ui.chat_input[0].set_value("20/05/1990").run()


def test_interface_mostra_conversa_publica_e_mascara_dados_durante_identificacao(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    abertura = ui.session_state.historico[0][1].casefold()
    assert "sou o rafael, atendente virtual do banco ágil" in abertura
    assert "como posso ajudar" in abertura and "cpf" not in abertura

    saudacao = "Oi, tudo bem?"
    ui.chat_input[0].set_value(saudacao).run()
    assert ui.session_state.historico[-2] == ("user", saudacao)
    assert any(elemento.value == saudacao for elemento in ui.text)
    replica = ui.session_state.historico[-1][1].casefold()
    assert "tudo bem" in replica and "cpf" not in replica

    ui.chat_input[0].set_value("Como você se chama?").run()
    assert ui.session_state.historico[-1][1] == "Sou o Rafael, atendente virtual do Banco Ágil."

    pergunta = "Quais serviços o Banco Ágil oferece?"
    ui.chat_input[0].set_value(pergunta).run()
    assert ui.session_state.historico[-2] == ("user", pergunta)
    replica = ui.session_state.historico[-1][1].casefold()
    assert "limite" in replica and "cotação" in replica and "cpf" not in replica
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.CPF

    ui.chat_input[0].set_value("Meu CPF é 012.345.678-99").run()
    assert ui.session_state.historico[-2] == ("user", "Meu CPF é [CPF informado]")
    pergunta = "Por que vocês pedem minha data de nascimento?"
    ui.chat_input[0].set_value(pergunta).run()
    assert ui.session_state.historico[-2] == ("user", pergunta)
    assert "cadastro" in ui.session_state.historico[-1][1].casefold()
    assert any(elemento.value == pergunta for elemento in ui.text)
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.NASCIMENTO

    ui.chat_input[0].set_value("Eu nasci em 20/05/1990").run()
    assert ui.session_state.historico[-2] == ("user", "Eu nasci em [data informada]")
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.ASSUNTO
    assert all("012.345.678-99" not in texto and "20/05/1990" not in texto for _, texto in ui.session_state.historico)


def test_atalhos_tem_escopo_da_sessao_e_nao_gravam_pedido_sozinhos(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    acoes_de_sessao = {"Novo atendimento", "Encerrar atendimento"}
    assert {botao.label for botao in ui.button} == acoes_de_sessao | SUGESTOES_PUBLICAS
    assert any("Assistente virtual" in legenda.value for legenda in ui.caption)

    autenticar(ui)
    assert {botao.label for botao in ui.button} >= {"Consultar limite", "Pedir aumento", "Ver cotação"}
    ui.button(key="atalho-consultar limite").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.ASSUNTO
    assert {botao.label for botao in ui.button} >= {"Consultar limite", "Pedir aumento", "Ver cotação"}
    ui.chat_input[0].set_value("Quanto ainda tenho no cartão e qual é a cotação do euro?").run()
    assert {botao.label for botao in ui.button} == acoes_de_sessao | {"Voltar às opções"}
    ui.chat_input[0].set_value("a primeira").run()
    ui.button(key="atalho-solicitar aumento de limite").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.VALOR
    assert {botao.label for botao in ui.button} == acoes_de_sessao | {"Voltar às opções"}
    assert len([item for item in ui.session_state.historico if item[0] == "user"]) == 6
    ui.run()
    assert len([item for item in ui.session_state.historico if item[0] == "user"]) == 6
    with (tmp_path / "solicitacoes_aumento_limite.csv").open(newline="", encoding="utf-8") as arquivo:
        assert list(csv.DictReader(arquivo)) == []


@pytest.mark.parametrize("pedido", ["consultar limite", "solicitar aumento de limite", "câmbio"])
def test_pedido_digitado_antes_da_identificacao_orienta_sem_executar(tmp_path, monkeypatch, pedido):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    ui.chat_input[0].set_value("Oi, tudo bem?").run()
    assert {botao.label for botao in ui.button} >= SUGESTOES_PUBLICAS
    ui.chat_input[0].set_value(pedido).run()

    assert ui.session_state.historico[-2] == ("user", pedido)
    resposta = ui.session_state.historico[-1][1].casefold()
    assert "cpf" in resposta and "dados para testar" in resposta and "r$" not in resposta
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.CPF
    assert "cpf" not in ui.session_state.turno["contexto"]
    botoes = {botao.label for botao in ui.button}
    assert botoes.isdisjoint(SUGESTOES_PUBLICAS)
    ui.run()
    assert [texto for papel, texto in ui.session_state.historico if papel == "user"] == [
        "Oi, tudo bem?", pedido,
    ]
    ui.chat_input[0].set_value("01234567899").run()
    assert any("DD/MM/AAAA" in legenda.value for legenda in ui.caption)


def test_atalho_publico_de_identificacao_abre_coleta(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    ui.button(key="servico-publico-Quero me identificar").click().run()
    assert ui.session_state.turno["contexto"]["identificacao_solicitada"]
    assert "cpf" not in ui.session_state.turno["contexto"]


def test_confirmacoes_do_fluxo_e_pergunta_da_entrevista_aparecem_na_interface(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    monkeypatch.delenv("BANCO_AGIL_MODELO_LOCAL", raising=False)
    monkeypatch.setattr(
        entrada_estruturada, "pedir_texto",
        lambda *_, **__: '{"campo":"renda","selecao":"valor"}',
    )
    ui = AppTest.from_file(APP).run()
    autenticar(ui)
    ui.chat_input[0].set_value("Quero um aumento para 5000").run()

    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.CONFIRMAR_VALOR
    assert "R$ 5.000,00" in ui.session_state.historico[-1][1]
    arquivo_pedidos = tmp_path / "solicitacoes_aumento_limite.csv"
    with arquivo_pedidos.open(newline="", encoding="utf-8") as arquivo:
        assert list(csv.DictReader(arquivo)) == []

    ui.button(key="aceitar-etapa").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.CONVITE
    ui.button(key="aceitar-etapa").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.RENDA
    ui.chat_input[0].set_value("No fim do mês, entram R$ 4,2 mil de salário.").run()

    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.RENDA
    assert "R$ 4.200,00" in ui.session_state.historico[-1][1]
    assert ui.session_state.historico[-2] == ("user", "[renda informada]")
    assert ui.session_state.turno["origem_resposta"] == "ia_local_e_regras"
    assert ui.button(key="aceitar-etapa").label == "Confirmar dado"
    ui.button(key="aceitar-etapa").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.EMPREGO
    assert "tipo de emprego" in ui.session_state.historico[-1][1]
    assert not ui.exception


def test_recusa_de_cpf_exibe_atalhos_publicos_em_vez_de_insistir_na_identificacao(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    monkeypatch.delenv("BANCO_AGIL_MODELO_LOCAL", raising=False)
    ui = AppTest.from_file(APP, default_timeout=15).run()
    ui.chat_input[0].set_value("câmbio").run()
    ui.chat_input[0].set_value("Nao quero passar meu cpf tem outro jeito?").run()

    assert any(botao.label == "Entender a cotação" for botao in ui.button)
    assert not any("Use o CPF fictício" in legenda.value for legenda in ui.caption)
    assert "identificacao_solicitada" not in ui.session_state.turno["contexto"]
    assert ui.session_state.turno["contexto"]["identificacao_recusada"]
    ui.button(key="servico-publico-Como funciona?").click().run()
    assert "Uma cotação mostra quanto uma moeda vale em outra" in ui.session_state.historico[-1][1]
    ui.button(key="servico-publico-Quero mudar de assunto").click().run()
    assert {botao.label for botao in ui.button} >= SUGESTOES_PUBLICAS
    assert ui.session_state.turno["contexto"] == {"etapa": Etapa.CPF}


def test_erro_inesperado_limpa_envio_e_reabilita_conversa(tmp_path, monkeypatch):
    from banco_agil import fluxo

    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    chamadas = []

    def falhar(**turno):
        chamadas.append(turno["mensagem"])
        raise RuntimeError

    monkeypatch.setattr(fluxo, "processar_turno", falhar)
    ui.chat_input[0].set_value("Oi").run()
    assert chamadas == ["Oi"]
    assert ui.session_state.historico[-2] == ("user", "Oi")
    assert "Houve uma falha" in ui.session_state.historico[-1][1]
    assert "mensagem_pendente" not in ui.session_state
    assert not ui.chat_input[0].disabled
    ui.run()
    assert chamadas == ["Oi"]


def test_interface_exibe_texto_literal_do_usuario(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    autenticar(ui)
    ui.chat_input[0].set_value("**Minha mensagem** com maria@example.com").run()
    esperada = "**Minha mensagem** com [e-mail informado]"
    assert any(elemento.value == esperada for elemento in ui.text)
    assert all("maria@example.com" not in texto for _, texto in ui.session_state.historico)
    assert all(esperada not in elemento.value for elemento in ui.markdown)


def test_identidade_fixa_e_controles_usam_fluxo_da_conversa(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()

    def verificar_identidade(fase):
        assert ui.session_state.turno["fase"] == fase
        assert [legenda.value for legenda in ui.caption if "Assistente virtual" in legenda.value] == [
            "Rafael · Assistente virtual",
        ]
        assert any(legenda.value == "Rafael" for legenda in ui.caption)
        assert {legenda.value for legenda in ui.caption}.isdisjoint({"Triagem", "Crédito", "Entrevista de crédito", "Câmbio"})

    verificar_identidade(Fase.TRIAGEM)
    assert any("dados fictícios" in legenda.value for legenda in ui.caption)
    autenticar(ui)
    ui.button(key="atalho-solicitar aumento de limite").click().run()
    verificar_identidade(Fase.CREDITO)
    ui.chat_input[0].set_value("3000").run()
    ui.chat_input[0].set_value("sim").run()
    verificar_identidade(Fase.ENTREVISTA)
    ui.button(key="cancelar-operacao").click().run()
    assert ui.session_state.turno["contexto"] == {"etapa": Etapa.ASSUNTO, "cpf": "01234567899"}
    ui.button(key="atalho-câmbio").click().run()
    verificar_identidade(Fase.CAMBIO)
    ui.button(key="encerrar-atendimento").click().run()
    verificar_identidade(Fase.ENCERRADO)
    assert ui.chat_input[0].disabled
    assert ui.session_state.turno["contexto"] == {"etapa": Etapa.ENCERRADO}
    assert ui.session_state.historico[-1] == ("assistant", "Atendimento encerrado. Até logo!")
    assert [botao.label for botao in ui.button] == ["Novo atendimento"]
    ui.button(key="novo-apos-encerramento").click().run()
    assert ui.session_state.turno["contexto"] == {"etapa": Etapa.CPF}
    assert len(ui.session_state.historico) == 1


def test_reinicio_na_coleta_pede_confirmacao_e_preserva_pedido_gravado(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    autenticar(ui)
    ui.button(key="atalho-solicitar aumento de limite").click().run()
    ui.chat_input[0].set_value("1300").run()
    arquivo = tmp_path / "solicitacoes_aumento_limite.csv"
    gravado = arquivo.read_bytes()
    assert b",1300.00,aprovado" in gravado

    ui.button(key="atalho-solicitar aumento de limite").click().run()
    historico = list(ui.session_state.historico)
    ui.button(key="novo-atendimento").click().run()
    assert len(ui.warning) == 1
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.VALOR
    assert ui.session_state.historico == historico

    ui.button(key="continuar-atendimento").click().run()
    assert len(ui.warning) == 0
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.VALOR
    ui.button(key="novo-atendimento").click().run()
    ui.button(key="confirmar-reinicio").click().run()
    assert ui.session_state.turno["contexto"] == {"etapa": Etapa.CPF}
    assert len(ui.session_state.historico) == 1
    assert arquivo.read_bytes() == gravado
