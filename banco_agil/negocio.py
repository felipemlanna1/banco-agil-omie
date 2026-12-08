"""Regras do Banco Ágil e persistência das bases CSV do exercício."""

import csv
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from os import fsync, replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from filelock import Timeout

from banco_agil.bloqueio_base import bloqueio_base


CLIENTES = ("cpf", "data_nascimento", "limite_credito", "score")
FAIXAS = ("score_minimo", "score_maximo", "limite_maximo")
SOLICITACOES = (
    "cpf_cliente",
    "data_hora_solicitacao",
    "limite_atual",
    "novo_limite_solicitado",
    "status_pedido",
)

_centavo = Decimal("0.01")


class DadosIndisponiveis(RuntimeError):
    """Uma base faltante, ilegível ou inconsistente impediu a operação."""


class ScoreAlterado(RuntimeError):
    """O score mudou antes da confirmação da reanálise."""

    def __init__(self, score_atual: int):
        self.score_atual = score_atual
        super().__init__("O score do cadastro mudou antes da reanálise.")


@dataclass(frozen=True)
class ResultadoSolicitacao:
    limite_atual: Decimal
    novo_limite: Decimal
    status: Literal["aprovado", "rejeitado"]


def normalizar_cpf(texto: str) -> str:
    """Aceita CPF apenas em dígitos ou na máscara usual, mantendo zeros."""
    if isinstance(texto, str):
        valor = texto.strip()
        if len(valor) == 14 and valor[3] == valor[7] == "." and valor[11] == "-":
            valor = valor[:3] + valor[4:7] + valor[8:11] + valor[12:]
        if len(valor) == 11 and valor.isascii() and valor.isdecimal():
            return valor
    raise ValueError("Informe um CPF com 11 dígitos.")


def normalizar_nascimento(texto: str) -> str:
    """Devolve a data em ISO, aceitando também o formato DD/MM/AAAA."""
    if isinstance(texto, str):
        valor = texto.strip()
        try:
            partes = [parte.strip() for parte in valor.split("/")]
            if [len(parte) for parte in partes] == [2, 2, 4] and all(
                parte.isascii() and parte.isdecimal() for parte in partes
            ):
                dia, mes, ano = map(int, partes)
                return date(ano, mes, dia).isoformat()
            if len(valor) == 10 and valor[4] == valor[7] == "-":
                return date.fromisoformat(valor).isoformat()
        except ValueError:
            pass
    raise ValueError("Informe uma data válida no formato DD/MM/AAAA.")


def _validar_valor(valor: Decimal) -> Decimal:
    try:
        if valor.is_finite() and valor >= 0:
            normalizado = valor.quantize(_centavo)
            if normalizado == valor:
                return normalizado
    except InvalidOperation:
        pass
    raise ValueError("Informe um valor não negativo com até duas casas decimais.")


def ler_dinheiro(texto: str | Decimal) -> Decimal:
    """Aceita valores em reais com vírgula ou ponto decimal e centavos exatos."""
    if isinstance(texto, Decimal):
        return _validar_valor(texto)
    if isinstance(texto, str):
        valor = texto.strip().removeprefix("R$").strip()
        if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+(?:,[0-9]{1,2})?", valor):
            valor = valor.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,2})?", valor):
            valor = valor.replace(",", ".")
        else:
            raise ValueError("Informe um valor como 2500,00 ou R$ 2.500,00.")
        return _validar_valor(Decimal(valor))
    raise ValueError("Informe um valor em reais.")


def calcular_score(
    renda: Decimal,
    emprego: str,
    despesas: Decimal,
    dependentes: int,
    tem_dividas: bool,
) -> int:
    """Aplica a fórmula sugerida no enunciado e limita o resultado a 0–1000."""
    renda, despesas = ler_dinheiro(renda), ler_dinheiro(despesas)
    if not isinstance(emprego, str):
        raise ValueError("Informe um tipo de emprego válido.")
    categoria = unicodedata.normalize("NFKD", emprego.strip().casefold())
    categoria = "".join(c for c in categoria if not unicodedata.combining(c))
    peso_emprego = {"formal": 300, "autonomo": 200, "desempregado": 0}
    if categoria not in peso_emprego or type(dependentes) is not int or dependentes < 0:
        raise ValueError(
            "Informe um tipo de emprego válido e um número de dependentes não negativo."
        )
    if type(tem_dividas) is not bool:
        raise ValueError("Informe se há dívidas ativas.")

    score = (
        renda * 30 / (despesas + 1)
        + peso_emprego[categoria]
        + (100, 80, 60, 30)[min(dependentes, 3)]
        + (-100 if tem_dividas else 100)
    )
    limitado = min(Decimal(1000), max(Decimal(0), score))
    return int(limitado.to_integral_value(rounding=ROUND_HALF_UP))


