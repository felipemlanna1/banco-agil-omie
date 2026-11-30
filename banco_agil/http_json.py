"""Transporte HTTPS para os provedores externos do Banco Ágil."""

import json
from ssl import create_default_context
from typing import NoReturn
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener


_HOSTS_PERMITIDOS = frozenset({"economia.awesomeapi.com.br", "generativelanguage.googleapis.com"})
_LIMITE_RESPOSTA_BYTES = 1_000_000


class _SemRedirecionamento(HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        raise HTTPError(req.full_url, code, "Redirecionamento externo não permitido.", headers, fp)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


_abridor = build_opener(HTTPSHandler(context=create_default_context()), _SemRedirecionamento())


def _rejeitar_constante(_: str) -> NoReturn:
    raise ValueError("Constante não permitida em JSON.")


def ler_json(requisicao: Request, timeout: float) -> dict:
    """Lê um objeto JSON. O timeout de socket do urllib não é um prazo total."""
    try:
        destino = urlsplit(requisicao.full_url)
        host = requisicao.get_header("Host")
        autoridade_permitida = (
            destino.scheme == "https"
            and destino.hostname in _HOSTS_PERMITIDOS
            and destino.port in {None, 443}
            and destino.username is None
            and destino.password is None
            and (host is None or host.lower() in {destino.hostname, f"{destino.hostname}:443"})
        )
    except ValueError as erro:
        raise ValueError("Destino HTTPS externo inválido.") from erro
    if not autoridade_permitida:
        raise ValueError("Destino HTTPS externo não permitido.")

    try:
        with _abridor.open(requisicao, timeout=timeout) as resposta:
            corpo = resposta.read(_LIMITE_RESPOSTA_BYTES + 1)
    except HTTPError as erro:
        erro.close()
        raise

    if len(corpo) > _LIMITE_RESPOSTA_BYTES:
        raise ValueError("Resposta externa excede o limite de bytes.")
    try:
        documento = json.loads(corpo, parse_constant=_rejeitar_constante)
    except (ValueError, RecursionError) as erro:
        raise ValueError("Resposta externa contém JSON inválido.") from erro
    if not isinstance(documento, dict):
        raise ValueError("Resposta externa deve conter um objeto JSON.")
    return documento
