import csv
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest

from banco_agil import negocio
from banco_agil.dados import preparar_dados
from banco_agil.fluxo import Etapa, Fase, ResultadoTurno, processar_turno
from banco_agil.integracoes import CotacaoIndisponivel, identificar_intencao
from banco_agil.negocio import BancoCsv


CPF_DEMO = "01234567899"
NASCIMENTO_DEMO = "20/05/1990"
EXEMPLOS = Path(__file__).resolve().parents[1] / "dados_exemplo"


@dataclass(frozen=True)
class IntencaoDeTeste:
    acao: str
    moeda: str | None = None


@dataclass(frozen=True)
class CotacaoDeTeste:
    par: str
    valor: Decimal = Decimal("5.1234")
    instante: str = "2026-11-30T13:15:00-03:00"
    fonte: str = "Fonte controlada pelo teste"


@pytest.fixture
def banco(tmp_path: Path) -> BancoCsv:
    preparar_dados(origem=EXEMPLOS, destino=tmp_path)
    return BancoCsv(tmp_path)


def classificar_exemplo(mensagem: str) -> IntencaoDeTeste:
    intencoes = {
        "consultar limite": IntencaoDeTeste("consultar_limite"),
        "aumentar limite": IntencaoDeTeste("solicitar_aumento"),
        "câmbio": IntencaoDeTeste("cambio"),
        "cotação do dólar": IntencaoDeTeste("cambio", "USD"),
    }
    return intencoes.get(mensagem, IntencaoDeTeste("desconhecida"))


def cotar_exemplo(moeda: str) -> CotacaoDeTeste:
    return CotacaoDeTeste(par=f"{moeda}/BRL")


def conversa(
    banco: BancoCsv, mensagens: list[str], *,
    classificador: Callable = classificar_exemplo, cotar: Callable = cotar_exemplo,
) -> list[ResultadoTurno]:
    turno = processar_turno(mensagem="", banco=banco)
    respostas = [turno]
    for mensagem in mensagens:
        turno = processar_turno(
            mensagem=mensagem, fase=turno["fase"], contexto=turno["contexto"],
            banco=banco, classificador=classificador, cotar=cotar,
        )
        respostas.append(turno)
    return respostas


def ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def test_triagem_so_usa_classificador_para_pedido_ambiguo_apos_identificar(banco: BancoCsv):
    recebidas = []

    def registrar(mensagem: str) -> IntencaoDeTeste:
        recebidas.append(mensagem)
        return classificar_exemplo(mensagem)

    turnos = conversa(
        banco, ["aumentar limite", "cotação do dólar", CPF_DEMO, NASCIMENTO_DEMO, "consultar limite", "Preciso de uma informação"],
        classificador=registrar,
    )
    assert "Como posso ajudar?" in turnos[0]["resposta"]
    assert "CPF" not in turnos[0]["resposta"]
    assert "Pode me informar seu CPF?" in turnos[1]["resposta"]
    assert "nascimento" in turnos[3]["resposta"]
    assert "Dados confirmados" in turnos[4]["resposta"]
    assert turnos[4]["contexto"]["cpf"] == CPF_DEMO
    assert "R$ 1.000,00" in turnos[5]["resposta"]
    assert recebidas == ["Preciso de uma informação"]


def test_terceira_tentativa_do_par_invalido_encerra_a_sessao(banco: BancoCsv):
    turnos = conversa(banco, [CPF_DEMO, "31/02/1990", "01/01/1990", CPF_DEMO, "01/01/1990", CPF_DEMO, "01/01/1990", "câmbio"])
    assert "Essa data de nascimento não é válida" in turnos[2]["resposta"]
    assert "2 tentativas" in turnos[3]["resposta"]
    assert "1 tentativa" in turnos[5]["resposta"]
    assert turnos[7]["fase"] == Fase.ENCERRADO
    assert "três tentativas" in turnos[7]["resposta"]
    assert turnos[-1]["contexto"] == {"etapa": Etapa.ENCERRADO}
    nova_sessao = conversa(banco, [CPF_DEMO, "01/01/1990"])[-1]
    assert "2 tentativas" in nova_sessao["resposta"]


