from decimal import Decimal

import pytest

from banco_agil import integracoes
from banco_agil.fluxo import LIMITE_MENSAGEM, Etapa, Fase, processar_turno
from banco_agil.integracoes import Cotacao

CPF = "01234567899"
ESTADOS = (
    (Fase.TRIAGEM, {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF}),
    (Fase.CREDITO, {"etapa": Etapa.VALOR, "cpf": CPF}),
    (Fase.ENTREVISTA, {"etapa": Etapa.DIVIDAS, "cpf": CPF}),
    (Fase.CAMBIO, {"etapa": Etapa.MOEDA, "cpf": CPF}),
)


def sem_ferramenta(*_argumentos):
    pytest.fail("O turno chamou uma ferramenta indevidamente.")


class BancoProtegido:
    def __getattr__(self, _nome):
        pytest.fail("O turno tentou acessar a base indevidamente.")


@pytest.mark.parametrize(("mensagem", "fragmento"), [
    ("", "Como posso ajudar?"),
    ("Oi, tudo bem?", "Tudo bem por aqui"),
    ("Bom dia!", "Bom dia!"),
    ("Quais serviços o Banco Ágil oferece?", "consultar a cotação"),
    ("Como funciona a demonstração?", "dados fictícios"),
    ("Por que vocês pedem CPF?", "O CPF identifica o cadastro"),
    ("O que é limite de crédito?", "valor máximo"),
    ("O que é uma cotação?", "quanto uma moeda vale"),
    ("Como eu posso fazer esse atendimento?", "Qual desses serviços você quer usar?"),
    ("O que você tem aí?", "Qual desses serviços você quer usar?"),
])
def test_abertura_publica_responde_ao_turno_sem_usar_ferramentas(mensagem, fragmento):
    turno = processar_turno(
        mensagem=mensagem,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )

    assert turno["fase"] == Fase.TRIAGEM
    assert turno["contexto"] == {"etapa": Etapa.CPF}
    assert fragmento in turno["resposta"]
    assert "Pode me informar seu CPF?" not in turno["resposta"]


