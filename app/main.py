"""Ponto de entrada do Uvicorn: API JSON em /api e telas do React."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import roteador
from app.api.estaticos import diretorio_do_build, registrar_build_do_frontend
from app.config import ler_configuracao


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.configuracao = ler_configuracao()
    yield


app = FastAPI(title="Triagem de Atendimento", version="0.1.0", lifespan=lifespan)
app.include_router(roteador)


@app.get("/health", include_in_schema=False)
def verificar_processo() -> dict[str, str]:
    """Sonda de infraestrutura mantida desde a v0.1. A rota da API é /api/saude."""
    return {"status": "ok"}


app.state.telas_publicadas = registrar_build_do_frontend(app, diretorio_do_build())
