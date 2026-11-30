import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from subprocess import run

import pytest

from banco_agil.bloqueio_base import bloqueio_base
from banco_agil.dados import preparar_dados
from banco_agil.negocio import BancoCsv, DadosIndisponiveis, ScoreAlterado, calcular_score, ler_dinheiro


CPF = "01234567899"
OUTRO_CPF = "12345678901"
HISTORICO = "solicitacoes_aumento_limite.csv"
COLUNAS = (
    "cpf_cliente", "data_hora_solicitacao", "limite_atual",
    "novo_limite_solicitado", "status_pedido",
)


@pytest.fixture
def base(tmp_path):
    exemplo = Path(__file__).resolve().parents[1] / "dados_exemplo"
    preparar_dados(origem=exemplo, destino=tmp_path)
    return BancoCsv(tmp_path), tmp_path


def ler(arquivo):
    with arquivo.open(encoding="utf-8", newline="") as fonte:
        leitor = csv.DictReader(fonte)
        return tuple(leitor.fieldnames), list(leitor)


def test_autenticacao_mantem_zero_e_confere_o_par(base):
    banco, _ = base
    assert banco.autenticar("012.345.678-99", "20/05/1990")
    assert banco.autenticar(CPF, "1990-05-20")
    assert not banco.autenticar(CPF, "21/05/1990")
    assert not banco.autenticar("00000000000", "20/05/1990")
    with pytest.raises(ValueError, match="data válida"):
        banco.autenticar(CPF, "31/02/1990")


@pytest.mark.parametrize("entrada", ["2500.00", "2500,00", "R$ 2.500,00", "2.500"])
def test_parse_de_valores_exatos(entrada):
    assert ler_dinheiro(entrada) == Decimal("2500.00")


@pytest.mark.parametrize("entrada", ["-20", "NaN", "10,005", "1e4", "undefined"])
def test_recusa_valores_invalidos(entrada):
    with pytest.raises(ValueError):
        ler_dinheiro(entrada)


def test_teto_inclusivo_aprova_e_isola_saldo_por_cliente(base):
    banco, pasta = base
    assert banco.consultar_limite(CPF) == Decimal("1000.00")
    resposta = banco.solicitar_aumento(CPF, Decimal("1500.00"))
    assert (resposta.limite_atual, resposta.novo_limite, resposta.status) == (
        Decimal("1000.00"), Decimal("1500.00"), "aprovado",
    )
    assert banco.consultar_limite(CPF) == Decimal("1500.00")
    assert banco.consultar_limite(OUTRO_CPF) == Decimal("4000.00")
    with pytest.raises(ValueError, match="maior"):
        banco.solicitar_aumento(CPF, Decimal("1500.00"))

    colunas, historico = ler(pasta / HISTORICO)
    assert colunas == COLUNAS and len(historico) == 1
    pedido = historico[0]
    assert pedido["cpf_cliente"] == CPF
    assert pedido["novo_limite_solicitado"] == "1500.00"
    assert datetime.fromisoformat(pedido["data_hora_solicitacao"]).utcoffset() == timedelta(0)


def test_rejeicao_entrevista_e_nova_solicitacao_ficam_no_historico(base):
    banco, pasta = base
    assert banco.solicitar_aumento(CPF, Decimal("3000")).status == "rejeitado"
    assert banco.consultar_limite(CPF) == Decimal("1000.00")

    score = calcular_score(Decimal("6000"), "formal", Decimal("2000"), 1, False)
    assert score == 570
    banco.atualizar_score(CPF, score)
    assert banco.solicitar_aumento(CPF, Decimal("3000")).status == "aprovado"

    assert banco.consultar_limite(CPF) == Decimal("3000.00")
    assert [linha["status_pedido"] for linha in ler(pasta / HISTORICO)[1]] == ["rejeitado", "aprovado"]
    assert [linha["score"] for linha in ler(pasta / "clientes.csv")[1]] == ["570", "700"]