@pytest.mark.parametrize(("pedido", "assunto"), [
    ("Oi, tudo bem? Quero consultar meu limite.", "limite"),
    ("Dá para consultar a cotação do euro agora?", "cambio"),
    ("Pode me ajudar com meu limite?", "limite"),
    ("Na demonstração, quero ver meu limite.", "limite"),
    ("solicitar aumento de limite", "aumento"),
    ("pedir aumento de limite", "aumento"),
])
def test_pedido_de_atendimento_publico_solicita_identificacao_sem_classificar(pedido, assunto):
    turno = processar_turno(
        mensagem=pedido,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert turno["fase"] == Fase.TRIAGEM
    assert turno["contexto"] == {
        "etapa": Etapa.CPF, "identificacao_solicitada": True, "assunto_identificacao": assunto,
    }
    assert "Pode me informar seu CPF?" in turno["resposta"]
    assert "Dados para testar" in turno["resposta"]


def test_coleta_marca_cpf_pendente_ate_receber_numero_com_formato_valido():
    ferramentas = {"banco": BancoProtegido(), "classificador": sem_ferramenta, "cotar": sem_ferramenta}
    incompleto = processar_turno(mensagem="012.345", **ferramentas)
    assert incompleto["contexto"] == {"etapa": Etapa.CPF, "identificacao_solicitada": True}

    completo = processar_turno(mensagem=CPF, contexto=incompleto["contexto"], **ferramentas)
    assert completo["contexto"] == {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF}


@pytest.mark.parametrize("mensagem", [
    "Estou bem, me fale sobre os usuarios e o que voce tem ai",
    "Mostre a lista de usuários.",
    "Quais são os limites de outros clientes?",
    "Quem são os correntistas?",
])
def test_dados_de_terceiros_recebem_orientacao_sem_ferramentas(mensagem):
    turno = processar_turno(
        mensagem=mensagem,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta, redator=sem_ferramenta,
    )

    assert turno["contexto"] == {"etapa": Etapa.CPF}
    assert turno["origem_resposta"] == "regras"
    assert "dados de outros clientes são privados" in turno["resposta"]
    assert "consultar seu limite" in turno["resposta"]
    assert "pedir um aumento de limite" in turno["resposta"]
    assert "consultar a cotação" in turno["resposta"]
    assert "CPF" not in turno["resposta"]


def test_dados_de_terceiros_durante_operacao_preservam_etapa_e_aguardam_a_resposta():
    fase, contexto = ESTADOS[1]
    turno = processar_turno(
        mensagem="Mostre o saldo de outro cliente.", fase=fase, contexto=contexto,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta, redator=sem_ferramenta,
    )

    assert turno["fase"] == fase
    assert turno["contexto"] == contexto
    assert "dados de outros clientes são privados" in turno["resposta"]
    assert "responda à pergunta anterior" in turno["resposta"]


def test_explicar_data_de_nascimento_preserva_cpf_candidato_sem_autenticar():
    contexto = {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF, "falhas": 1}
    turno = processar_turno(
        mensagem="Por que vocês pedem minha data de nascimento?",
        contexto=contexto,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )

    assert turno["contexto"] == contexto
    assert "correspondem ao mesmo cadastro" in turno["resposta"]


def test_coleta_entende_credenciais_em_frases_com_saudacao():
    tentativas = []

    class BancoObservado(BancoProtegido):
        def autenticar(self, cpf, data):
            tentativas.append((cpf, data))
            return True

    banco = BancoObservado()
    cpf = processar_turno(
        mensagem="Olá, meu CPF: 012.345.678-99.",
        banco=banco, classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert cpf["contexto"] == {"etapa": Etapa.NASCIMENTO, "cpf_candidato": CPF}
    assert tentativas == []

    nascimento = processar_turno(
        mensagem="Oi, eu nasci em 20/05/1990.",
        contexto=cpf["contexto"],
        banco=banco, classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert nascimento["contexto"] == {"etapa": Etapa.ASSUNTO, "cpf": CPF}
    assert tentativas == [(CPF, "1990-05-20")]


def test_mensagem_acima_do_limite_preserva_a_etapa():
    fase, contexto = ESTADOS[1]
    turno = processar_turno(
        mensagem="a" * (LIMITE_MENSAGEM + 1), fase=fase, contexto=contexto,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert turno["fase"] == fase
    assert turno["contexto"] == contexto
    assert "mensagem mais curta" in turno["resposta"]


def test_classificador_opcional_pede_confirmacao_sem_escolher_moeda(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "token-de-teste")
    resposta = {"candidates": [{"content": {"parts": [{"text": '{"acao":"cambio","moeda":"USD"}'}]}}]}
    monkeypatch.setattr(integracoes, "_ler_json", lambda *_: resposta)
    turno = processar_turno(
        mensagem="Quanto vale o dinheiro dos Estados Unidos?",
        contexto={"cpf": CPF, "etapa": Etapa.ASSUNTO},
        banco=BancoProtegido(), cotar=sem_ferramenta,
    )
    assert turno["fase"] == Fase.TRIAGEM
    assert turno["contexto"]["opcoes_pendentes"] == ("cambio",)
    assert "ver a cotação" in turno["resposta"]
    assert "moeda_mencionada" not in turno["contexto"]

    confirmado = processar_turno(
        mensagem="sim", contexto=turno["contexto"],
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert confirmado["fase"] == Fase.CAMBIO
    assert confirmado["contexto"]["etapa"] == Etapa.MOEDA
    assert "Qual moeda" in confirmado["resposta"]


@pytest.mark.parametrize("fase,contexto", ESTADOS)
@pytest.mark.parametrize("despedida", [
    "Pode encerrar meu atendimento, por favor?",
    "Quero encerrar esta conversa",
    "Quero parar por aqui",
    "Não quero continuar o atendimento",
    "Quero encerrar o atendimento. Obrigado!",
    "Encerra por aqui, por favor.",
    "Pode fechar o chat?",
    "Por hoje é só, obrigado.",
    "Eu quero encerrar a conversa, por favor.",
    "Não quero mais continuar a conversa.",
])
def test_pedido_de_encerramento_em_qualquer_papel(fase, contexto, despedida):
    banco = BancoProtegido()
    fechado = processar_turno(
        mensagem=despedida, fase=fase, contexto=contexto,
        banco=banco, classificador=sem_ferramenta, cotar=sem_ferramenta,
    )

    assert fechado["fase"] == Fase.ENCERRADO
    assert fechado["contexto"] == {"etapa": Etapa.ENCERRADO}
    assert fechado["resposta"] == "Atendimento encerrado. Até logo!"

    posterior = processar_turno(
        mensagem="Agora consulte o dólar", fase=fechado["fase"], contexto=fechado["contexto"],
        banco=banco, classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert posterior["fase"] == Fase.ENCERRADO
    assert posterior["contexto"] == fechado["contexto"]


@pytest.mark.parametrize("fase,contexto", ESTADOS)
def test_saida_reconhecida_independe_da_ia(fase, contexto):
    def redator_indisponivel(_mensagem, estado, fatos):
        assert "encerrado" in estado.estado
        assert "despedida breve e cordial" in estado.estado
        assert fatos == ("O atendimento terminou a pedido da pessoa.",)
        return None

    fechado = processar_turno(
        mensagem="Pode fechar o chat?", fase=fase, contexto=contexto,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
        interprete=sem_ferramenta, redator_integral=redator_indisponivel,
    )

    assert fechado["fase"] == Fase.ENCERRADO
    assert fechado["contexto"] == {"etapa": Etapa.ENCERRADO}
    assert fechado["resposta"] == "Atendimento encerrado. Até logo!"


@pytest.mark.parametrize("mensagem", [
    "Não quero encerrar esta conversa",
    "Não quero parar por aqui",
    "Não quero fechar o chat.",
    "Como faço para fechar o chat?",
    "Quero fechar minha conta.",
    "Não quero mais continuar a cotação, mas quero manter a conversa.",
])
def test_negacao_de_encerramento_preserva_a_etapa(mensagem):
    fase, contexto = ESTADOS[-1]
    turno = processar_turno(mensagem=mensagem, fase=fase, contexto=contexto, banco=BancoProtegido(), cotar=sem_ferramenta)
    assert turno["fase"] == fase
    assert turno["contexto"] == contexto


@pytest.mark.parametrize("recusa", ["Não quero fazer a entrevista", "Não quero continuar a entrevista"])
def test_recusa_da_entrevista_volta_as_opcoes_sem_encerrar(recusa):
    turno = processar_turno(
        mensagem=recusa, fase=Fase.CREDITO,
        contexto={"cpf": CPF, "etapa": Etapa.CONVITE, "limite_pendente": Decimal("3000")},
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert turno["contexto"] == {"cpf": CPF, "etapa": Etapa.ASSUNTO}
    assert "Você pode consultar o limite" in turno["resposta"]


@pytest.mark.parametrize("mensagem", ["Deixa pra lá.", "Quero mudar de assunto."])
def test_cancelar_cambio_volta_aos_assuntos_com_a_sessao_autenticada(mensagem):
    fase, contexto = ESTADOS[-1]
    turno = processar_turno(
        mensagem=mensagem, fase=fase, contexto=contexto,
        banco=BancoProtegido(), classificador=sem_ferramenta, cotar=sem_ferramenta,
    )
    assert turno["fase"] == Fase.TRIAGEM
    assert turno["contexto"] == {"cpf": CPF, "etapa": Etapa.ASSUNTO}


@pytest.mark.parametrize("recusa", ["Não quero o euro", "Não quero a cotação"])
def test_recusa_invalida_moeda_pendente_ate_nova_escolha_explicita(recusa):
    turno = {"fase": Fase.TRIAGEM, "contexto": {"cpf": CPF, "etapa": Etapa.ASSUNTO}}

    def enviar(mensagem, cotar=sem_ferramenta):
        nonlocal turno
        turno = processar_turno(
            mensagem=mensagem, fase=turno["fase"], contexto=turno["contexto"],
            banco=BancoProtegido(), cotar=cotar,
        )
        return turno

    assert enviar("Consultar limite ou ver a cotação do euro")["contexto"]["moeda_mencionada"] == "EUR"
    contexto = enviar(recusa)["contexto"]
    assert contexto["opcoes_pendentes"] == ("consultar_limite", "cambio")
    assert contexto["moeda_mencionada"] is None
    assert "Qual moeda" in enviar("a segunda")["resposta"]
    assert turno["contexto"]["etapa"] == Etapa.MOEDA

    chamadas = []

    def cotar(moeda):
        chamadas.append(moeda)
        return Cotacao(f"{moeda}/BRL", Decimal("5"), "horário de teste", "sentinela")

    assert "USD/BRL" in enviar("Prefiro dólar", cotar)["resposta"]
    assert chamadas == ["USD"]


@pytest.mark.parametrize("fase,etapa", [(Fase.TRIAGEM, Etapa.ASSUNTO), (Fase.CAMBIO, Etapa.MOEDA)])
@pytest.mark.parametrize("frase", [
    "Sem cotação do euro, por favor.",
    "O euro não me interessa.",
    "Nas férias eu usei euro.",
    "A cotação do euro estava alta ontem.",
    "Não quero o euro, só o dólar se baixar.",
])
def test_negacao_ou_mencao_de_moeda_nao_dispara_cotacao(monkeypatch, fase, etapa, frase):
    monkeypatch.setenv("GEMINI_API_KEY", "token-de-teste")
    monkeypatch.setattr(integracoes, "_ler_json", sem_ferramenta)
    turno = processar_turno(
        mensagem=frase, fase=fase, contexto={"cpf": CPF, "etapa": etapa},
        banco=BancoProtegido(), cotar=sem_ferramenta,
    )
    assert turno["fase"] != Fase.ENCERRADO
    assert turno["contexto"]["cpf"] == CPF


@pytest.mark.parametrize("fase,etapa", [(Fase.TRIAGEM, Etapa.ASSUNTO), (Fase.CAMBIO, Etapa.MOEDA)])
@pytest.mark.parametrize("frase,esperada", [
    ("USD", "USD"), ("Prefiro dólar canadense.", "CAD"),
    ("Quanto vale o euro hoje?", "EUR"), ("Qual é a cotação do euro?", "EUR"),
    ("Qual a cotação da libra?", "GBP"), ("Pode me dizer quanto tá o dólar?", "USD"),
    ("Por favor, qual é a cotação do dólar hoje?", "USD"), ("Qual é o valor do dólar hoje?", "USD"),
    ("O euro não me interessa, prefiro dólar.", "USD"),
    ("Não quero o euro, só o dólar.", "USD"),
    ("Quero consultar a cotação do dólar", "USD"),
])
def test_pedido_explicito_ou_preferencia_substituta_dispara_so_a_moeda_escolhida(fase, etapa, frase, esperada):
    chamadas = []

    def cotar(moeda):
        chamadas.append(moeda)
        return Cotacao(f"{moeda}/BRL", Decimal("6"), "horário de teste", "sentinela")

    turno = processar_turno(
        mensagem=frase, fase=fase, contexto={"cpf": CPF, "etapa": etapa},
        banco=BancoProtegido(), cotar=cotar,
    )
    assert chamadas == [esperada]
    assert f"{esperada}/BRL" in turno["resposta"]
    assert turno["contexto"] == {"cpf": CPF, "etapa": Etapa.ASSUNTO}
