import sys
from pathlib import Path

from banco_agil.dados import preparar_dados
from banco_agil.fluxo import Fase, processar_turno


RAIZ_DO_PROJETO = Path(__file__).resolve().parents[1]


def main() -> int:
    try:
        preparar_dados(
            origem=RAIZ_DO_PROJETO / "dados_exemplo",
            destino=RAIZ_DO_PROJETO / ".dados",
        )
    except OSError as erro:
        print(f"Falha ao preparar os CSVs locais. {erro}", file=sys.stderr)
        return 1

    turno = processar_turno(mensagem="")
    print(f"Banco Ágil: {turno['resposta']}")

    while turno["fase"] != Fase.ENCERRADO:
        try:
            mensagem = input("Você: ")
        except (EOFError, KeyboardInterrupt):
            print()
            mensagem = "sair"

        turno = processar_turno(mensagem=mensagem, fase=turno["fase"])
        print(f"Banco Ágil: {turno['resposta']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