def _ler_csv(arquivo: Path, colunas: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with arquivo.open(encoding="utf-8-sig", newline="") as fonte:
            leitor = csv.DictReader(fonte, strict=True)
            if leitor.fieldnames != list(colunas):
                raise DadosIndisponiveis(f"Cabeçalho inválido em {arquivo.name}.")
            linhas = list(leitor)
            if any(
                None in linha or any(campo is None for campo in linha.values()) for linha in linhas
            ):
                raise DadosIndisponiveis(f"Linha inválida em {arquivo.name}.")
            return linhas
    except (OSError, UnicodeError, csv.Error) as erro:
        raise DadosIndisponiveis(f"Não foi possível ler {arquivo.name}.") from erro


def _gravar_csv(arquivo: Path, colunas: tuple[str, ...], linhas: list[dict[str, str]]) -> None:
    temporario: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=arquivo.parent, delete=False
        ) as saida:
            temporario = Path(saida.name)
            escritor = csv.DictWriter(saida, fieldnames=colunas)
            escritor.writeheader()
            escritor.writerows(linhas)
            saida.flush()
            fsync(saida.fileno())
        replace(temporario, arquivo)
    except (OSError, UnicodeError, csv.Error) as erro:
        raise DadosIndisponiveis(f"Não foi possível gravar {arquivo.name}.") from erro
    finally:
        if temporario is not None:
            with suppress(OSError):
                temporario.unlink(missing_ok=True)


def _valor_csv(campo: str, arquivo: str) -> Decimal:
    try:
        return _validar_valor(Decimal(campo))
    except (InvalidOperation, ValueError) as erro:
        raise DadosIndisponiveis(f"Valor monetário inválido em {arquivo}.") from erro


def _score_csv(campo: str) -> int:
    if re.fullmatch(r"[0-9]{1,4}", campo):
        score = int(campo)
        if score <= 1000:
            return score
    raise DadosIndisponiveis("Score fora do intervalo de 0 a 1000.")


