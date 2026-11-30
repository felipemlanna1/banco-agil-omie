"""Reconhece respostas curtas em português de acordo com a etapa do chat."""

from decimal import Decimal
import re
from unicodedata import combining, normalize

from banco_agil.negocio import ler_dinheiro


def texto_simples(mensagem: str) -> str:
    caracteres = (char for char in normalize("NFKD", mensagem.casefold()) if not combining(char))
    return " ".join("".join(caracteres).strip().rstrip(".!?").split())


VOLTAR_OPCOES = re.compile(
    r"(?:quero |prefiro |podemos )?(?:"
    r"voltar (?:ao menu|(?:para |pras |as )?opcoes)|mudar de assunto|falar de outro assunto)"
    r"(?:,? por favor)?"
)
CORRIGIR_CPF = re.compile(r"(?:quero |preciso )?(?:corrigir|trocar) (?:o |meu )?cpf")
SAUDACAO = re.compile(r"(?:oi|ola|bom dia|boa tarde|boa noite)(?:[!,]? tudo bem)?")
_PREFIXOS_VALOR = {
    "valor": r"(?:quero|queria|gostaria de|prefiro|meu novo limite seria) ",
    "renda": r"(?:(?:eu )?ganho|recebo|minha renda (?:mensal )?e) ",
    "despesas": r"(?:(?:eu )?gasto|pago|minhas despesas(?: fixas)? (?:sao|dao)) ",
}
_EMPREGOS = {
    "formal": "formal", "clt": "formal", "carteira assinada": "formal",
    "trabalho de carteira assinada": "formal", "trabalho com carteira assinada": "formal",
    "autonomo": "autônomo", "autonoma": "autônomo", "mei": "autônomo",
    "trabalho por conta propria": "autônomo",
    "desempregado": "desempregado", "desempregada": "desempregado",
    "sem emprego": "desempregado", "estou sem trabalho": "desempregado",
}
_CONTAGEM_POR_EXTENSO = {"nenhum": "0", "zero": "0", "um": "1", "dois": "2", "tres": "3"}


def valor_na_etapa(mensagem: str, etapa: str) -> Decimal:
    texto = texto_simples(mensagem)
    texto = re.sub(r"^" + _PREFIXOS_VALOR[etapa], "", texto)
    texto = re.sub(r" (?:reais(?: (?:por mes|mensais))?|por mes|mensais)$", "", texto)
    milhares = re.fullmatch(r"(?:r\$\s*)?([0-9]+) mil", texto)
    if milhares:
        texto = milhares[1] + "000"
    return ler_dinheiro(texto.replace("r$", "R$", 1))


def emprego_na_entrevista(mensagem: str) -> str:
    texto = re.sub(r"^(?:eu )?sou ", "", texto_simples(mensagem))
    if texto not in _EMPREGOS:
        raise ValueError("Emprego inválido.")
    return _EMPREGOS[texto]


def dependentes_na_entrevista(mensagem: str) -> int:
    texto = re.sub(r"^(?:eu )?tenho ", "", texto_simples(mensagem))
    texto = re.sub(r" dependentes?$", "", texto)
    texto = _CONTAGEM_POR_EXTENSO.get(texto, texto)
    if not re.fullmatch(r"[0-9]{1,3}", texto):
        raise ValueError("Dependentes inválidos.")
    return int(texto)