def test_entrevista_persiste_score_e_nova_analise_preserva_recusa(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, [
        CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "sim", "6000",
        "formal", "2000", "1", "não", "sim", "consultar limite",
    ])
    assert "rejeitado" in turnos[4]["resposta"]
    assert "renda mensal" in turnos[5]["resposta"]
    assert "tipo de emprego" in turnos[6]["resposta"]
    assert "despesas fixas" in turnos[7]["resposta"]
    assert "dependentes" in turnos[8]["resposta"]
    assert "dívidas ativas" in turnos[9]["resposta"]
    assert "570" in turnos[10]["resposta"]
    assert "reanalisar" in turnos[10]["resposta"]
    assert "aprovado" in turnos[11]["resposta"]
    assert "R$ 3.000,00" in turnos[12]["resposta"]
    pedidos = ler_csv(tmp_path / "solicitacoes_aumento_limite.csv")
    assert [pedido["status_pedido"] for pedido in pedidos] == ["rejeitado", "aprovado"]
    assert all(pedido["cpf_cliente"] == CPF_DEMO for pedido in pedidos)
    clientes = ler_csv(tmp_path / "clientes.csv")
    assert next(cliente["score"] for cliente in clientes if cliente["cpf"] == CPF_DEMO) == "570"


def test_entrevista_valida_cada_campo_sem_modelo_repetir_pergunta(banco: BancoCsv, tmp_path: Path):
    turno = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000"])[-1]
    clientes = tmp_path / "clientes.csv"
    pedidos = tmp_path / "solicitacoes_aumento_limite.csv"
    clientes_antes, pedidos_antes = clientes.read_bytes(), pedidos.read_bytes()

    def nao_redigir(*_argumentos):
        pytest.fail("O modelo não pode mudar a próxima pergunta da entrevista.")

    def enviar(mensagem: str, etapa_esperada: Etapa, trecho: str):
        nonlocal turno
        turno = processar_turno(
            mensagem=mensagem,
            fase=turno["fase"],
            contexto=turno["contexto"],
            banco=banco,
            redator_integral=nao_redigir,
        )
        assert turno["contexto"]["etapa"] == etapa_esperada
        assert turno["origem_resposta"] == "regras"
        assert trecho in turno["resposta"]

    enviar("sim", Etapa.RENDA, "renda mensal")
    enviar("Entre 4 e 5 mil", Etapa.RENDA, "um único valor")
    assert "renda" not in turno["contexto"]
    enviar("Minha renda mensal é de R$ 5.500,00", Etapa.EMPREGO, "tipo de emprego")
    assert turno["contexto"]["renda"] == Decimal("5500.00")
    enviar("Sou analista", Etapa.EMPREGO, "vínculo de trabalho")
    assert "emprego" not in turno["contexto"]
    enviar("Atualmente, sou funcionária CLT.", Etapa.DESPESAS, "despesas fixas")
    assert turno["contexto"]["emprego"] == "formal"
    enviar("R$ 1.800,123", Etapa.DESPESAS, "só o total")
    enviar("Minhas despesas fixas mensais são de 1,8 mil reais", Etapa.DEPENDENTES, "dependentes")
    assert turno["contexto"]["despesas"] == Decimal("1800.00")
    enviar("1,5", Etapa.DEPENDENTES, "quantidade inteira")
    enviar("Tenho quatro dependentes", Etapa.DIVIDAS, "dívidas ativas")
    assert turno["contexto"]["dependentes"] == 4
    enviar("talvez", Etapa.DIVIDAS, "dívidas ativas")
    assert clientes.read_bytes() == clientes_antes
    assert pedidos.read_bytes() == pedidos_antes

    enviar("Estou sem dívidas", Etapa.REANALISE, "Seu score foi atualizado para 522")
    assert ler_csv(clientes)[0]["score"] == "522"
    assert pedidos.read_bytes() == pedidos_antes
    historico = turno["contexto"]["historico_ia"]
    assert not any("5.500" in entrada or "funcionária" in entrada for entrada, _ in historico)


def test_solicita_nova_confirmacao_se_score_mudar_entre_entrevista_e_reanalise(banco: BancoCsv, tmp_path: Path):
    entrevista = conversa(banco, [
        CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "sim", "6000", "formal", "2000", "1", "não",
    ])[-1]
    assert "570" in entrevista["resposta"]
    banco.atualizar_score(CPF_DEMO, 350)
    inicial = ler_csv(tmp_path / "solicitacoes_aumento_limite.csv")

    revisada = processar_turno(
        mensagem="sim", fase=entrevista["fase"], contexto=entrevista["contexto"], banco=banco,
    )
    assert revisada["contexto"]["etapa"] == Etapa.REANALISE
    assert "score mudou para 350" in revisada["resposta"]
    assert ler_csv(tmp_path / "solicitacoes_aumento_limite.csv") == inicial

    reanalise = processar_turno(
        mensagem="sim", fase=revisada["fase"], contexto=revisada["contexto"], banco=banco,
    )
    assert "rejeitado" in reanalise["resposta"]
    assert [pedido["status_pedido"] for pedido in ler_csv(tmp_path / "solicitacoes_aumento_limite.csv")] == [
        "rejeitado", "rejeitado",
    ]


