"""Transporte de inferência para o servidor de modelo local."""

import json
import os
from http.client import HTTPConnection, HTTPException

_VARIAVEL_MODELO = "BANCO_AGIL_MODELO_LOCAL"


def ia_configurada() -> bool:
    return bool(os.getenv(_VARIAVEL_MODELO))


def pedir_texto(
    mensagens: list[dict[str, str]],
    *,
    max_tokens: int,
    formato_resposta: dict[str, object] | None = None,
    timeout: float = 12,
    temperatura: float = 0.0,
) -> str | None:
    modelo = os.getenv(_VARIAVEL_MODELO)
    if not modelo:
        return None

    pedido: dict[str, object] = {
        "model": modelo,
        "messages": mensagens,
        "stream": False,
        "cache_prompt": False,
        "temperature": temperatura,
        "max_tokens": max_tokens,
    }
    if formato_resposta is not None:
        pedido["response_format"] = formato_resposta
    corpo = json.dumps(pedido).encode()

    conexao = HTTPConnection("127.0.0.1", 8566, timeout=timeout)
    try:
        conexao.request("POST", "/v1/chat/completions", body=corpo, headers={"Content-Type": "application/json"})
        with conexao.getresponse() as resposta:
            if resposta.status != 200:
                return None
            dados = json.loads(resposta.read(16_384))
        escolha = dados["choices"][0]
        texto = escolha["message"]["content"]
        if escolha["finish_reason"] == "stop" and isinstance(texto, str):
            return texto.strip()
    except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, RecursionError):
        return None
    finally:
        conexao.close()
    return None
