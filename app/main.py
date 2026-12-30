"""Ponto de entrada do Uvicorn: API JSON em /api e telas do React.

O app nasce de uma fábrica porque três decisões precisam estar tomadas **antes**
de o FastAPI existir: se `/docs`, `/redoc` e `/openapi.json` sobem, se a lista de
origens permitidas está preenchida quando o sistema está publicado, e se este
processo é a demonstração. Tomadas depois, a primeira não teria como desligar, a
segunda só apareceria na primeira requisição — com o sistema já no ar — e a
terceira deixaria a recusa de escrita entrar depois de a primeira escrita passar.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import roteador
from app.api.acesso import origens_permitidas, registrar_cache_do_painel
from app.api.dependencias import criar_fabrica_de_sessoes
from app.api.erros import registrar_erros_de_validacao
from app.api.estaticos import diretorio_do_build, registrar_build_do_frontend
from app.config import Configuracao, ler_configuracao
from app.db.conexao import criar_engine
from app.demonstracao.api import registrar_recusa_de_escrita
from app.demonstracao.banco import (
    criar_engine_demonstracao,
    url_demonstracao,
    validar_banco_demonstracao,
)

NOME = "Encaminha"
VERSAO = "0.1.0"


def criar_app(configuracao: Configuracao) -> FastAPI:
    """Monta o app para um ambiente.

    `AMBIENTE=publicado` desliga a documentação: `/docs`, `/redoc` e
    `/openapi.json` publicam o desenho inteiro da API, rota por rota e campo a
    campo. Desligar é melhor que proteger com sessão — uma rota que não existe
    não tem como ter falha de autorização. Em `local` elas continuam ligadas,
    porque é com elas que se lê a API enquanto se trabalha.
    """
    # Levanta aqui, na subida, quando `publicado` chega sem origens: um padrão
    # permissivo que sobrevivesse à publicação seria pior que nenhuma
    # conferência, porque pareceria que há uma.
    origens_permitidas(configuracao)

    # A variável é conferida já aqui para o engano aparecer antes de qualquer
    # requisição. A conferência que vale mesmo — a identidade do banco — é na
    # subida, logo abaixo, porque só ela precisa de conexão.
    if configuracao.modo_demonstracao:
        url_demonstracao()

    ligada = configuracao.documentacao_ligada

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.configuracao = configuracao
        if configuracao.modo_demonstracao:
            # A demonstração abre **apenas** a `DEMONSTRACAO_DATABASE_URL`, e só
            # depois de o banco se identificar como de demonstração. Levantar
            # aqui derruba a subida do processo, que é o ponto: sem esta trava,
            # `MODO_DEMONSTRACAO` ligado por engano no serviço de sempre abriria
            # o painel real, com dados reais, sem login. Com ela, o engano vira
            # um processo que não inicia.
            engine = criar_engine_demonstracao()
            try:
                with engine.connect() as conexao:
                    validar_banco_demonstracao(conexao)
            except Exception:
                # Um processo que se recusa a subir não pode deixar conexão
                # aberta para trás: ela segura o banco e esconde o motivo da
                # recusa atrás de um segundo erro.
                engine.dispose()
                raise
        else:
            engine = criar_engine()
        app.state.sessoes = criar_fabrica_de_sessoes(engine)
        try:
            yield
        finally:
            app.state.sessoes = None
            engine.dispose()

    app = FastAPI(
        title=NOME,
        version=VERSAO,
        lifespan=lifespan,
        docs_url="/docs" if ligada else None,
        redoc_url="/redoc" if ligada else None,
        openapi_url="/openapi.json" if ligada else None,
    )
    # A configuração também entra no estado desde já: o `lifespan` só roda quando
    # o servidor sobe, e os testes montam o app sem subir servidor nenhum.
    app.state.configuracao = configuracao

    registrar_erros_de_validacao(app)
    registrar_cache_do_painel(app)
    if configuracao.modo_demonstracao:
        registrar_recusa_de_escrita(app)
    app.include_router(roteador)

    @app.get("/health", include_in_schema=False)
    def verificar_processo() -> dict[str, str]:
        """Sonda de infraestrutura mantida desde a v0.1. A da API é /api/saude."""
        return {"status": "ok"}

    app.state.telas_publicadas = registrar_build_do_frontend(app, diretorio_do_build())
    return app


app = criar_app(ler_configuracao())
