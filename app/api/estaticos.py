"""Entrega do build do React no mesmo endereço da API.

No Docker o build fica em `frontend/dist`. Sem build publicado, apenas as rotas
JSON respondem, o que mantém o desenvolvimento com o servidor do Vite.
"""

from os import environ
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[2]
BUILD_PADRAO = RAIZ_DO_PROJETO / "frontend" / "dist"


def diretorio_do_build() -> Path:
    configurado = environ.get("FRONTEND_BUILD")
    return Path(configurado).resolve() if configurado else BUILD_PADRAO


def registrar_build_do_frontend(app: FastAPI, build: Path) -> bool:
    """Publica o build e devolve se havia telas para servir."""
    build = build.resolve()
    indice = build / "index.html"
    if not indice.is_file():
        return False

    ativos = build / "assets"
    if ativos.is_dir():
        app.mount("/assets", StaticFiles(directory=ativos), name="ativos")

    @app.get("/{caminho:path}", include_in_schema=False)
    def entregar_telas(caminho: str) -> FileResponse:
        if caminho == "api" or caminho.startswith("api/"):
            raise HTTPException(status_code=404, detail="Rota não encontrada.")

        arquivo = (build / caminho).resolve()
        if caminho and arquivo.is_relative_to(build) and arquivo.is_file():
            return FileResponse(arquivo)

        return FileResponse(indice)

    return True
