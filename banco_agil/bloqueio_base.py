"""Bloqueio partilhado por todas as operações de uma base CSV."""

from pathlib import Path

from filelock import FileLock


NOME_ARQUIVO_BLOQUEIO = ".banco-agil.lock"
_ESPERA_BLOQUEIO_SEGUNDOS = 2.0


def bloqueio_base(diretorio: Path) -> FileLock:
    return FileLock(diretorio / NOME_ARQUIVO_BLOQUEIO, timeout=_ESPERA_BLOQUEIO_SEGUNDOS)
