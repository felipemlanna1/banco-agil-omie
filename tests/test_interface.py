import csv
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import texto_para_historico
from banco_agil.fluxo import Etapa


APP = Path(__file__).resolve().parents[1] / "app.py"


def test_historico_mascara_identificadores_ao_lado_de_texto_livre():
    bruto = "CPF 012.345.678-99, nascimento 20/05/1990, e-mail maria@example.com e (11) 91234-5678."
    assert texto_para_historico(bruto, "assunto") == (
        "CPF [CPF informado], nascimento [data informada], e-mail [e-mail informado] e [telefone informado]."
    )
    assert texto_para_historico("trabalho como autônomo", "emprego") == "[ocupação informada]"
    assert texto_para_historico("tenho 2 filhos", "dependentes") == "[dependentes informados]"


def autenticar(ui):
    ui.chat_input[0].set_value("01234567899").run()
    ui.chat_input[0].set_value("20/05/1990").run()


def test_atalhos_tem_escopo_da_sessao_e_nao_gravam_pedido_sozinhos(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    assert [botao.label for botao in ui.button] == ["Novo atendimento"]
    assert any("Assistente virtual" in legenda.value for legenda in ui.caption)

    autenticar(ui)
    assert {botao.label for botao in ui.button} >= {"Consultar limite", "Pedir aumento", "Ver cotação"}
    ui.button(key="atalho-consultar limite").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.ASSUNTO
    assert {botao.label for botao in ui.button} >= {"Consultar limite", "Pedir aumento", "Ver cotação"}
    ui.chat_input[0].set_value("Quanto ainda tenho no cartão e qual é a cotação do euro?").run()
    assert [botao.label for botao in ui.button] == ["Novo atendimento"]
    ui.chat_input[0].set_value("a primeira").run()
    ui.button(key="atalho-solicitar aumento de limite").click().run()
    assert ui.session_state.turno["contexto"]["etapa"] == Etapa.VALOR
    assert [botao.label for botao in ui.button] == ["Novo atendimento"]
    assert len([item for item in ui.session_state.historico if item[0] == "user"]) == 6
    ui.run()
    assert len([item for item in ui.session_state.historico if item[0] == "user"]) == 6
    with (tmp_path / "solicitacoes_aumento_limite.csv").open(newline="", encoding="utf-8") as arquivo:
        assert list(csv.DictReader(arquivo)) == []


def test_interface_exibe_texto_literal_do_usuario(tmp_path, monkeypatch):
    monkeypatch.setenv("BANCO_AGIL_DADOS_DIR", str(tmp_path))
    ui = AppTest.from_file(APP, default_timeout=15).run()
    autenticar(ui)
    ui.chat_input[0].set_value("**Minha mensagem** com maria@example.com").run()
    esperada = "**Minha mensagem** com [e-mail informado]"
    assert any(elemento.value == esperada for elemento in ui.text)
    assert all("maria@example.com" not in texto for _, texto in ui.session_state.historico)
    assert all(esperada not in elemento.value for elemento in ui.markdown)
