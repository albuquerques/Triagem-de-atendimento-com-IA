"""Ponto de entrada do Uvicorn para a base."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import ler_configuracao


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.configuracao = ler_configuracao()
    yield


app = FastAPI(title="Triagem de Atendimento", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}
