"""As três rotas da sessão do painel: entrar, saber quem é e sair.

O corpo de cada uma está fixado em `docs/LOGIN.md`, e a T33 já o consumiu
enquanto esta rota não existia: `POST` recebe `{"usuario", "senha"}` e devolve
`{"usuario"}`, `GET` devolve o mesmo corpo, `DELETE` responde 204 sem corpo.

**O corpo do login nunca traz o token.** Ele vai só no cookie `HttpOnly`: o que
o 200 afirma é que existe sessão, e o nome vem junto porque o painel mostra quem
está logado.

A ordem do login é a do contrato e não pode ser trocada: **o limite é conferido
antes do `scrypt`**. Ao contrário, a tentativa barrada ainda pagaria os 32 MiB da
derivação, e o limite deixaria de ser defesa para virar o próprio ataque.
"""

from fastapi import HTTPException, Request, Response, status

from app.api.acesso import (
    NOME_DO_COOKIE,
    ConfiguracaoDaApi,
    UsuarioDaSessao,
    apagar_cookie,
    endereco_do_pedido,
    gravar_cookie,
)
from app.api.dependencias import SessaoDaApi
from app.api.esquemas import Credenciais, SessaoDoPainel
from app.api.roteadores import aberto, painel
from app.autenticacao.limites import (
    Bloqueio,
    descartar,
    reservar_tentativa_de_login,
)
from app.autenticacao.senha import (
    ESPERA_MAXIMA_SEGUNDOS,
    MuitasVerificacoes,
    SenhaInvalida,
    conferir,
    conferir_tamanho,
    gastar_verificacao_descartavel,
)
from app.autenticacao.sessoes import abrir, apagar_vencidas, fechar
from app.autenticacao.usuarios import NomeInvalido, buscar, conferir_nome

# Usuário inexistente e senha errada têm a **mesma** resposta, de propósito: um
# corpo que os distinguisse entregaria de graça quais nomes existem.
CREDENCIAL_RECUSADA = "Usuário ou senha incorretos."
MUITAS_TENTATIVAS = (
    "Muitas tentativas de entrada neste usuário ou a partir deste endereço."
)
SENHAS_DEMAIS = (
    "O servidor está conferindo outras senhas no momento. Tente de novo em instantes."
)

def _recusar_credencial() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, CREDENCIAL_RECUSADA)


def _pedir_espera(codigo: int, detalhe: str, segundos: int) -> HTTPException:
    """O 429 e o 503 dizem **quanto** esperar, e não só que não deu.

    São esperas por motivos diferentes — uma é o limite de tentativas, a outra é
    memória —, e a tela diz coisas diferentes para cada uma. Sem o `Retry-After`
    ela teria de inventar um número.
    """
    return HTTPException(codigo, detalhe, headers={"Retry-After": str(segundos)})


def _credencial_utilizavel(usuario: str, senha: str) -> bool:
    """Recusa o que não chega a ser credencial **antes** de banco ou `scrypt`.

    São duas conferências, e as duas acontecem aqui, no começo:

    **Tamanho.** O `scrypt` deriva sobre a senha inteira: um campo sem teto
    deixaria mandar megabytes e cobrar o custo deles do servidor, ainda por cima
    por dentro do semáforo.

    **Caractere nulo no nome.** O PostgreSQL recusa `\x00` em `text`, e o nome
    entra na tabela dos contadores antes de qualquer outra coisa — sem esta
    conferência a requisição morreria com 500 no meio da consulta. E um 500 ali
    não é só feiura: ele é uma resposta **diferente** do 401 que todo mundo
    recebe, então viraria um jeito de distinguir o que o contrato quer
    indistinguível.

    A senha não passa pela mesma peneira, de propósito: ela não é gravada em
    lugar nenhum — é derivada e comparada —, então não há consulta para
    derrubar. Recusá-la aqui tiraria de alguém uma senha que o servidor aceita,
    e isso é inventar validação onde não há problema. Os campos do formulário
    público também ficam de fora: lá o esquema já recusa o nulo com 422, antes
    do banco.

    A recusa é o mesmo 401 de credencial. Dizer "senha comprida demais" ou
    "caractere inválido" contaria quais regras o servidor aplica a quem ainda
    não entrou.
    """
    if "\x00" in usuario:
        return False
    try:
        conferir_nome(usuario)
        conferir_tamanho(senha)
    except (NomeInvalido, SenhaInvalida):
        return False
    return True