def test_recusar_entrevista_preserva_score_e_oferece_novo_assunto(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "não", "consultar limite"])
    assert turnos[5]["contexto"]["etapa"] == Etapa.ASSUNTO
    assert "R$ 1.000,00" in turnos[-1]["resposta"]
    assert len(ler_csv(tmp_path / "solicitacoes_aumento_limite.csv")) == 1
    assert ler_csv(tmp_path / "clientes.csv")[0]["score"] == "350"


def test_pedido_de_aumento_preserva_valor_ate_confirmacao(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "Gostaria de saber qual o meu score hoje"])
    assert "não posso consultar seu score" in turnos[-1]["resposta"]
    solicitacao = processar_turno(
        mensagem="Quero pedir um possível aumento do meu limite",
        contexto=turnos[-1]["contexto"],
        banco=banco,
        interprete=lambda *_: "explicar_aumento",
    )
    assert solicitacao["contexto"]["etapa"] == Etapa.VALOR
    assert "Qual limite total" in solicitacao["resposta"]

    valor_informado = processar_turno(
        mensagem="Quero um aumento para 5000",
        fase=solicitacao["fase"],
        contexto=solicitacao["contexto"],
        banco=banco,
    )
    pedidos = tmp_path / "solicitacoes_aumento_limite.csv"
    assert valor_informado["contexto"]["etapa"] == Etapa.CONFIRMAR_VALOR
    assert valor_informado["contexto"]["limite_pendente"] == Decimal("5000")
    assert "R$ 5.000,00" in valor_informado["resposta"]
    assert ler_csv(pedidos) == []

    confirmado = processar_turno(
        mensagem="Sim quero pedir um aumento",
        fase=valor_informado["fase"],
        contexto=valor_informado["contexto"],
        banco=banco,
    )
    assert confirmado["contexto"]["etapa"] == Etapa.CONVITE
    assert "R$ 5.000,00" in confirmado["resposta"] and "rejeitado" in confirmado["resposta"]
    valores_registrados = [Decimal(pedido["novo_limite_solicitado"]) for pedido in ler_csv(pedidos)]
    assert valores_registrados == [Decimal("5000")]


def test_cancelar_ou_corrigir_o_valor_nao_registra_pedido(banco: BancoCsv, tmp_path: Path):
    aguardando = conversa(
        banco, [CPF_DEMO, NASCIMENTO_DEMO, "Gostaria de aumentar meu limite para R$ 3.500,00"]
    )[-1]
    assert aguardando["contexto"]["etapa"] == Etapa.CONFIRMAR_VALOR

    ambigua = processar_turno(
        mensagem="Sim, mas ainda estou pensando",
        fase=aguardando["fase"], contexto=aguardando["contexto"], banco=banco,
    )
    assert ambigua["contexto"] == aguardando["contexto"]
    corrigida = processar_turno(
        mensagem="Quero um aumento para 5000",
        fase=aguardando["fase"], contexto=aguardando["contexto"], banco=banco,
    )
    assert corrigida["contexto"]["etapa"] == Etapa.CONFIRMAR_VALOR
    assert corrigida["contexto"]["limite_pendente"] == Decimal("5000")
    cancelada = processar_turno(
        mensagem="Não",
        fase=corrigida["fase"], contexto=corrigida["contexto"], banco=banco,
    )
    assert cancelada["contexto"]["etapa"] == Etapa.ASSUNTO
    assert "limite_pendente" not in cancelada["contexto"]
    assert ler_csv(tmp_path / "solicitacoes_aumento_limite.csv") == []


def test_pedido_distingue_explicacao_de_valor_invalido(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, [
        CPF_DEMO, NASCIMENTO_DEMO, "Como funciona um aumento de limite?",
        "Quero aumentar meu limite para R$ 5.00,00",
    ])
    assert turnos[-2]["contexto"]["etapa"] == Etapa.ASSUNTO
    assert "O banco avalia" in turnos[-2]["resposta"]
    assert turnos[-1]["contexto"]["etapa"] == Etapa.VALOR
    assert "valor válido em reais" in turnos[-1]["resposta"]
    assert "limite_pendente" not in turnos[-1]["contexto"]
    assert ler_csv(tmp_path / "solicitacoes_aumento_limite.csv") == []


