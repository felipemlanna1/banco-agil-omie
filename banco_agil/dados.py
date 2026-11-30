from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from banco_agil.bloqueio_base import bloqueio_base


ARQUIVOS_DE_EXEMPLO = (
    "clientes.csv",
    "score_limite.csv",
    "solicitacoes_aumento_limite.csv",
)
MARCADOR_DE_BASE = ".banco-agil-inicializado"


def preparar_dados(*, origem: Path, destino: Path) -> None:
    """Inicializa uma base nova e preserva o histórico se faltar um arquivo."""
    destino.mkdir(parents=True, exist_ok=True)
    with bloqueio_base(destino):
        marcador = destino / MARCADOR_DE_BASE
        ausentes = [nome for nome in ARQUIVOS_DE_EXEMPLO if not (destino / nome).is_file()]
        if ausentes:
            if marcador.exists() or len(ausentes) != len(ARQUIVOS_DE_EXEMPLO):
                raise FileNotFoundError("A base de atendimento existente está incompleta.")
            _copiar_exemplos(origem, destino)
        if not marcador.exists():
            marcador.touch()


def _copiar_exemplos(origem: Path, destino: Path) -> None:
    with TemporaryDirectory(dir=destino) as pasta_temporaria:
        preparo = Path(pasta_temporaria)
        for nome in ARQUIVOS_DE_EXEMPLO:
            copyfile(origem / nome, preparo / nome)
        for nome in ARQUIVOS_DE_EXEMPLO:
            try:
                # Publica a cópia completa sem substituir um arquivo que já exista.
                (destino / nome).hardlink_to(preparo / nome)
            except FileExistsError:
                if not (destino / nome).is_file():
                    raise
