import csv
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import texto_para_historico
from banco_agil.fluxo import Etapa, Fase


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
    acoes_de_sessao = {"Novo atendimento", "Encerrar atendimento"}
    assert {botao.label for botao in ui.button} == acoes_de_sessao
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
        assert [legenda.value for legenda in ui.caption if "Assistente virtual" in legenda.value] == ["Assistente virtual"]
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
