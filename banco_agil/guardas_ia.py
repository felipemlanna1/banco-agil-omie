"""Minimiza a informação enviada ao modelo e confere a saída textual."""

import re
from unicodedata import normalize

from banco_agil.linguagem import texto_simples


_LIMITE_MENSAGEM = 800
_LIMITE_RESPOSTA = 950
_DADO_OMITIDO = "[dado omitido]"
_ETAPAS_PRIVADAS = frozenset({"valor", "renda", "emprego", "despesas", "dependentes", "dividas"})
_URL = re.compile(
    r"\b(?:[a-z][a-z0-9+.-]*://|www\.)\S+|"
    r"\b(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}\b\S*",
    re.IGNORECASE,
)
_CONTATO = re.compile(
    r"[\w.+-]+@[\w.-]+|(?<!\d)(?:\+?55[ .-]?)?(?:\(?\d{2}\)?[ .-]?)?"
    r"9?\d{4}[ .-]?\d{4}(?!\d)",
)
_CONTATO_DECLARADO = re.compile(r"\b(?:telefone|celular)\b\s*(?:[ée]\s*)?[:=]?\s*\+?\d", re.IGNORECASE)
_DOCUMENTO = re.compile(
    r"(?<!\d)(?:\d{3}[ .-]?\d{3}[ .-]?\d{3}[ .-]?\d{2}|"
    r"\d{2}[ .]?\d{3}[ .]?\d{3}[ /]?\d{4}[ -]?\d{2})(?!\d)",
)
_DOCUMENTO_DECLARADO = re.compile(
    r"\b(?:cpf|cnpj|rg|documento|conta)\b(?:\s+(?:fict[ií]ci[oa]|[ée]|n[uú]mero))*"
    r"\s*[:=]?\s*\d", re.IGNORECASE,
)
_NASCIMENTO_DECLARADO = re.compile(
    r"(\b(?:nasci|nasceu|(?:data de )?nascimento)\s*(?:[ée]|em|foi|no dia)?\s*[:=]?\s*)"
    r"(?:\d{1,2}\s+de\s+[^.,;!?]+|\d[\d./ -]*)",
    re.IGNORECASE,
)
_NOME_DECLARADO = re.compile(
    r"(\b(?:me chamo|meu nome [ée]|nome (?:completo|do cliente|do titular)\s*[:=ée]|"
    r"titular [ée])\s+)[^,.;!?]+",
    re.IGNORECASE,
)
_SEGREDO_DECLARADO = re.compile(
    r"(\b(?:senha|token|chave (?:de acesso|da api|pix)|api[ _-]?key|credencial)\b"
    r"\s*(?:[:=]|[ée]\b)\s*)\S.*|"
    r"(\b(?:minha senha|meu token)\b\s+)(?![ée]\b)\S.*",
    re.IGNORECASE,
)
_TOKEN_NUMERICO = re.compile(r"\S*\d\S*")
_NUMERO = re.compile(r"[-+]?\d+(?:[,.]\d+)*")
_VALOR = re.compile(r"(?:\bR\$|\bUS\$|[$€£¥])\s*[-+]?\d+(?:[,.]\d+)*")
_PAR = re.compile(r"\b[A-Z]{3}/[A-Z]{3}\b")
_DATA = re.compile(r"(?<!\d)(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?!\d)")
_INSTANTE = re.compile(r"\b\d{2}/\d{2}/\d{4}\s+(?:(?:às|as)\s+)?\d{2}:\d{2}:\d{2}\b")
_FONTE = re.compile(r"\bfonte\s*[:=]\s*([\w-]+)", re.IGNORECASE)
_APROVACAO = re.compile(r"\b(?:aprovad[oa]s?|aprovei|aprovamos|aprovacao (?:confirmada|concluida))\b")
_REJEICAO = re.compile(r"\b(?:rejeitad[oa]s?|negad[oa]s?|indeferid[oa]s?|nao (?:foi |esta )?aprovad[oa]s?)\b")
_CONSULTA_REALIZADA = re.compile(
    r"(?<!nao )\b(?:consultei|consultamos|acessei|acessamos|encontrei|localizei|obtive|achei) "
    r"(?:(?:o|a|os|as|um|uma|seu|sua|seus|suas) )*"
    r"(cpf|cnpj|documento|dados|informacoes|cadastro|conta|telefone|endereco|email|limite|score|cotacao|taxa)\b"
)
_OFERTA_INDISPONIVEL = re.compile(
    r"(?<!nao )\b(?:posso|podemos|consigo|conseguimos|ofereco|oferecemos)\b[^.!?]{0,105}"
    r"\b(?:saldo bancario|saldo da conta|consulta de saldo|consultas de saldo|pix|transferencias?|pagamentos?|extratos?)\b"
)
_CONSULTAS_AUTORIZADAS = {
    "limite": "limite vigente da propria conta, consultado com autorizacao",
    "score": "score atualizado para",
    "cotacao": "cotacao de",
    "taxa": "cotacao de",
}
_ALEGACOES_SENSIVEIS = (
    re.compile(r"\b(?:autentiquei|autenticamos|(?:dados|cadastro|identidade) (?:foram? )?confirmad[oa]s?|"
               r"(?:esta|foi) (?:autenticad[oa]|identificad[oa]|validado))\b"),
    re.compile(r"\b(?:atualizei|alterei|aumentei|atualizamos|alteramos|aumentamos|"
               r"(?:score|limite|cadastro) (?:ja )?(?:foi )?(?:alterado|atualizado|aumentado))\b"),
    re.compile(r"\b(?:registrei|registramos|gravei|gravamos|(?:pedido|registro|solicitacao)"
               r" (?:foi )?(?:registrad[oa]|gravad[oa]|enviad[oa]))\b"),
    re.compile(r"\b(?:transferi|paguei|debitei|creditei|"
               r"(?:recebi|enviei) (?:(?:o|a|seu|sua) )*(?:pix|transferencia|pagamento)|"
               r"(?:pix|transferencia|pagamento) (?:foi )?(?:feit[oa]|enviad[oa]|concluid[oa]|efetuad[oa]))\b"),
)


