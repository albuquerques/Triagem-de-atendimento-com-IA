"""Ponto de entrada do Uvicorn: API JSON em /api e telas do React."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import roteador
from app.api.dependencias import criar_fabrica_de_sessoes
from app.api.erros import registrar_erros_de_validacao
from app.api.estaticos import diretorio_do_build, registrar_build_do_frontend
from app.config import ler_configuracao
from app.db.conexao import criar_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.configuracao = ler_configuracao()
    engine = criar_engine()
    app.state.sessoes = criar_fabrica_de_sessoes(engine)
    try:
        yield
    finally:
        app.state.sessoes = None
        engine.dispose()


app = FastAPI(title="Triagem de Atendimento", version="0.1.0", lifespan=lifespan)
registrar_erros_de_validacao(app)
app.include_router(roteador)


@app.get("/health", include_in_schema=False)
def verificar_processo() -> dict[str, str]:
    """Sonda de infraestrutura mantida desde a v0.1. A rota da API é /api/saude."""
    return {"status": "ok"}


app.state.telas_publicadas = registrar_build_do_frontend(app, diretorio_do_build())
