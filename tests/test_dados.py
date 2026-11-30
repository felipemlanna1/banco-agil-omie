import csv
from pathlib import Path
from shutil import copyfile

import pytest

from banco_agil.bloqueio_base import NOME_ARQUIVO_BLOQUEIO
from banco_agil.dados import MARCADOR_DE_BASE, preparar_dados


DADOS_EXEMPLO = Path(__file__).resolve().parents[1] / "dados_exemplo"
ARQUIVOS_CSV = {
    "clientes.csv",
    "score_limite.csv",
    "solicitacoes_aumento_limite.csv",
}


def test_cria_diretorio_e_copia_as_tres_bases(tmp_path):
    destino = tmp_path / "execucao" / "dados"

    preparar_dados(origem=DADOS_EXEMPLO, destino=destino)

    arquivos = {arquivo.name for arquivo in destino.iterdir()} - {NOME_ARQUIVO_BLOQUEIO}
    assert arquivos == ARQUIVOS_CSV | {MARCADOR_DE_BASE}
    for nome in ARQUIVOS_CSV:
        assert (destino / nome).read_bytes() == (DADOS_EXEMPLO / nome).read_bytes()


@pytest.mark.parametrize("removidos", [{"solicitacoes_aumento_limite.csv"}, ARQUIVOS_CSV])
def test_base_inicializada_incompleta_nao_recria_os_csvs(tmp_path, removidos):
    preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)
    restantes = {
        nome: (tmp_path / nome).read_bytes()
        for nome in ARQUIVOS_CSV - removidos
    }
    for nome in removidos:
        (tmp_path / nome).unlink()

    with pytest.raises(FileNotFoundError, match="base de atendimento existente"):
        preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)

    assert all(not (tmp_path / nome).exists() for nome in removidos)
    assert all((tmp_path / nome).read_bytes() == conteudo for nome, conteudo in restantes.items())


def test_preserva_edicao_de_base_existente_e_marca_legado(tmp_path):
    for nome in ARQUIVOS_CSV:
        copyfile(DADOS_EXEMPLO / nome, tmp_path / nome)
    preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)
    clientes = tmp_path / "clientes.csv"
    dados_editados = (
        "cpf,data_nascimento,limite_credito,score\n"
        "00000000000,1990-01-01,1000.00,570\n"
    )
    clientes.write_text(dados_editados, encoding="utf-8")

    preparar_dados(origem=DADOS_EXEMPLO, destino=tmp_path)

    assert clientes.read_text(encoding="utf-8") == dados_editados
    assert (tmp_path / MARCADOR_DE_BASE).is_file()


def test_semente_incompleta_nao_publica_base_parcial(tmp_path):
    origem = tmp_path / "origem"
    origem.mkdir()
    copyfile(DADOS_EXEMPLO / "clientes.csv", origem / "clientes.csv")
    destino = tmp_path / "destino"

    with pytest.raises(FileNotFoundError):
        preparar_dados(origem=origem, destino=destino)

    assert {arquivo.name for arquivo in destino.iterdir()} <= {NOME_ARQUIVO_BLOQUEIO}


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
