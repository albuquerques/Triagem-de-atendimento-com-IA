"""Rotas JSON da API. Todas ficam sob o prefixo /api."""

from fastapi import APIRouter

roteador = APIRouter(prefix="/api")


@roteador.get("/saude")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}
