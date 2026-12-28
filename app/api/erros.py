"""Erros de validação em português, campo a campo.

A tela mostra o erro abaixo do campo correspondente, então a API devolve o nome
do campo junto da mensagem em vez do texto padrão do Pydantic, que vem em inglês
e cita detalhes internos do esquema.
"""

from collections.abc import Iterable, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.esquemas import CARACTERE_NULO, LIMITES

DETALHE = "Confira os dados do formulário."

PEDIDOS = {
    "nome": "Informe o seu nome.",
    "email": "Informe o seu e-mail.",
    "mensagem": "Escreva a sua mensagem.",
    "categoria": "Escolha a categoria.",
    "prioridade": "Escolha a prioridade.",
    "assunto": "Escreva o assunto do ticket.",
    "texto": "Escreva a mensagem.",
    "chave": "Informe a chave do envio.",
}
TIPOS_VAZIOS = frozenset({"missing", "string_too_short", "string_type"})
TIPOS_LONGOS = frozenset({"string_too_long"})
GENERICA = "Confira este campo."
# O caractere nulo não aparece na tela, então o aviso diz o que fazer em vez de
# apontar a posição: apagar e digitar de novo resolve em qualquer um dos campos.
SEM_CARACTERE_NULO = "Esse texto tem um caractere inválido. Apague e digite de novo."


def _campo(local: Sequence[Any]) -> str:
    """O corpo inteiro inválido vem como ("body",), sem um campo para apontar."""
    return str(local[1]) if len(local) > 1 else ""


def _mensagem(campo: str, tipo: str) -> str:
    if tipo in TIPOS_VAZIOS:
        return PEDIDOS.get(campo, GENERICA)
    if tipo in TIPOS_LONGOS and campo in LIMITES:
        return f"Use no máximo {LIMITES[campo]} caracteres."
    if tipo == CARACTERE_NULO:
        return SEM_CARACTERE_NULO
    if tipo == "extra_forbidden":
        return "Campo não esperado neste envio."
    if campo == "email":
        return "Informe um e-mail válido, como nome@exemplo.com."
    if campo == "chave":
        return "Informe a chave do envio como UUID."
    return GENERICA


def descrever_erros(erros: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    """Um erro por campo, na ordem recebida, para a tela não repetir avisos."""
    descritos: dict[str, dict[str, str]] = {}

    for erro in erros:
        campo = _campo(erro.get("loc", ()))
        if campo in descritos:
            continue
        descritos[campo] = {
            "campo": campo,
            "mensagem": _mensagem(campo, str(erro.get("type", ""))),
        }

    return list(descritos.values())


def registrar_erros_de_validacao(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def responder_erros(
        pedido: Request, excecao: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            {"detail": DETALHE, "erros": descrever_erros(excecao.errors())},
            status_code=422,
        )