def omitir_identidade_declarada(texto: str) -> str:
    texto = _SEGREDO_DECLARADO.sub(lambda match: (match[1] or match[2]) + _DADO_OMITIDO, texto)
    return _NOME_DECLARADO.sub(r"\1" + _DADO_OMITIDO, texto)


def sanear_mensagem(mensagem: str, etapa: str | None) -> str:
    """Retém o tema da mensagem para o modelo local, com valores omitidos."""
    if etapa in _ETAPAS_PRIVADAS:
        return "[resposta a uma etapa de dados omitida]"

    texto = normalize("NFKC", mensagem)
    texto = "".join(caractere for caractere in texto if caractere.isprintable() or caractere.isspace())
    texto = " ".join(texto.split())
    texto = omitir_identidade_declarada(texto)
    texto = _NASCIMENTO_DECLARADO.sub(r"\1" + _DADO_OMITIDO, texto)
    for padrao in (_URL, _CONTATO, _DOCUMENTO, _TOKEN_NUMERICO):
        texto = padrao.sub(_DADO_OMITIDO, texto)
    return texto[:_LIMITE_MENSAGEM]


def resposta_autorizada(resposta: str, fatos: tuple[str, ...]) -> bool:
    """Aceita texto simples com números e alegações compatíveis com os fatos."""
    texto = normalize("NFKC", resposta).strip()
    if (
        not texto
        or len(texto) > _LIMITE_RESPOSTA
        or not texto.isprintable()
        or any(sinal in texto for sinal in "<>[]`#*")
        or any(
            padrao.search(texto)
            for padrao in (
                _URL, _CONTATO, _CONTATO_DECLARADO, _DOCUMENTO, _DOCUMENTO_DECLARADO, _NASCIMENTO_DECLARADO,
                _NOME_DECLARADO, _SEGREDO_DECLARADO,
            )
        )
    ):
        return False

    fontes = normalize("NFKC", "\n".join(fatos))
    for padrao in (_NUMERO, _VALOR, _PAR, _DATA, _INSTANTE):
        valores_resposta = {" ".join(valor.split()) for valor in padrao.findall(texto)}
        valores_autorizados = {" ".join(valor.split()) for valor in padrao.findall(fontes)}
        if valores_resposta != valores_autorizados:
            return False

    if any(fonte.casefold() not in texto.casefold() for fonte in _FONTE.findall(fontes)):
        return False

    resposta_simples, fatos_simples = texto_simples(texto), texto_simples(fontes)
    if _OFERTA_INDISPONIVEL.search(resposta_simples) or _resultado_credito(resposta_simples) != _resultado_credito(fatos_simples):
        return False
    if any(
        alvo not in _CONSULTAS_AUTORIZADAS or _CONSULTAS_AUTORIZADAS[alvo] not in fatos_simples
        for alvo in _CONSULTA_REALIZADA.findall(resposta_simples)
    ):
        return False
    return all(
        not alegacao.search(resposta_simples) or alegacao.search(fatos_simples)
        for alegacao in _ALEGACOES_SENSIVEIS
    )


def _resultado_credito(texto: str) -> tuple[bool, bool]:
    negado = bool(_REJEICAO.search(texto))
    aprovado = bool(_APROVACAO.search(_REJEICAO.sub("", texto)))
    return aprovado, negado
