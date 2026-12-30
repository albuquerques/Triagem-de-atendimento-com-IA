"""Entrega do build do React no mesmo endereço da API.

No Docker o build fica em `frontend/dist`. Sem build publicado, apenas as rotas
JSON respondem, o que mantém o desenvolvimento com o servidor do Vite.

As telas entram por um tratador de 404, e não por uma rota coringa, para que as
rotas da API e suas variantes mantenham o mesmo comportamento com e sem build:
só um caminho que a API não reconhece cai no `index.html`.
"""

from os import environ
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[2]
BUILD_PADRAO = RAIZ_DO_PROJETO / "frontend" / "dist"
# Os três caminhos da documentação entram aqui junto com a API e os arquivos do
# build: eles **não são tela em ambiente nenhum**. Em `local` são a documentação
# de verdade, servida pelo próprio FastAPI; em `publicado` o FastAPI não os
# registra e eles têm de responder **404**, que é o que o contrato promete. Sem
# esta linha, com o build publicado — que é justamente o caso do Docker —, o
# tratador de 404 devolveria o `index.html` e o 404 viraria 200 com uma tela.
PREFIXOS_SEM_TELAS = ("/api", "/assets", "/docs", "/redoc", "/openapi.json")
METODOS_DE_LEITURA = frozenset({"GET", "HEAD"})


def diretorio_do_build() -> Path:
    configurado = environ.get("FRONTEND_BUILD")
    return Path(configurado).resolve() if configurado else BUILD_PADRAO


def _e_caminho_de_tela(caminho: str) -> bool:
    return not any(
        caminho == prefixo or caminho.startswith(f"{prefixo}/")
        for prefixo in PREFIXOS_SEM_TELAS
    )


def registrar_build_do_frontend(app: FastAPI, build: Path) -> bool:
    """Publica o build e devolve se havia telas para servir."""
    build = build.resolve()
    indice = build / "index.html"
    if not indice.is_file():
        return False

    ativos = build / "assets"
    if ativos.is_dir():
        app.mount("/assets", StaticFiles(directory=ativos), name="ativos")

    @app.exception_handler(404)
    async def entregar_telas(pedido: Request, excecao: HTTPException) -> Response:
        caminho = pedido.url.path
        if not _e_caminho_de_tela(caminho):
            return JSONResponse({"detail": excecao.detail}, status_code=404)

        # Uma tela só responde a navegação. Sem isto, um POST a um caminho da SPA
        # receberia 200 e HTML, em vez do erro que a API devolve.
        if pedido.method not in METODOS_DE_LEITURA:
            return JSONResponse(
                {"detail": "Method Not Allowed"},
                status_code=405,
                headers={"Allow": ", ".join(sorted(METODOS_DE_LEITURA))},
            )

        arquivo = (build / caminho.lstrip("/")).resolve()
        if arquivo.is_relative_to(build) and arquivo.is_file():
            return FileResponse(arquivo)

        return FileResponse(indice)

    return True