@aberto.post("/sessao")
def entrar(
    dados: Credenciais,
    pedido: Request,
    resposta: Response,
    sessao: SessaoDaApi,
    configuracao: ConfiguracaoDaApi,
) -> SessaoDoPainel:
    """Confere a senha e abre a sessão, nesta ordem: limite, `scrypt`, cookie.

    A tentativa é **registrada antes** da derivação, em transação própria e
    curta: conferir, derivar e só então registrar deixaria doze tentativas
    simultâneas passarem por um limite de cinco, porque as doze leriam o contador
    antes de a primeira escrever. Quem acerta a senha tem a tentativa descartada,
    então acertar não consome o orçamento de quem erra.
    """
    nome = dados.usuario.strip()
    if not _credencial_utilizavel(nome, dados.senha):
        raise _recusar_credencial()

    reserva = reservar_tentativa_de_login(
        sessao,
        usuario=nome,
        endereco=endereco_do_pedido(pedido, configuracao),
        teto_usuario_ip=configuracao.login_falhas_por_usuario_ip,
        teto_ip=configuracao.login_falhas_por_ip,
        janela_minutos=configuracao.login_janela_minutos,
    )
    if isinstance(reserva, Bloqueio):
        raise _pedir_espera(
            status.HTTP_429_TOO_MANY_REQUESTS,
            MUITAS_TENTATIVAS,
            reserva.espera_segundos,
        )

    # Depois de reservar, nunca antes: a reserva fecha a própria transação e
    # expira os objetos já carregados, então buscar antes custaria um refresh à
    # toa.
    usuario = buscar(sessao, nome)
    try:
        if usuario is None:
            # O mesmo custo de tempo de uma verificação de verdade. Sem isto, a
            # diferença entre "senha errada" e "usuário inexistente" diria quais
            # nomes existem — e ela passa pelo semáforo, senão seria a porta que
            # o semáforo acabou de fechar.
            gastar_verificacao_descartavel()
            raise _recusar_credencial()
        if not conferir(dados.senha, usuario.senha_hash):
            raise _recusar_credencial()
    except MuitasVerificacoes as erro:
        # Não é login errado: a senha nem chegou a ser conferida. A tentativa sai
        # da contagem, senão a fila do semáforo gastaria o orçamento de quem
        # nunca digitou nada errado.
        descartar(sessao, reserva)
        sessao.commit()
        raise _pedir_espera(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            SENHAS_DEMAIS,
            max(1, round(ESPERA_MAXIMA_SEGUNDOS)),
        ) from erro

    # Uma escrita só: a tentativa sai da contagem, as sessões vencidas somem e a
    # nova nasce. O login é a hora certa da limpeza — já há escrita na tabela, e
    # nenhuma tarefa agendada precisa existir só para isso.
    descartar(sessao, reserva)
    apagar_vencidas(sessao)
    aberta = abrir(
        sessao, usuario, validade_horas=configuracao.sessao_validade_horas
    )
    sessao.commit()

    gravar_cookie(resposta, aberta, configuracao)
    return SessaoDoPainel(usuario=aberta.usuario)


@painel.get("/sessao")
def quem_esta_na_sessao(usuario: UsuarioDaSessao) -> SessaoDoPainel:
    """Quem está na sessão. É o que a tela consulta ao abrir.

    Responde **401 quando não há sessão**, e não 200 com um corpo vazio: a tela
    já trata 401 por causa de todas as outras rotas do painel, e dar a esta um
    comportamento próprio seria um segundo caminho para a mesma pergunta.
    """
    return SessaoDoPainel(usuario=usuario.nome)


@painel.delete(
    "/sessao", status_code=status.HTTP_204_NO_CONTENT, response_model=None
)
def sair(
    pedido: Request,
    sessao: SessaoDaApi,
    configuracao: ConfiguracaoDaApi,
    usuario: UsuarioDaSessao,
) -> Response:
    """Sair **apaga a linha**, em vez de marcá-la vencida.

    O que não existe não volta a valer por engano: o mesmo cookie para de
    funcionar na requisição seguinte. O cookie também é apagado do navegador, que
    é só não deixá-lo mandar um token morto daqui em diante.
    """
    token = pedido.cookies.get(NOME_DO_COOKIE, "")
    fechar(sessao, token)
    sessao.commit()

    resposta = Response(status_code=status.HTTP_204_NO_CONTENT)
    apagar_cookie(resposta, configuracao)
    return resposta
