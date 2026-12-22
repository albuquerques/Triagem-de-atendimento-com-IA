"""Apoio para exercitar a API sem subir um servidor HTTP."""

from asyncio import run
from typing import Any

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response


@pytest.fixture
def pedir():
    """Devolve uma função síncrona que faz um GET no app ASGI informado."""

    def fazer_get(app: FastAPI, caminho: str, **kwargs: Any) -> Response:
        async def chamar() -> Response:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://teste"
            ) as cliente:
                return await cliente.get(caminho, **kwargs)

        return run(chamar())

    return fazer_get
