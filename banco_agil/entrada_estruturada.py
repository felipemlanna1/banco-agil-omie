"""Interpreta respostas da entrevista com vocabulário restrito e saída estruturada."""

import json
import re
from decimal import Decimal
from typing import Literal, cast, get_args

from banco_agil.linguagem import texto_simples, valor_na_etapa
from banco_agil.modelo_local import pedir_texto


Vinculo = Literal["formal", "autônomo", "desempregado"]
_VINCULOS = get_args(Vinculo)
_SINAIS_DE_VINCULO = frozenset(
    """
    assinada assinado assinadas assinados autonomo autonoma avulso avulsa bico bicos carteira clt
    contrato contratado contratada desempregado desempregada desemprego emiti emito emprego
    formal freelancer freelance funcionario funcionaria informal mei notas nota
    registrado registrada registro servico servicos trabalhador trabalhadora trabalho vaga
    """.split()
)
_VOCABULARIO = _SINAIS_DE_VINCULO | frozenset(
    """
    a agora ainda ao aplicativo as atualmente com como consegui consigo conta da das de desde
    diaria diarias do dos e ela ele em empresa entregador entregadora entregas entrego era essa
    esse estou eu faco falta foi for ja mas me meu minha momento motorista na nao nas nem no
    o os ou para passei por procurando propria proprio que quero seja sem sendo sou sua
    tenho tinha tive trabalhando um uma vivendo vivo
    """.split()
) | {","}

_INSTRUCAO = (
    "Classifique somente o vínculo de trabalho atual da própria pessoa na entrevista de um banco fictício. "
    "A lista ordenada contém palavras da resposta. Temas incompatíveis, contradições, perguntas, "
    "referência sem vínculo claro e relato de outra pessoa devem resultar em indefinido. "
    "Use formal para vínculo registrado, autônomo para trabalho por conta própria e desempregado "
    "para ausência atual de trabalho. Nunca deduza vínculo apenas pelo cargo."
)
_FORMATO = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {"vinculo": {"type": "string", "enum": [*_VINCULOS, "indefinido"]}},
        "required": ["vinculo"],
        "additionalProperties": False,
    },
}


def propor_vinculo(mensagem: str) -> Vinculo | None:
    """Envia só um vocabulário ocupacional permitido e valida também o retorno."""
    if len(mensagem) > 160 or "?" in mensagem:
        return None
    palavras = texto_simples(mensagem).replace(",", " , ").split()
    if len(palavras) > 16 or not _SINAIS_DE_VINCULO.intersection(palavras):
        return None
    if not all(palavra in _VOCABULARIO for palavra in palavras):
        return None
    resposta = pedir_texto(
        [
            {"role": "system", "content": _INSTRUCAO},
            {"role": "user", "content": json.dumps({"palavras": palavras}, ensure_ascii=False)},
        ],
        max_tokens=25,
        formato_resposta=_FORMATO,
        timeout=2.5,
    )
    if not resposta:
        return None
    try:
        objeto = json.loads(resposta)
    except (ValueError, RecursionError):
        return None
    if not isinstance(objeto, dict) or set(objeto) != {"vinculo"}:
        return None
    vinculo = objeto["vinculo"]
    if not isinstance(vinculo, str) or vinculo not in _VINCULOS:
        return None
    return cast(Vinculo, vinculo)


CampoMonetario = Literal["renda", "despesas"]
_VALOR_MENSAL = re.compile(r"(?<![\w.,])(?:r\$\s*)?[0-9][0-9.,]*(?:\s+mil\b)?(?!\w)")
_SINAIS_MONETARIOS = {
    "renda": frozenset("renda salario ganho recebo entra entram cai depositado vencimento".split()),
    "despesas": frozenset("despesa despesas gasto gastos pago custo custos contas".split()),
}
_VOCABULARIO_MONETARIO = frozenset(
    """
    atualmente a ao as acaba batem bate com correspondem da das de do dos e em eu fim
    fica ficam fixas fixos mes meses mensal mensais meu minha minhas meus no na o os
    por real reais somadas somam soma todo todos total um uma valor
    """.split()
)
_INSTRUCAO_VALOR = (
    "As palavras representam uma resposta privada com o valor removido. "
    "Selecione 'valor' só se for o total mensal atual do campo perguntado e da própria pessoa. "
    "Para outro sentido, dúvida ou ambiguidade selecione 'indefinido'."
)


def propor_valor_mensal(mensagem: str, campo: CampoMonetario) -> Decimal | None:
    """Pede ao modelo o papel do valor; a quantia é validada e retida pelo servidor."""
    if len(mensagem) > 160 or "?" in mensagem:
        return None
    texto = texto_simples(mensagem)
    candidatos = list(_VALOR_MENSAL.finditer(texto))
    if len(candidatos) != 1:
        return None
    candidato = candidatos[0]
    palavras = (texto[: candidato.start()] + " [valor] " + texto[candidato.end() :]).replace(
        ",", " "
    ).split()
    sinais = _SINAIS_MONETARIOS[campo]
    vocabulario = _VOCABULARIO_MONETARIO | sinais | {"[valor]"}
    if len(palavras) > 16 or not sinais.intersection(palavras) or set(palavras) - vocabulario:
        return None
    try:
        valor = valor_na_etapa(candidato[0], campo)
    except ValueError:
        return None
    resposta = pedir_texto(
        [
            {"role": "system", "content": _INSTRUCAO_VALOR},
            {"role": "user", "content": json.dumps({"campo": campo, "palavras": palavras})},
        ],
        max_tokens=35,
        formato_resposta={
            "type": "json_schema",
            "schema": {
                "type": "object",
                "properties": {
                    "campo": {"type": "string", "enum": [campo]},
                    "selecao": {"type": "string", "enum": ["valor", "indefinido"]},
                },
                "required": ["campo", "selecao"],
                "additionalProperties": False,
            },
        },
        timeout=2.5,
    )
    if resposta:
        try:
            if json.loads(resposta) == {"campo": campo, "selecao": "valor"}:
                return valor
        except (ValueError, RecursionError):
            return None
    return None