def test_pedido_sem_identificacao_nao_carrega_autorizacao_para_depois(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, ["Quero um aumento para 5000", CPF_DEMO, NASCIMENTO_DEMO, "Sim"])
    assert turnos[1]["contexto"]["etapa"] == Etapa.CPF
    assert turnos[1]["contexto"]["assunto_identificacao"] == "aumento"
    assert "CPF" in turnos[1]["resposta"]
    assert all("limite_pendente" not in turno["contexto"] for turno in turnos)
    assert turnos[-1]["contexto"]["etapa"] == Etapa.ASSUNTO
    assert ler_csv(tmp_path / "solicitacoes_aumento_limite.csv") == []


@pytest.mark.parametrize(("resposta", "score"), [("sim", "370"), ("tenho", "370"), ("não", "570"), ("não tenho", "570")])
def test_dividas_exigem_resposta_explicita_antes_de_atualizar_score(
    banco: BancoCsv, tmp_path: Path, resposta: str, score: str,
):
    turnos = conversa(banco, [
        CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "quero",
        "6000", "formal", "2000", "1",
    ])
    assert "renda mensal" in turnos[5]["resposta"]
    turno = turnos[-1]
    assert turno["contexto"]["etapa"] == Etapa.DIVIDAS
    contexto_da_pergunta = turno["contexto"].copy()
    clientes = tmp_path / "clientes.csv"
    pedidos = tmp_path / "solicitacoes_aumento_limite.csv"
    clientes_antes, pedidos_antes = clientes.read_bytes(), pedidos.read_bytes()

    for ambigua in ("quero", "aceito", "sim, quero", "não quero", "sim, não tenho", "não, tenho"):
        turno = processar_turno(mensagem=ambigua, fase=turno["fase"], contexto=turno["contexto"], banco=banco)
        assert turno["fase"] == Fase.ENTREVISTA
        assert turno["contexto"] == contexto_da_pergunta
        assert "Você tem dívidas ativas? Responda sim ou não." in turno["resposta"]
        assert clientes.read_bytes() == clientes_antes
        assert pedidos.read_bytes() == pedidos_antes

    reanalise = processar_turno(mensagem=resposta, fase=turno["fase"], contexto=turno["contexto"], banco=banco)
    assert reanalise["fase"] == Fase.CREDITO
    assert reanalise["contexto"]["etapa"] == Etapa.REANALISE
    assert f"atualizado para {score}" in reanalise["resposta"]
    assert ler_csv(clientes)[0]["score"] == score
    assert pedidos.read_bytes() == pedidos_antes


def test_cotacao_controla_falha_e_conclui_so_a_consulta(banco: BancoCsv):
    moedas = []

    def cotar(moeda: str) -> CotacaoDeTeste:
        moedas.append(moeda)
        if moeda == "USD":
            raise CotacaoIndisponivel("API temporariamente indisponível")
        return cotar_exemplo(moeda)

    turnos = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "cotação do dólar", "EUR"], cotar=cotar)
    assert "indisponível" in turnos[3]["resposta"]
    assert turnos[3]["fase"] == Fase.CAMBIO
    assert moedas == ["USD", "EUR"]
    assert "EUR/BRL" in turnos[-1]["resposta"]
    assert "R$ 5,1234" in turnos[-1]["resposta"]
    assert turnos[-1]["fase"] == Fase.TRIAGEM
    assert turnos[-1]["contexto"] == {"cpf": CPF_DEMO, "etapa": Etapa.ASSUNTO}


def test_saida_global_pode_encerrar_mensagem_antes_de_gravacao(banco: BancoCsv, tmp_path: Path):
    turnos = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "Pode encerrar!", "3000"])
    assert turnos[4]["fase"] == Fase.ENCERRADO
    assert turnos[-1]["contexto"] == {"etapa": Etapa.ENCERRADO}
    assert ler_csv(tmp_path / "solicitacoes_aumento_limite.csv") == []


