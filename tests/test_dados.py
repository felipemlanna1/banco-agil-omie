import csv
from pathlib import Path

from banco_agil.dados import preparar_dados


DADOS_EXEMPLO = Path(__file__).resolve().parents[1] / "dados_exemplo"
ARQUIVOS_CSV = {
    "clientes.csv",
    "score_limite.csv",
    "solicitacoes_aumento_limite.csv",
}


def test_cria_diretorio_e_copia_as_tres_bases(tmp_path):
    destino = tmp_path / "execucao" / "dados"

    preparar_dados(origem=DADOS_EXEMPLO, destino=destino)

    assert {arquivo.name for arquivo in destino.iterdir()} == ARQUIVOS_CSV
    for nome in ARQUIVOS_CSV:
        assert (destino / nome).read_bytes() == (DADOS_EXEMPLO / nome).read_bytes()


def test_recria_arquivo_ausente_e_preserva_edicao_local(tmp_path):
    preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)
    clientes = tmp_path / "clientes.csv"
    dados_editados = (
        "cpf,data_nascimento,limite_credito,score\n"
        "00000000000,1990-01-01,1000.00,570\n"
    )
    clientes.write_text(dados_editados, encoding="utf-8")
    faixas = tmp_path / "score_limite.csv"
    faixas.unlink()

    preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)

    assert clientes.read_text(encoding="utf-8") == dados_editados
    assert faixas.read_bytes() == (DADOS_EXEMPLO / faixas.name).read_bytes()


def test_modelo_de_solicitacoes_tem_as_colunas_do_enunciado():
    modelo = DADOS_EXEMPLO / "solicitacoes_aumento_limite.csv"

    with modelo.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.reader(arquivo))

    assert linhas == [
        [
            "cpf_cliente",
            "data_hora_solicitacao",
            "limite_atual",
            "novo_limite_solicitado",
            "status_pedido",
        ]
    ]
