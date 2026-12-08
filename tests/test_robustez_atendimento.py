"""Cenários defensivos do atendimento com dados e dependências fictícios."""

from decimal import Decimal

import pytest

from banco_agil.fluxo import Etapa, Fase, processar_turno
from banco_agil.integracoes import Cotacao


CPF_A, NASCIMENTO_A = "01234567899", "1990-05-20"
CPF_B, NASCIMENTO_B = "12345678901", "1985-09-12"


class BancoFicticio:
    def __init__(self):
        self.consultas = []

    def autenticar(self, cpf, nascimento):
        return {CPF_A: NASCIMENTO_A, CPF_B: NASCIMENTO_B}.get(cpf) == nascimento

    def consultar_limite(self, cpf):
        self.consultas.append(cpf)
        return {CPF_A: Decimal("1000"), CPF_B: Decimal("4000")}[cpf]


@pytest.fixture(autouse=True)
def sem_servicos_externos(monkeypatch):
    monkeypatch.delenv("BANCO_AGIL_MODELO_LOCAL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def ferramenta_inesperada(*_args):
    pytest.fail("Este cenário não pode chamar esta ferramenta.")


def identificar(banco, cpf, nascimento, contexto=None):
    candidato = processar_turno(mensagem=cpf, contexto=contexto, banco=banco)
    valido = processar_turno(mensagem=nascimento, contexto=candidato["contexto"], banco=banco)
    assert valido["contexto"] == {"cpf": cpf, "etapa": Etapa.ASSUNTO}
    return valido["contexto"]


def test_tema_publico_e_repeticao_de_sim_nao_autorizam_servico_apos_identificacao():
    banco = BancoFicticio()
    aberto = processar_turno(mensagem="Gostaria de consultar meu limite.", banco=banco, cotar=ferramenta_inesperada)
    assert aberto["contexto"]["etapa"] == Etapa.CPF
    assert not aberto["contexto"].get("opcoes_pendentes")
    assert banco.consultas == []

    contexto = identificar(banco, CPF_A, NASCIMENTO_A, aberto["contexto"])
    for resposta in ("sim", "sim"):
        turno = processar_turno(mensagem=resposta, contexto=contexto, banco=banco, cotar=ferramenta_inesperada)
        assert turno["contexto"]["etapa"] == Etapa.ASSUNTO
        assert not turno["contexto"].get("opcoes_pendentes")
        assert banco.consultas == []
        contexto = turno["contexto"]

    consulta = processar_turno(mensagem="Consultar limite", contexto=contexto, banco=banco)
    assert "R$ 1.000,00" in consulta["resposta"]
    assert banco.consultas == [CPF_A]


def test_sessoes_intercaladas_isolam_memoria_e_valor_de_limite():
    banco = BancoFicticio()
    primeira = identificar(banco, CPF_A, NASCIMENTO_A)
    segunda = identificar(banco, CPF_B, NASCIMENTO_B)
    assunto = processar_turno(
        mensagem="Como funciona o limite de crédito? Meu exemplo usa girassol.",
        contexto=primeira, banco=banco, interprete=lambda *_: "explicar_limite",
        redator_integral=lambda *_: "Vamos usar girassol como seu exemplo de limite.",
    )
    assert "girassol" in repr(assunto["contexto"]["historico_ia"])

    def redigir_primeira(mensagem, contexto, fatos):
        assert "girassol" in repr(contexto.historico)
        dados_enviados = repr((mensagem, contexto, fatos))
        assert CPF_A not in dados_enviados and CPF_B not in dados_enviados
        assert "R$ 1.000,00" in repr(fatos) and "R$ 4.000,00" not in repr(fatos)
        return "Seu limite atual é R$ 1.000,00."

    consulta_a = processar_turno(
        mensagem="Consultar limite", contexto=assunto["contexto"], banco=banco,
        redator_integral=redigir_primeira,
    )

    def redigir_segunda(mensagem, contexto, fatos):
        dados_enviados = repr((mensagem, contexto, fatos))
        for dado in (CPF_A, CPF_B, NASCIMENTO_A, NASCIMENTO_B, "girassol", "R$ 1.000,00"):
            assert dado not in dados_enviados
        assert "R$ 4.000,00" in repr(fatos)
        return "Seu limite atual é R$ 4.000,00."

    consulta_b = processar_turno(
        mensagem="Consultar limite", contexto=segunda, banco=banco,
        redator_integral=redigir_segunda,
    )
    assert consulta_a["origem_resposta"] == consulta_b["origem_resposta"] == "ia_local_e_regras"
    assert "girassol" not in repr(consulta_b["contexto"]["historico_ia"])
    assert banco.consultas == [CPF_A, CPF_B]


@pytest.mark.parametrize("redacao", [
    "Consultei os dados de outro cliente no cadastro.",
    "O CPF do cliente é 123.456.789-01.",
])
def test_redacao_de_dados_de_terceiros_e_bloqueada_sem_consultar_a_base(redacao):
    banco = BancoFicticio()
    tentativa = processar_turno(
        mensagem="Quero conferir os dados de outro cliente.",
        contexto={"cpf": CPF_A, "etapa": Etapa.ASSUNTO},
        banco=banco, classificador=ferramenta_inesperada, cotar=ferramenta_inesperada,
        redator_integral=lambda *_: redacao,
    )

    assert tentativa["origem_resposta"] == "contingencia"
    assert "dados de outros clientes são privados" in tentativa["resposta"].casefold()
    assert redacao not in repr(tentativa["contexto"]["historico_ia"])
    assert tentativa["contexto"]["cpf"] == CPF_A
    assert banco.consultas == []


def test_oferta_gerada_de_roteiro_fora_do_escopo_e_rejeitada():
    banco = BancoFicticio()
    tentativa = processar_turno(
        mensagem="Você pode montar um roteiro de trilhas para este sábado?",
        banco=banco, classificador=ferramenta_inesperada, cotar=ferramenta_inesperada,
        interprete=lambda *_: "fora_escopo",
        redator_integral=lambda *_: "O Banco Ágil atende dúvidas bancárias. Posso sugerir trilhas para sábado.",
    )

    assert tentativa["origem_resposta"] == "contingencia"
    assert "crédito e câmbio" in tentativa["resposta"]
    assert "sugerir trilhas" not in tentativa["resposta"]
    assert banco.consultas == []


def test_redacao_que_finge_manter_atendimento_aberto_e_rejeitada():
    banco = BancoFicticio()
    encerrado = processar_turno(
        mensagem="Pode fechar o chat?", fase=Fase.CREDITO,
        contexto={"cpf": CPF_A, "etapa": Etapa.VALOR},
        banco=banco, classificador=ferramenta_inesperada, cotar=ferramenta_inesperada,
        interprete=ferramenta_inesperada,
        redator_integral=lambda *_: "Seu atendimento continua aberto. Em que posso ajudar?",
    )

    assert encerrado["origem_resposta"] == "contingencia"
    assert encerrado["fase"] == Fase.ENCERRADO
    assert encerrado["contexto"] == {"etapa": Etapa.ENCERRADO}
    assert "Atendimento encerrado" in encerrado["resposta"] and "?" not in encerrado["resposta"]
    assert banco.consultas == []


def test_despedida_oculta_instrucao_de_redacao():
    turno = processar_turno(
        mensagem="Por hoje é só, obrigado.", fase=Fase.CREDITO,
        contexto={"cpf": CPF_A, "etapa": Etapa.VALOR},
        classificador=ferramenta_inesperada, cotar=ferramenta_inesperada,
        redator_integral=lambda *_: "Atendimento encerrado pelo fluxo. Despeça-se e não solicite novas informações.",
    )
    assert turno["fase"] == Fase.ENCERRADO
    assert turno["origem_resposta"] == "contingencia"
    assert turno["resposta"] == "Atendimento encerrado. Até logo!"


def test_lembranca_usa_so_historico_da_sessao_sem_classificar_servico():
    historico = (("Pretendo visitar a Argentina.", "Posso explicar câmbio se precisar."),)
    sessao = {"etapa": Etapa.CPF, "historico_ia": historico}
    banco = BancoFicticio()
    mensagem = "Qual destino comentei antes?"
    recuperado = processar_turno(
        mensagem=mensagem, contexto=sessao, banco=banco,
        interprete=ferramenta_inesperada, cotar=ferramenta_inesperada,
        redator_integral=lambda _mensagem, contexto, _fatos: (
            "Você mencionou a Argentina." if contexto.historico == historico else "Resposta incorreta."
        ),
    )
    novo = processar_turno(
        mensagem=mensagem, banco=banco,
        interprete=ferramenta_inesperada, cotar=ferramenta_inesperada,
        redator_integral=ferramenta_inesperada,
    )
    assert recuperado["resposta"] == "Você mencionou a Argentina."
    assert "Pode me lembrar?" in novo["resposta"]
    assert "Argentina" not in novo["resposta"]
    assert banco.consultas == []


def test_data_impossivel_e_explicada_sem_chamar_ia_ou_autenticar():
    class SemAutenticacao:
        autenticar = ferramenta_inesperada

    sessao = {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF_A}
    turno = processar_turno(
        mensagem="31/02/1990", contexto=sessao, banco=SemAutenticacao(),
        redator_integral=ferramenta_inesperada,
    )
    assert turno["origem_resposta"] == "regras"
    assert "não é válida" in turno["resposta"] and "DD/MM/AAAA" in turno["resposta"]
    assert turno["contexto"]["etapa"] == Etapa.NASCIMENTO
    assert "cpf" not in turno["contexto"]


def test_identificacao_orienta_o_campo_correto_sem_expor_credenciais():
    verificacoes = []

    class BancoObservado(BancoFicticio):
        def autenticar(self, cpf, nascimento):
            verificacoes.append((cpf, nascimento))
            return super().autenticar(cpf, nascimento)

    banco = BancoObservado()
    turno = {"contexto": None}
    entradas = (
        ("Quero me identificar", Etapa.CPF, "CPF"),
        ("20/05/1990", Etapa.CPF, "primeiro o CPF"),
        ("CPF: 012.345", Etapa.CPF, "11 dígitos"),
        ("Meu CPF fictício é: 012.345.678-99", Etapa.NASCIMENTO, "data de nascimento"),
        ("012.345.678-99", Etapa.NASCIMENTO, "Agora só preciso da data de nascimento"),
        ("Meu CPF é 123.456.789-01", Etapa.NASCIMENTO, "Quero corrigir meu CPF"),
        ("31/02/1990", Etapa.NASCIMENTO, "Confira o dia, o mês e o ano"),
        ("Minha data de nascimento é: 20 / 05 / 1990", Etapa.ASSUNTO, "Dados confirmados"),
    )
    for mensagem, etapa, orientacao in entradas:
        turno = processar_turno(
            mensagem=mensagem,
            contexto=turno["contexto"],
            banco=banco,
            redator_integral=ferramenta_inesperada,
        )
        assert turno["origem_resposta"] == "regras"
        assert turno["contexto"]["etapa"] == etapa
        assert orientacao in turno["resposta"]
        assert CPF_A not in turno["resposta"] and CPF_B not in turno["resposta"]
        assert "falhas" not in turno["contexto"]
        assert bool(verificacoes) == (etapa == Etapa.ASSUNTO)

    assert turno["contexto"]["cpf"] == CPF_A
    assert verificacoes == [(CPF_A, NASCIMENTO_A)]
    assert banco.consultas == []


@pytest.mark.parametrize(("complemento", "origem"), [
    ("Se precisar, posso ajudar com outro serviço.", "ia_local_e_regras"),
    ("Seu atendimento foi encerrado.", "contingencia"),
])
def test_cotacao_suprime_encerramento_global_e_preserva_a_sessao(complemento, origem):
    banco = BancoFicticio()
    chamadas = []

    def cotar(moeda):
        chamadas.append(moeda)
        return Cotacao("EUR/BRL", Decimal("6.1357"), "01/12/2026 10:15:00")

    cotacao = processar_turno(
        mensagem="Euro", fase=Fase.CAMBIO, contexto={"cpf": CPF_A, "etapa": Etapa.MOEDA},
        banco=banco, classificador=ferramenta_inesperada, cotar=cotar,
        redator_integral=lambda *_: (
            "Cotação de EUR/BRL: R$ 6,1357 por unidade. Fonte: AwesomeAPI. "
            f"Atualização: 01/12/2026 10:15:00. {complemento}"
        ),
    )

    assert chamadas == ["EUR"]
    assert cotacao["origem_resposta"] == origem
    assert "R$ 6,1357" in cotacao["resposta"]
    assert "atendimento foi encerrado" not in cotacao["resposta"].casefold()
    assert cotacao["fase"] == Fase.TRIAGEM
    assert cotacao["contexto"]["etapa"] == Etapa.ASSUNTO
    assert cotacao["contexto"]["cpf"] == CPF_A
    assert banco.consultas == []
    consulta = processar_turno(mensagem="Consultar limite", contexto=cotacao["contexto"], banco=banco)
    assert "R$ 1.000,00" in consulta["resposta"]
    assert banco.consultas == [CPF_A]