@pytest.mark.parametrize("despedida", [
    "Por favor, gostaria de finalizar o atendimento.",
    "Quero sair agora!",
    "Vamos terminar por aqui.",
])
@pytest.mark.parametrize(("mensagens", "fase"), [
    ([CPF_DEMO], Fase.TRIAGEM),
    ([CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite"], Fase.CREDITO),
    ([CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "sim"], Fase.ENTREVISTA),
    ([CPF_DEMO, NASCIMENTO_DEMO, "câmbio"], Fase.CAMBIO),
])
def test_saida_alcanca_os_quatro_papeis_e_limpa_sessao(
    banco: BancoCsv, mensagens: list[str], fase: Fase, despedida: str,
):
    def nao_cotar(_moeda: str) -> CotacaoDeTeste:
        pytest.fail("Uma conversa encerrada não deve consultar a API.")

    turnos = conversa(banco, [*mensagens, despedida, "USD"], cotar=nao_cotar)

    assert turnos[-3]["fase"] == fase
    assert "Atendimento encerrado" in turnos[-2]["resposta"]
    assert "já terminou" in turnos[-1]["resposta"]
    assert turnos[-1]["fase"] == Fase.ENCERRADO
    assert turnos[-1]["contexto"] == {"etapa": Etapa.ENCERRADO}


@pytest.mark.parametrize("mensagem", [
    "Não quero sair agora.",
    "Quero sair do cheque especial agora.",
    "Vamos terminar a entrevista por aqui e consultar o limite?",
])
def test_saida_nao_interpreta_negacao_ou_outro_assunto_como_encerramento(banco: BancoCsv, mensagem: str):
    turnos = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, mensagem, "consultar limite"])

    assert turnos[-2]["fase"] == Fase.TRIAGEM
    assert "R$ 1.000,00" in turnos[-1]["resposta"]


def test_credito_recusa_consulta_quando_pedido_indica_outro_cpf(banco: BancoCsv):
    turnos = conversa(
        banco, [CPF_DEMO, NASCIMENTO_DEMO, "Consultar limite para 123.456.789-01"],
        classificador=identificar_intencao,
    )

    assert turnos[-1]["contexto"]["cpf"] == CPF_DEMO
    assert "dados de outros clientes são privados" in turnos[-1]["resposta"]
    assert "R$" not in turnos[-1]["resposta"]


def test_entrevista_sem_concluir_e_cambio_preservam_proprios_escopos(banco: BancoCsv, tmp_path: Path):
    def nao_cotar(_moeda: str) -> CotacaoDeTeste:
        pytest.fail("Nenhuma cotação foi autorizada no fluxo exercitado.")

    entrevista = conversa(
        banco, [CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "sim", "cotação do dólar"],
        cotar=nao_cotar,
    )[-1]
    assert entrevista["fase"] == Fase.ENTREVISTA
    assert "renda mensal" in entrevista["resposta"]
    assert ler_csv(tmp_path / "clientes.csv")[0]["score"] == "350"

    cambio = conversa(banco, [CPF_DEMO, NASCIMENTO_DEMO, "câmbio", "aumentar limite"], cotar=nao_cotar)[-1]
    assert cambio["fase"] == Fase.CAMBIO
    assert "Qual moeda" in cambio["resposta"]
    assert len(ler_csv(tmp_path / "solicitacoes_aumento_limite.csv")) == 1


def test_falha_na_leitura_de_clientes_nao_conta_como_tentativa(banco: BancoCsv, tmp_path: Path):
    turno = conversa(banco, [CPF_DEMO])[-1]
    arquivo = tmp_path / "clientes.csv"
    temporario = arquivo.rename(tmp_path / "clientes-indisponivel.csv")

    falhou = processar_turno(mensagem=NASCIMENTO_DEMO, fase=turno["fase"], contexto=turno["contexto"], banco=banco)

    assert "dados agora" in falhou["resposta"]
    assert falhou["contexto"] == turno["contexto"]
    temporario.rename(arquivo)
    retomou = processar_turno(mensagem=NASCIMENTO_DEMO, fase=falhou["fase"], contexto=falhou["contexto"], banco=banco)
    assert "Dados confirmados" in retomou["resposta"]


def test_falha_em_gravar_score_preserva_entrevista_e_permite_retomar(banco: BancoCsv, tmp_path: Path, monkeypatch):
    turno = conversa(banco, [
        CPF_DEMO, NASCIMENTO_DEMO, "aumentar limite", "3000", "sim", "6000", "formal", "2000", "1",
    ])[-1]

    def bloquear_substituicao(_temporario: Path, _arquivo: Path) -> None:
        raise OSError("Falha controlada de gravação")

    with monkeypatch.context() as m:
        m.setattr(negocio, "replace", bloquear_substituicao)
        falhou = processar_turno(mensagem="não", fase=turno["fase"], contexto=turno["contexto"], banco=banco)

    assert "dados agora" in falhou["resposta"]
    assert falhou["fase"] == Fase.ENTREVISTA
    assert falhou["contexto"]["etapa"] == Etapa.DIVIDAS
    assert ler_csv(tmp_path / "clientes.csv")[0]["score"] == "350"
    retomou = processar_turno(mensagem="não", fase=falhou["fase"], contexto=falhou["contexto"], banco=banco)
    assert retomou["fase"] == Fase.CREDITO
    assert "570" in retomou["resposta"]
    assert ler_csv(tmp_path / "clientes.csv")[0]["score"] == "570"
