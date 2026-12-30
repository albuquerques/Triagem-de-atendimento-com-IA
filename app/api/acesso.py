"""Quem pode chamar cada rota: a sessão, o `Origin` e o endereço de quem chamou.

As três conferências moram aqui, fora das rotas, porque **quem decide é o
servidor, nunca a tela**: esconder um botão não protege a rota que está atrás
dele, e uma conferência repetida tela a tela seria esquecida na próxima rota.

O painel inteiro entra por um roteador com estas dependências penduradas, então
uma rota nova nasce protegida em vez de nascer esquecida. É isso que
`tests/api/test_sessao.py` cobra enumerando as rotas a partir do próprio
roteador.
"""

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status

from app.api.dependencias import SessaoDaApi
from app.autenticacao.sessoes import SessaoAberta, usuario_da_sessao
from app.config import Configuracao
from app.db.modelos import Usuario
from app.demonstracao.api import usuario_ficticio

NOME_DO_COOKIE = "sessao"

SEM_SESSAO = "Sessão ausente ou expirada."
ORIGEM_RECUSADA = "Origem não permitida."
PUBLICADO_SEM_ORIGENS = (
    "Com AMBIENTE=publicado, ORIGENS_PERMITIDAS é obrigatória:"
    " um padrão permissivo que sobrevivesse à publicação seria pior que"
    " nenhuma conferência, porque pareceria que há uma."
)

# As respostas do painel trazem dados de cliente. Sem isto elas ficariam no cache
# do navegador depois de alguém sair, e a tela seguinte abriria a fila de quem
# saiu.
SEM_CACHE = {"Cache-Control": "no-store"}

# O `SameSite=Lax` já barra o POST forjado de outro site; esta é a segunda
# tranca, e vale também quando a API e a tela saem do mesmo endereço, que é
# exatamente quando o `SameSite` não ajuda.
METODOS_QUE_ESCREVEM = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# O padrão do ambiente local: a máquina de quem desenvolve, em qualquer porta.
MAQUINAS_LOCAIS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})
ESQUEMAS_LOCAIS = frozenset({"http", "https"})


def configuracao_do_app(pedido: Request) -> Configuracao:
    """A configuração que o ciclo de vida do app preparou."""
    configuracao: Configuracao | None = getattr(
        pedido.app.state, "configuracao", None
    )
    if configuracao is None:
        raise RuntimeError("O ciclo de vida do app não preparou a configuração.")
    return configuracao


ConfiguracaoDaApi = Annotated[Configuracao, Depends(configuracao_do_app)]


def endereco_do_pedido(pedido: Request, configuracao: Configuracao) -> str:
    """De onde veio a requisição, para o balde do limite.

    O `X-Forwarded-For` só é lido com `PROXY_CONFIAVEL`. Sem ele o cabeçalho é
    **ignorado por completo**: qualquer um pode mandá-lo, e aceitá-lo sempre
    daria a cada requisição um balde novo — o limite viraria enfeite.

    Com proxy, vale o **último** endereço da lista, nunca o primeiro. A lista
    cresce pela direita: cada proxy acrescenta ao fim o endereço de quem falou
    com ele, então o último foi escrito pelo nosso proxy e tudo que vem antes é
    texto que o cliente mandou. Ler o primeiro é o mesmo que acreditar no
    cliente: doze tentativas com um endereço forjado diferente a cada vez
    ganhariam doze baldes e passariam pelo limite de cinco.

    **`PROXY_CONFIAVEL` significa exatamente um proxy à frente, e a API não
    alcançável por fora dele.** São as duas condições que fazem a regra do
    último elemento valer. Com dois proxies, o último da lista passa a ser o
    primeiro proxy, e não o cliente. E se a API puder ser chamada direto, quem
    chamar assim é o único a escrever o cabeçalho: não há proxy acrescentando
    nada ao fim, e o endereço forjado vira o último. Nenhuma regra de leitura
    distingue esse caso — quem o fecha é a rede, não o código.

    O cabeçalho pode chegar **repetido**, e `get` devolveria só a primeira
    ocorrência — quem mandasse dois escolheria qual seria lido. `getlist` junta
    todas na ordem em que chegaram, que é a ordem em que a lista cresceu.
    """
    if configuracao.proxy_confiavel:
        enderecos = [
            parte.strip()
            for cabecalho in pedido.headers.getlist("x-forwarded-for")
            for parte in cabecalho.split(",")
            if parte.strip()
        ]
        if enderecos:
            return enderecos[-1]
    return pedido.client.host if pedido.client else ""


def origens_permitidas(configuracao: Configuracao) -> tuple[str, ...]:
    """A lista configurada, conferida na subida do processo.

    Em `publicado` ela é obrigatória, e o processo não sobe sem ela. Em `local`
    uma lista vazia significa o padrão de `_origem_local`.
    """
    if configuracao.origens_permitidas:
        return configuracao.origens_permitidas
    if configuracao.ambiente == "publicado":
        raise RuntimeError(PUBLICADO_SEM_ORIGENS)
    return ()


