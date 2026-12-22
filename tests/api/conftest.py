"""Apoio para exercitar a API sem subir um servidor HTTP."""

from asyncio import run
from typing import Any

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response


def _requisitar(app: FastAPI, metodo: str, caminho: str, **kwargs: Any) -> Response:
    async def chamar() -> Response:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://teste"
        ) as cliente:
            return await cliente.request(metodo, caminho, **kwargs)

    return run(chamar())


@pytest.fixture
def requisitar():
    """Devolve uma função síncrona que faz uma requisição no app ASGI informado."""
    return _requisitar


@pytest.fixture
def pedir():
    """Atalho para GET, o verbo da maior parte dos testes."""

    def fazer_get(app: FastAPI, caminho: str, **kwargs: Any) -> Response:
        return _requisitar(app, "GET", caminho, **kwargs)

    return fazer_get
