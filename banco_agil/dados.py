from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


ARQUIVOS_DE_EXEMPLO = (
    "clientes.csv",
    "score_limite.csv",
    "solicitacoes_aumento_limite.csv",
)


def preparar_dados(*, origem: Path, destino: Path) -> None:
    """Cria as bases locais ausentes a partir dos exemplos versionados."""
    destino.mkdir(parents=True, exist_ok=True)
    ausentes = [nome for nome in ARQUIVOS_DE_EXEMPLO if not (destino / nome).exists()]
    if not ausentes:
        return

    with TemporaryDirectory(dir=destino) as pasta_temporaria:
        for nome in ausentes:
            temporario = Path(pasta_temporaria) / nome
            copyfile(origem / nome, temporario)
            try:
                # Publica a cópia completa sem substituir um arquivo que já exista.
                (destino / nome).hardlink_to(temporario)
            except FileExistsError:
                continue