def _origem_local(origem: str) -> bool:
    """`http://localhost:5278` e companhia, que é o que o Vite manda.

    O Vite encaminha `/api` ao FastAPI com `changeOrigin: false`, então o
    `Origin` que chega não é o da API: é o do servidor dele, em uma porta que
    muda por worktree. Uma lista que só conhecesse o endereço da API responderia
    403 em todo login local, e isso pareceria defeito da tela.
    """
    partes = urlsplit(origem)
    return partes.scheme in ESQUEMAS_LOCAIS and partes.hostname in MAQUINAS_LOCAIS


def origem_aceita(origem: str | None, configuracao: Configuracao) -> bool:
    """Sem `Origin`, ou com um que não está na lista, a resposta é não."""
    if not origem:
        return False
    permitidas = origens_permitidas(configuracao)
    if permitidas:
        return origem in permitidas
    return _origem_local(origem)


def conferir_origem(pedido: Request) -> None:
    """Toda escrita precisa de um `Origin` da lista; sem ele ou com outro, 403.

    Vale **mesmo com sessão válida**: é disso que se trata. A leitura passa
    direto, porque o que se barra aqui é o efeito de um pedido forjado, não a
    consulta — e é por isso que a configuração é lida aqui dentro, e não como
    dependência: uma sonda que só lê não tem por que exigir que ela exista.
    """
    if pedido.method not in METODOS_QUE_ESCREVEM:
        return
    if not origem_aceita(pedido.headers.get("Origin"), configuracao_do_app(pedido)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, ORIGEM_RECUSADA)


def exigir_sessao(
    pedido: Request, resposta: Response, sessao: SessaoDaApi
) -> Usuario:
    """O portão das rotas do painel: sem sessão válida, 401.

    Quem decide a validade é a tabela, não o cookie: `expira_em` é conferido em
    toda requisição, e uma sessão vencida responde 401 ainda que o navegador não
    tenha descartado o cookie.
    """
    # A marca diz ao middleware que esta resposta é de rota do painel, inclusive
    # quando ela for o 401 logo abaixo.
    pedido.state.rota_do_painel = True

    # Na demonstração o painel abre sem login. O desvio é aqui, no portão, e não
    # em cada rota: assim uma rota nova nasce com o mesmo comportamento das
    # outras, e o que a demonstração muda fica em um lugar só. A escrita
    # continua recusada — quem a recusa é o middleware de `app/demonstracao`.
    if configuracao_do_app(pedido).modo_demonstracao:
        resposta.headers["Cache-Control"] = "no-store"
        return usuario_ficticio()

    token = pedido.cookies.get(NOME_DO_COOKIE)
    usuario = usuario_da_sessao(sessao, token) if token else None
    if usuario is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, SEM_SESSAO, headers=SEM_CACHE)

    resposta.headers["Cache-Control"] = "no-store"
    return usuario


UsuarioDaSessao = Annotated[Usuario, Depends(exigir_sessao)]


def registrar_cache_do_painel(app: FastAPI) -> None:
    """Põe `Cache-Control: no-store` em toda resposta de rota do painel.

    No middleware, e não em cada rota, porque o 404 e o 409 de dentro delas
    também carregam dado de cliente — e porque uma rota nova não pode depender
    de alguém lembrar do cabeçalho.
    """

    @app.middleware("http")
    async def nao_guardar(pedido: Request, seguir):
        resposta = await seguir(pedido)
        if getattr(pedido.state, "rota_do_painel", False):
            resposta.headers["Cache-Control"] = "no-store"
        return resposta


def gravar_cookie(
    resposta: Response, aberta: SessaoAberta, configuracao: Configuracao
) -> None:
    """O cookie do token, com os atributos do contrato.

    `HttpOnly` para um XSS não levar o token embora, `SameSite=Lax` para ele não
    acompanhar requisição cross-site, `Secure` fora do ambiente local — em
    `http://localhost` o navegador recusaria o cookie com `Secure` — e `Max-Age`
    igual à validade da linha, para o navegador descartar sozinho um token que o
    servidor já não aceitaria.
    """
    resposta.set_cookie(
        NOME_DO_COOKIE,
        aberta.token,
        max_age=configuracao.sessao_validade_horas * 3600,
        httponly=True,
        samesite="lax",
        secure=configuracao.cookie_seguro,
        path="/",
    )


def apagar_cookie(resposta: Response, configuracao: Configuracao) -> None:
    """Tira o cookie do navegador depois que a linha já foi apagada.

    A linha é o que decide, e ela some no `DELETE`; apagar o cookie é só não
    deixar o navegador mandar um token morto em toda requisição seguinte.
    """
    resposta.delete_cookie(
        NOME_DO_COOKIE,
        httponly=True,
        samesite="lax",
        secure=configuracao.cookie_seguro,
        path="/",
    )