def test_falha_de_base_preserva_pendente_e_reanalise_reutiliza_linha(base):
    banco, pasta = base
    tabela = pasta / "score_limite.csv"
    original = tabela.read_bytes()
    tabela.write_text("score_minimo,score_maximo,limite_maximo\n0,399,1500.00\n500,1000,8000.00\n")
    with pytest.raises(DadosIndisponiveis, match="Faixas"):
        banco.solicitar_aumento(CPF, Decimal("1500.00"))
    _, inicial = ler(pasta / HISTORICO)
    assert len(inicial) == 1 and inicial[0]["status_pedido"] == "pendente"
    assert banco.consultar_limite(CPF) == Decimal("1000.00")

    tabela.write_bytes(original)
    assert banco.solicitar_aumento(CPF, Decimal("1500.00")).status == "aprovado"
    _, concluido = ler(pasta / HISTORICO)
    assert concluido == [{**inicial[0], "status_pedido": "aprovado"}]


def test_limites_do_score_e_dependentes():
    assert calcular_score(Decimal("0"), "desempregado", Decimal("0"), 4, True) == 0
    assert calcular_score(Decimal("50000"), "autônomo", Decimal("0"), 0, False) == 1000
    assert calcular_score(Decimal("0"), "autonomo", Decimal("0"), 3, False) == 330
    with pytest.raises(ValueError):
        calcular_score(Decimal("1500"), "estável", Decimal("700"), 0, True)


def test_escritas_em_sessoes_concorrentes_aplicam_aumento_uma_vez(base):
    banco, pasta = base

    def tentar(_):
        try:
            return banco.solicitar_aumento(CPF, Decimal("1500.00")).status
        except ValueError:
            return "limite_já_aplicado"

    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(tentar, range(8)))
    assert resultados.count("aprovado") == 1
    assert len(ler(pasta / HISTORICO)[1]) == 1


def test_lock_de_base_coordena_outro_processo_e_permite_nova_tentativa(base):
    _, pasta = base
    historico = pasta / HISTORICO
    antes = historico.read_bytes()
    raiz = Path(__file__).resolve().parents[1]
    programa = """
import sys
from decimal import Decimal
from pathlib import Path
from banco_agil.negocio import BancoCsv, DadosIndisponiveis

banco = BancoCsv(Path(sys.argv[1]))
try:
    pedido = banco.solicitar_aumento(sys.argv[2], Decimal("1500"))
except DadosIndisponiveis as erro:
    print(erro)
    sys.exit(2)
print(pedido.status)
"""

    def pedir_em_outro_processo():
        return run(
            [sys.executable, "-B", "-c", programa, str(pasta), CPF],
            cwd=raiz, check=False, capture_output=True, text=True, timeout=15,
        )

    with bloqueio_base(pasta):
        bloqueado = pedir_em_outro_processo()
        assert bloqueado.returncode == 2, bloqueado.stderr
        assert "base de atendimento está ocupada" in bloqueado.stdout
        assert historico.read_bytes() == antes

    concluido = pedir_em_outro_processo()
    assert concluido.returncode == 0, concluido.stderr
    assert concluido.stdout.strip() == "aprovado"
    assert [linha["status_pedido"] for linha in ler(historico)[1]] == ["aprovado"]


def test_score_desatualizado_impede_registro_ate_nova_confirmacao(base):
    banco, pasta = base
    outra_sessao = BancoCsv(pasta)
    outra_sessao.atualizar_score(CPF, 570)
    historico = pasta / HISTORICO
    antes = historico.read_bytes()

    with pytest.raises(ScoreAlterado) as alterado:
        banco.solicitar_aumento(CPF, Decimal("3000"), score_esperado=350)

    assert alterado.value.score_atual == 570
    assert historico.read_bytes() == antes
    assert banco.solicitar_aumento(CPF, Decimal("3000"), score_esperado=570).status == "aprovado"
    assert [linha["status_pedido"] for linha in ler(historico)[1]] == ["aprovado"]


@pytest.mark.parametrize("score", [True, -1, 1001])
def test_rejeita_score_esperado_fora_do_contrato(base, score):
    banco, pasta = base
    historico = pasta / HISTORICO
    antes = historico.read_bytes()
    with pytest.raises(ValueError, match="score esperado"):
        banco.solicitar_aumento(CPF, Decimal("1500"), score_esperado=score)
    assert historico.read_bytes() == antes