class BancoCsv:
    def __init__(self, diretorio: Path):
        self._diretorio = Path(diretorio)
        self._bloqueio = bloqueio_base(self._diretorio)

    @contextmanager
    def _acesso_csv(self) -> Iterator[None]:
        try:
            with self._bloqueio:
                yield
        except Timeout as erro:
            raise DadosIndisponiveis(
                "A base de atendimento está ocupada. Tente novamente."
            ) from erro
        except OSError as erro:
            raise DadosIndisponiveis("Não foi possível acessar a base de atendimento.") from erro

    def _clientes(self) -> dict[str, dict[str, str]]:
        clientes = {}
        for linha in _ler_csv(self._diretorio / "clientes.csv", CLIENTES):
            try:
                cpf = normalizar_cpf(linha["cpf"])
                normalizar_nascimento(linha["data_nascimento"])
            except ValueError as erro:
                raise DadosIndisponiveis("Identificação inválida em clientes.csv.") from erro
            if cpf in clientes:
                raise DadosIndisponiveis("CPF duplicado em clientes.csv.")
            clientes[cpf] = linha
        return clientes

    def _cliente(self, cpf: str) -> dict[str, str]:
        cliente = self._clientes().get(cpf)
        if cliente is None:
            raise DadosIndisponiveis("O cadastro da sessão não está mais disponível.")
        return cliente

    def autenticar(self, cpf: str, nascimento: str) -> bool:
        cpf, nascimento = normalizar_cpf(cpf), normalizar_nascimento(nascimento)
        with self._acesso_csv():
            cliente = self._clientes().get(cpf)
            return (
                cliente is not None
                and normalizar_nascimento(cliente["data_nascimento"]) == nascimento
            )

    def _historico(self) -> list[dict[str, str]]:
        arquivo = "solicitacoes_aumento_limite.csv"
        linhas = _ler_csv(self._diretorio / arquivo, SOLICITACOES)
        for linha in linhas:
            if linha["status_pedido"] not in {"pendente", "aprovado", "rejeitado"}:
                raise DadosIndisponiveis(f"Estado de solicitação inválido em {arquivo}.")
            try:
                if normalizar_cpf(linha["cpf_cliente"]) != linha["cpf_cliente"]:
                    raise ValueError("CPF fora do formato do histórico.")
                momento = datetime.fromisoformat(linha["data_hora_solicitacao"])
                if momento.utcoffset() is None:
                    raise ValueError("Data sem fuso horário.")
            except ValueError as erro:
                raise DadosIndisponiveis(f"Identificação ou data inválida em {arquivo}.") from erro
            _valor_csv(linha["limite_atual"], arquivo)
            _valor_csv(linha["novo_limite_solicitado"], arquivo)
        return linhas

    @staticmethod
    def _limite_vigente(
        cpf: str, cliente: dict[str, str], historico: list[dict[str, str]]
    ) -> Decimal:
        limite_inicial = _valor_csv(cliente["limite_credito"], "clientes.csv")
        aumentos_aprovados = (
            Decimal(linha["novo_limite_solicitado"])
            for linha in historico
            if linha["cpf_cliente"] == cpf and linha["status_pedido"] == "aprovado"
        )
        return max(limite_inicial, max(aumentos_aprovados, default=limite_inicial))

    def consultar_limite(self, cpf: str) -> Decimal:
        cpf = normalizar_cpf(cpf)
        with self._acesso_csv():
            return self._limite_vigente(cpf, self._cliente(cpf), self._historico())

    def _limite_para_score(self, score: int) -> Decimal:
        arquivo = "score_limite.csv"
        faixas = sorted(
            (
                _score_csv(linha["score_minimo"]),
                _score_csv(linha["score_maximo"]),
                _valor_csv(linha["limite_maximo"], arquivo),
            )
            for linha in _ler_csv(self._diretorio / arquivo, FAIXAS)
        )
        seguinte = 0
        limite = None
        for menor, maior, teto in faixas:
            if menor != seguinte or maior < menor:
                raise DadosIndisponiveis(f"Faixas de score inválidas em {arquivo}.")
            if menor <= score <= maior:
                limite = teto
            seguinte = maior + 1
        if seguinte != 1001 or limite is None:
            raise DadosIndisponiveis(f"As faixas em {arquivo} devem cobrir de 0 a 1000.")
        return limite

    def solicitar_aumento(
        self, cpf: str, novo_limite: Decimal, *, score_esperado: int | None = None
    ) -> ResultadoSolicitacao:
        cpf, novo_limite = normalizar_cpf(cpf), ler_dinheiro(novo_limite)
        if score_esperado is not None and (
            type(score_esperado) is not int or not 0 <= score_esperado <= 1000
        ):
            raise ValueError("O score esperado deve ser um inteiro entre 0 e 1000.")
        arquivo = self._diretorio / "solicitacoes_aumento_limite.csv"
        with self._acesso_csv():
            cliente = self._cliente(cpf)
            if score_esperado is not None:
                score_atual = _score_csv(cliente["score"])
                if score_atual != score_esperado:
                    raise ScoreAlterado(score_atual)
            historico = self._historico()
            atual = self._limite_vigente(cpf, cliente, historico)
            if novo_limite <= atual:
                raise ValueError("O novo limite precisa ser maior que o limite atual.")

            pendentes = (
                linha
                for linha in reversed(historico)
                if linha["cpf_cliente"] == cpf
                and linha["status_pedido"] == "pendente"
                and Decimal(linha["novo_limite_solicitado"]) == novo_limite
                and Decimal(linha["limite_atual"]) == atual
            )
            pedido = next(pendentes, None)
            if pedido is None:
                pedido = {
                    "cpf_cliente": cpf,
                    "data_hora_solicitacao": datetime.now(UTC).isoformat(),
                    "limite_atual": f"{atual:.2f}",
                    "novo_limite_solicitado": f"{novo_limite:.2f}",
                    "status_pedido": "pendente",
                }
                historico.append(pedido)
                _gravar_csv(arquivo, SOLICITACOES, historico)

            teto = self._limite_para_score(_score_csv(cliente["score"]))
            status: Literal["aprovado", "rejeitado"] = (
                "aprovado" if novo_limite <= teto else "rejeitado"
            )
            pedido["status_pedido"] = status
            _gravar_csv(arquivo, SOLICITACOES, historico)
            return ResultadoSolicitacao(atual, novo_limite, status)

    def atualizar_score(self, cpf: str, score: int) -> None:
        cpf = normalizar_cpf(cpf)
        if type(score) is not int or not 0 <= score <= 1000:
            raise ValueError("O score deve ser um inteiro entre 0 e 1000.")
        with self._acesso_csv():
            clientes = self._clientes()
            cliente = clientes.get(cpf)
            if cliente is None:
                raise DadosIndisponiveis("O cadastro da sessão não está mais disponível.")
            cliente["score"] = str(score)
            _gravar_csv(self._diretorio / "clientes.csv", CLIENTES, list(clientes.values()))
