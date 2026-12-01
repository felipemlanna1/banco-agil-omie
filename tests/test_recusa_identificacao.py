from decimal import Decimal

import pytest

from banco_agil.fluxo import Etapa, Fase, processar_turno
from banco_agil.integracoes import Cotacao, identificar_intencao
from banco_agil.linguagem import texto_simples


CPF_FICTICIO = "01234567899"


def ferramenta_inesperada(*_argumentos):
    pytest.fail("A triagem tentou executar uma operação sem autorização.")


class BancoProtegido:
    def __getattr__(self, _nome):
        ferramenta_inesperada()


@pytest.fixture(autouse=True)
def desligar_integracoes_externas(monkeypatch):
    monkeypatch.delenv("BANCO_AGIL_MODELO_LOCAL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def enviar(mensagem, turno=None, **opcoes):
    proximo_turno = {"fase": turno["fase"], "contexto": turno["contexto"]} if turno else {}
    ferramentas = {
        "banco": BancoProtegido(),
        "classificador": ferramenta_inesperada,
        "cotar": ferramenta_inesperada,
        **opcoes,
    }
    return processar_turno(mensagem=mensagem, **proximo_turno, **ferramentas)


@pytest.mark.parametrize("mensagem", [
    "Nao quero passar meu cpf",
    "Nao quero passar meu cpf tem outro jeito?",
])
def test_recusa_do_print_respeita_a_escolha_e_oferece_ajuda_geral(mensagem):
    pedido = enviar("câmbio")
    assert pedido["contexto"]["identificacao_solicitada"]
    recusado = enviar(mensagem, pedido)

    resposta = texto_simples(recusado["resposta"])
    assert recusado["fase"] == Fase.TRIAGEM
    assert recusado["origem_resposta"] == "regras"
    assert recusado["contexto"]["etapa"] == Etapa.CPF
    assert recusado["contexto"]["identificacao_recusada"]
    assert not recusado["contexto"].get("identificacao_solicitada")
    assert "cpf" not in recusado["contexto"]
    assert "respeito sua escolha" in resposta
    assert "cpf e data de nascimento ficticios" in resposta
    assert "como funciona uma cotacao" in resposta
    assert "pode me informar seu cpf" not in resposta
    if "outro jeito" in mensagem:
        assert "unico metodo de identificacao" in resposta


def test_explicacao_apos_recusa_permanece_no_assunto_sem_pedir_dados():
    pedido = enviar("câmbio")
    recusado = enviar("Nao quero passar meu cpf tem outro jeito?", pedido)
    explicado = enviar("Como funciona?", recusado)

    resposta = texto_simples(explicado["resposta"])
    assert "cotacao" in resposta and "moeda" in resposta
    assert "cpf" not in resposta and "cadastro" not in resposta
    assert explicado["resposta"] != recusado["resposta"]
    assert explicado["contexto"]["identificacao_recusada"]
    assert "cpf" not in explicado["contexto"]

    insistencia = enviar("Quero consultar a cotação do dólar sem CPF", explicado)
    assert insistencia["fase"] == Fase.TRIAGEM
    assert insistencia["contexto"]["identificacao_recusada"]
    assert not insistencia["contexto"].get("identificacao_solicitada")
    assert "Pode me informar seu CPF?" not in insistencia["resposta"]


def test_recusar_a_data_de_nascimento_descarta_o_cpf_e_preserva_tentativas():
    aguardando_data = {
        "fase": Fase.TRIAGEM,
        "contexto": {
            "etapa": Etapa.NASCIMENTO,
            "cpf_candidato": CPF_FICTICIO,
            "falhas": 2,
            "assunto_identificacao": "cambio",
        },
    }
    recusado = enviar("Não quero fornecer minha data de nascimento.", aguardando_data)

    assert recusado["contexto"]["identificacao_recusada"]
    assert recusado["contexto"]["etapa"] == Etapa.CPF
    assert recusado["contexto"]["falhas"] == 2
    assert "cpf_candidato" not in recusado["contexto"]
    assert CPF_FICTICIO not in recusado["resposta"]


@pytest.mark.parametrize(("mensagem", "evento"), [
    ("Nao quero passar meu cpf", "recusa"),
    ("Nao quero passar meu cpf tem outro jeito?", "alternativa"),
])
def test_modelo_recebe_so_evento_da_recusa_e_a_regra_permanece_fixa(mensagem, evento):
    eventos = []

    def acolher(categoria):
        eventos.append(categoria)
        return "Entendo sua escolha."

    pedido = enviar("câmbio")
    aguardando_data = enviar(CPF_FICTICIO, pedido)
    recusado = enviar(mensagem, aguardando_data, acolhedor=acolher)

    assert aguardando_data["contexto"]["cpf_candidato"] == CPF_FICTICIO
    assert eventos == [evento]
    assert recusado["origem_resposta"] == "ia_local_e_regras"
    assert recusado["resposta"].startswith("Entendo sua escolha.")
    assert "CPF e data de nascimento fictícios" in recusado["resposta"]
    assert "cpf_candidato" not in recusado["contexto"]
    assert CPF_FICTICIO not in recusado["resposta"]


def test_recusa_preserva_regra_quando_modelo_exibe_informacao_bancaria():
    pedido = enviar("câmbio")
    sugestao_insegura = "Entendo sua escolha. A cotação é R$ 5,00 sem autenticação."
    recusado = enviar(
        "Nao quero passar meu cpf tem outro jeito?", pedido, acolhedor=lambda evento: sugestao_insegura,
    )

    assert recusado["origem_resposta"] == "regras"
    assert sugestao_insegura not in recusado["resposta"]
    assert "CPF e data de nascimento fictícios" in recusado["resposta"]


def test_usuario_pode_retomar_identificacao_por_iniciativa_propria():
    tentativas = []
    moedas = []

    class BancoObservado(BancoProtegido):
        def autenticar(self, cpf, data):
            tentativas.append((cpf, data))
            return True

    def cotar(moeda):
        moedas.append(moeda)
        return Cotacao(f"{moeda}/BRL", Decimal("5.00"), "hora de teste")

    banco = BancoObservado()
    pedido = enviar("câmbio", banco=banco)
    recusado = enviar("Nao quero passar meu cpf", pedido, banco=banco)
    retomado = enviar("Quero me identificar", recusado, banco=banco)
    assert retomado["contexto"]["identificacao_solicitada"]
    assert not retomado["contexto"].get("identificacao_recusada")
    cpf = enviar(CPF_FICTICIO, retomado, banco=banco)
    assert not tentativas
    autenticado = enviar("20/05/1990", cpf, banco=banco)
    assert tentativas == [(CPF_FICTICIO, "1990-05-20")]
    assert autenticado["contexto"]["etapa"] == Etapa.ASSUNTO
    assert not moedas
    cotacao = enviar(
        "Qual é a cotação do dólar?", autenticado, banco=banco, classificador=identificar_intencao, cotar=cotar,
    )
    assert "USD/BRL" in cotacao["resposta"]
    assert moedas == ["USD"]
