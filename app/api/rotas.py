"""Rotas JSON da API. Todas ficam sob o prefixo /api.

Cada rota é declarada em um dos dois roteadores de `app/api/roteadores.py`: o
`aberto`, das três que vivem sem sessão, e o `painel`, que carrega o portão. A
escolha do grupo é a própria declaração — não há como declarar uma rota do
painel sem ela ficar protegida.
"""

from collections.abc import Sequence
from datetime import datetime
from enum import IntEnum
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, Query, Request, Response, status
from sqlalchemy import func, insert, literal, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.acesso import ConfiguracaoDaApi, endereco_do_pedido
from app.api.consultas import (
    artigos_do_painel,
    contagens_do_painel,
    mensagem_em_conversa,
    ticket_detalhado,
    tickets_do_painel,
)
from app.api.dependencias import SessaoDaApi
from app.api.esquemas import (
    Ambiente,
    ArtigoDoPainel,
    ArtigoEnviado,
    ContagensDoPainel,
    FiltrosDoPainel,
    IndicadoresDoPainel,
    MensagemDaConversa,
    NovaClassificacao,
    NovaMensagem,
    NovoTicket,
    TicketCriado,
    TicketDaLista,
    TicketDetalhado,
)
from app.api.indicadores import calcular_indicadores
from app.api.roteadores import aberto, painel
from app.autenticacao.limites import Bloqueio, reservar_tentativa_de_formulario
from app.db.modelos import (
    Artigo,
    ArtigoDaClassificacao,
    Classificacao,
    Mensagem,
    Ticket,
)
from app.formatos import (
    AutorMensagem,
    CanalTicket,
    EstadoDeEnvio,
    OrigemClassificacao,
    StatusTicket,
)


class PeriodoIndicadores(IntEnum):
    SEMANA = 7
    MES = 30
    TRIMESTRE = 90


TICKET_AUSENTE = "Ticket não encontrado."
TICKETS_DEMAIS = (
    "Muitas mensagens enviadas deste endereço. Aguarde um pouco antes de mandar outra."
)
ARTIGO_AUSENTE = "Artigo não encontrado."
MENSAGEM_AUSENTE = "Mensagem não encontrada neste ticket."
RESOLVER_SO_CLASSIFICADO = "Só um ticket classificado pode ser marcado como resolvido."
CANAL_SEM_ENVIO = (
    "Este ticket veio do formulário, que não recebe resposta pelo sistema."
    " Use “Responder por e-mail”."
)
TICKET_RESOLVIDO = "Este ticket está resolvido. Reabra o ticket para responder."
CHAVE_DE_OUTRO_TICKET = "Esta chave de envio já foi usada em outro ticket."
REENVIO_SO_DE_FALHA = "Só uma mensagem que falhou pode ser reenviada."
CHAT_COM_TICKET_ABERTO = (
    "A conversa deste cliente já tem o ticket {outro} aberto."
    " Resolva esse ticket antes de reabrir este."
)
CHAT_REABERTO_AO_MESMO_TEMPO = (
    "A conversa deste cliente acabou de abrir outro ticket."
    " Atualize a lista para ver qual é."
)


def _ticket_para_mudanca(sessao: Session, ticket_id: int) -> Ticket:
    """Carrega o ticket com trava de linha, para a mudança não cruzar com o worker.

    O worker conclui a reserva conferindo o estado do ticket na mesma transação. A
    trava faz as duas atualizações acontecerem uma depois da outra, em vez de uma
    sobrescrever a leitura da outra.
    """
    ticket = sessao.get(Ticket, ticket_id, with_for_update=True)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, TICKET_AUSENTE)
    return ticket


def _detalhe(sessao: Session, ticket_id: int) -> TicketDetalhado:
    detalhe = ticket_detalhado(sessao, ticket_id)
    if detalhe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, TICKET_AUSENTE)
    return detalhe


def _agora(sessao: Session) -> datetime:
    """Hora do banco, a mesma origem dos valores que o esquema preenche sozinho."""
    return sessao.scalar(select(func.now()))


def _conferir_chat_sem_outro_aberto(sessao: Session, ticket: Ticket) -> None:
    """Recusa a reabertura quando o chat já tem outro ticket aberto."""
    if ticket.telegram_chat_id is None or ticket.resolvido_em is None:
        return

    outro = sessao.scalar(
        select(Ticket.id)
        .where(
            Ticket.telegram_chat_id == ticket.telegram_chat_id,
            Ticket.resolvido_em.is_(None),
            Ticket.id != ticket.id,
        )
        .limit(1)
    )
    if outro is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, CHAT_COM_TICKET_ABERTO.format(outro=outro)
        )


def _mensagem_pela_chave(sessao: Session, chave: UUID) -> Mensagem | None:
    return sessao.scalar(select(Mensagem).where(Mensagem.chave_envio == chave))


def _mensagem_ja_gravada(
    gravada: Mensagem, ticket_id: int, resposta: Response
) -> MensagemDaConversa:
    """Devolve a mensagem que a chave já identifica, sem gravar nada de novo."""
    if gravada.ticket_id != ticket_id:
        raise HTTPException(status.HTTP_409_CONFLICT, CHAVE_DE_OUTRO_TICKET)

    resposta.status_code = status.HTTP_200_OK
    return mensagem_em_conversa(gravada)


@aberto.get("/saude")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}


@aberto.get("/ambiente")
def descrever_ambiente(configuracao: ConfiguracaoDaApi) -> Ambiente:
    """Diz à tela se este processo é a demonstração.

    Aberta, sem sessão: o aviso precisa aparecer no formulário público e na tela
    de entrada, que existem antes de qualquer login. Não conta mais nada sobre o
    ambiente — `AMBIENTE`, origens e proxy são assunto do servidor, e publicá-los
    seria contar a quem está de fora como o sistema está montado.
    """
    return Ambiente(demonstracao=configuracao.modo_demonstracao)


@aberto.post("/tickets", status_code=status.HTTP_201_CREATED)
def criar_ticket(
    dados: NovoTicket,
    pedido: Request,
    sessao: SessaoDaApi,
    configuracao: ConfiguracaoDaApi,
) -> TicketCriado:
    """Grava o ticket como pendente e confirma o envio.

    A classificação fica a cargo do worker, que lê a fila depois. Por isso a
    confirmação não chama a IA e não muda se ela estiver indisponível.

    O canal é público e por isso tem **limite por IP**: o contador é o mesmo do
    login, com o endereço em hash. Ele é conferido antes de gravar — um ticket
    recusado não é ticket —, e **o ticket continua sendo salvo antes de qualquer
    chamada à IA**, que é a garantia da v1.
    """
    reserva = reservar_tentativa_de_formulario(
        sessao,
        endereco=endereco_do_pedido(pedido, configuracao),
        teto=configuracao.formulario_tickets_por_ip,
        janela_minutos=configuracao.formulario_janela_minutos,
    )
    if isinstance(reserva, Bloqueio):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            TICKETS_DEMAIS,
            headers={"Retry-After": str(reserva.espera_segundos)},
        )

    ticket = Ticket(nome=dados.nome, email=dados.email, mensagem=dados.mensagem)
    sessao.add(ticket)
    sessao.flush()
    # Lê o status e a data que o banco preencheu, para confirmar o que ficou gravado.
    sessao.refresh(ticket)
    # A conversa de todo ticket começa pela mensagem que o criou, com a data do
    # ticket: é o que a migração fez com os tickets antigos.
    sessao.add(
        Mensagem(
            ticket_id=ticket.id,
            autor=AutorMensagem.CLIENTE,
            texto=ticket.mensagem,
            criado_em=ticket.criado_em,
        )
    )
    sessao.commit()
    return TicketCriado.model_validate(ticket)


@painel.get("/tickets")
def listar_tickets(
    filtros: Annotated[FiltrosDoPainel, Query()], sessao: SessaoDaApi
) -> Sequence[TicketDaLista]:
    """Lista os tickets do painel no recorte pedido.

    Sem filtro de resolução, a lista traz só os abertos, que são os tickets com
    `resolvido_em` nulo. Os filtros se combinam.
    """
    return tickets_do_painel(sessao, filtros)


@painel.get("/contagens")
def contar_tickets(sessao: SessaoDaApi) -> ContagensDoPainel:
    """Quantos tickets há em cada visão do menu.

    Fica fora de `/tickets` porque não é um recorte da lista: o menu precisa dos
    três números juntos, inclusive os das visões que não estão abertas.
    """
    return contagens_do_painel(sessao)


@painel.get("/indicadores")
def obter_indicadores(
    sessao: SessaoDaApi,
    periodo: Annotated[PeriodoIndicadores, Query()] = PeriodoIndicadores.MES,
) -> IndicadoresDoPainel:
    """Indicadores de atendimento no período, incluindo o dia de hoje."""
    return calcular_indicadores(sessao, periodo.value)


@painel.get("/tickets/{ticket_id}")
def obter_ticket(ticket_id: int, sessao: SessaoDaApi) -> TicketDetalhado:
    """Detalhe do ticket, com a mensagem inteira e a classificação vigente."""
    return _detalhe(sessao, ticket_id)


def _classificacao_anterior(sessao: Session, ticket_id: int) -> Classificacao | None:
    """A classificação vigente do ticket, antes de a correção entrar."""
    return sessao.scalar(
        select(Classificacao)
        .where(Classificacao.ticket_id == ticket_id)
        .order_by(Classificacao.id.desc())
        .limit(1)
    )


def _mantem_a_resposta(anterior: Classificacao | None, resposta: str | None) -> bool:
    """Diz se a correção conserva, palavra por palavra, a resposta de antes.

    Só então as regras continuam valendo: foram elas que sustentaram aquele
    texto. Uma resposta reescrita, ou apagada, já não vem delas.
    """
    return (
        anterior is not None
        and resposta is not None
        and anterior.resposta_sugerida == resposta
    )


def _herdar_regras(sessao: Session, anterior_id: int, nova_id: int) -> None:
    """Copia para a nova classificação as regras que a anterior usou.

    A cópia é do que está gravado, não do artigo de hoje, então o texto da época
    atravessa a correção intacto. O `ORDER BY` preserva a ordem em que as regras
    foram oferecidas à IA.
    """
    sessao.execute(
        insert(ArtigoDaClassificacao).from_select(
            ["classificacao_id", "artigo_id", "titulo", "conteudo"],
            select(
                literal(nova_id),
                ArtigoDaClassificacao.artigo_id,
                ArtigoDaClassificacao.titulo,
                ArtigoDaClassificacao.conteudo,
            )
            .where(ArtigoDaClassificacao.classificacao_id == anterior_id)
            .order_by(ArtigoDaClassificacao.id),
        )
    )


@painel.post("/tickets/{ticket_id}/classificacao", status_code=status.HTTP_201_CREATED)
def classificar_ticket(
    ticket_id: int, dados: NovaClassificacao, sessao: SessaoDaApi
) -> TicketDetalhado:
    """Grava a classificação manual ou a correção e devolve o detalhe atualizado.

    A classificação com origem `manual` e o status `classificado` entram na mesma
    transação: um único commit, para o ticket nunca aparecer classificado sem a
    classificação correspondente, nem o contrário. As regras herdadas entram no
    mesmo commit, pelo mesmo motivo.

    Uma correção que conserva a resposta sugerida leva junto as regras da
    classificação anterior. Corrigir só a categoria não muda o texto que a IA
    escreveu, e aquele texto continua vindo das mesmas regras: sem isto, o
    detalhe passaria a dizer que nenhuma regra da empresa foi usada logo depois
    de uma correção que nem tocou na resposta.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)
    anterior = _classificacao_anterior(sessao, ticket.id)
    classificacao = Classificacao(
        ticket_id=ticket.id,
        origem=OrigemClassificacao.MANUAL,
        **dados.model_dump(),
    )
    sessao.add(classificacao)
    ticket.status = StatusTicket.CLASSIFICADO
    if _mantem_a_resposta(anterior, dados.resposta_sugerida):
        # O id da nova classificação só existe depois do flush, e a cópia
        # precisa dele.
        sessao.flush()
        _herdar_regras(sessao, anterior.id, classificacao.id)
    sessao.commit()
    return _detalhe(sessao, ticket_id)


@painel.post("/tickets/{ticket_id}/resolucao")
def resolver_ticket(ticket_id: int, sessao: SessaoDaApi) -> TicketDetalhado:
    """Marca o ticket como resolvido preenchendo `resolvido_em`.

    Só vale para ticket classificado, como a restrição do banco exige. Um ticket
    já resolvido mantém a data da primeira resolução, para um clique repetido não
    reescrever o histórico.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)
    if ticket.status != StatusTicket.CLASSIFICADO:
        raise HTTPException(status.HTTP_409_CONFLICT, RESOLVER_SO_CLASSIFICADO)

    if ticket.resolvido_em is None:
        ticket.resolvido_em = _agora(sessao)
    sessao.commit()
    return _detalhe(sessao, ticket_id)


@painel.delete("/tickets/{ticket_id}/resolucao")
def reabrir_ticket(ticket_id: int, sessao: SessaoDaApi) -> TicketDetalhado:
    """Reabre o ticket deixando `resolvido_em` nulo e mantendo o status da triagem.

    Reabrir um ticket que já está aberto não muda nada e devolve o mesmo detalhe,
    para a tela não precisar adivinhar o estado antes de agir.

    Uma conversa do Telegram tem um só ticket aberto, então reabrir um ticket
    cujo chat já voltou a falar devolve 409 dizendo qual é o outro ticket.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)
    _conferir_chat_sem_outro_aberto(sessao, ticket)
    ticket.resolvido_em = None
    try:
        sessao.commit()
    except IntegrityError as erro:
        # Rede de segurança: duas reaberturas ao mesmo tempo passam pela conferência
        # acima e só se encontram no índice único.
        sessao.rollback()
        if "ux_tickets_chat_aberto" not in str(erro.orig):
            raise
        raise HTTPException(
            status.HTTP_409_CONFLICT, CHAT_REABERTO_AO_MESMO_TEMPO
        ) from erro
    return _detalhe(sessao, ticket_id)


@painel.post("/tickets/{ticket_id}/mensagens", status_code=status.HTTP_201_CREATED)
def enviar_mensagem(
    ticket_id: int, dados: NovaMensagem, resposta: Response, sessao: SessaoDaApi
) -> MensagemDaConversa:
    """Grava a resposta do atendente como pendente de envio.

    A API nunca fala com o Telegram: ela só deixa a mensagem na fila, e quem
    entrega é o processo do Telegram. Assim a tela recebe a confirmação na hora,
    e uma indisponibilidade do Telegram não faz a resposta se perder.

    A chave do envio é conferida antes de tudo: repetir a chave devolve a mesma
    mensagem com 200, mesmo que o ticket já tenha sido resolvido depois. É o que
    faz um clique repetido, ou um reenvio da tela após uma queda de rede, não
    virar duas respostas para o cliente.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)

    gravada = _mensagem_pela_chave(sessao, dados.chave)
    if gravada is not None:
        return _mensagem_ja_gravada(gravada, ticket_id, resposta)

    if ticket.canal is not CanalTicket.TELEGRAM:
        raise HTTPException(status.HTTP_409_CONFLICT, CANAL_SEM_ENVIO)
    if ticket.resolvido_em is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, TICKET_RESOLVIDO)

    mensagem = Mensagem(
        ticket_id=ticket.id,
        autor=AutorMensagem.ATENDENTE,
        texto=dados.texto,
        telegram_chat_id=ticket.telegram_chat_id,
        chave_envio=dados.chave,
        envio_estado=EstadoDeEnvio.PENDENTE,
        envio_proxima_tentativa_em=_agora(sessao),
    )
    sessao.add(mensagem)
    try:
        sessao.commit()
    except IntegrityError:
        # Dois envios com a mesma chave ao mesmo tempo: o índice único deixa
        # passar um, e o outro devolve a mensagem que ficou gravada.
        sessao.rollback()
        gravada = _mensagem_pela_chave(sessao, dados.chave)
        if gravada is None:
            raise
        return _mensagem_ja_gravada(gravada, ticket_id, resposta)

    sessao.refresh(mensagem)
    return mensagem_em_conversa(mensagem)


@painel.post("/tickets/{ticket_id}/mensagens/{mensagem_id}/reenvio")
def reenviar_mensagem(
    ticket_id: int, mensagem_id: int, sessao: SessaoDaApi
) -> MensagemDaConversa:
    """Devolve à fila uma mensagem cuja entrega falhou.

    O reenvio é uma decisão do atendente, então a contagem de tentativas volta a
    zero: o processo do Telegram ganha de novo o orçamento inteiro de tentativas,
    em vez de desistir na primeira por já ter gastado o anterior.
    """
    mensagem = sessao.get(Mensagem, mensagem_id, with_for_update=True)
    if mensagem is None or mensagem.ticket_id != ticket_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, MENSAGEM_AUSENTE)
    if mensagem.envio_estado is not EstadoDeEnvio.FALHOU:
        raise HTTPException(status.HTTP_409_CONFLICT, REENVIO_SO_DE_FALHA)

    mensagem.envio_estado = EstadoDeEnvio.PENDENTE
    mensagem.envio_tentativas = 0
    mensagem.envio_erro = None
    mensagem.envio_proxima_tentativa_em = _agora(sessao)
    sessao.commit()
    return mensagem_em_conversa(mensagem)


def _artigo_para_mudanca(sessao: Session, artigo_id: int) -> Artigo:
    """Carrega o artigo com trava de linha, para duas edições não se cruzarem."""
    artigo = sessao.get(Artigo, artigo_id, with_for_update=True)
    if artigo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ARTIGO_AUSENTE)
    return artigo


def _mudar_ativacao(sessao: Session, artigo_id: int, ativo: bool) -> ArtigoDoPainel:
    """Liga ou desliga o artigo, sem mexer no texto nem em `atualizado_em`.

    Repetir a ação não muda nada e devolve o mesmo artigo, para a tela não
    precisar adivinhar o estado antes de agir.
    """
    artigo = _artigo_para_mudanca(sessao, artigo_id)
    artigo.ativo = ativo
    sessao.commit()
    return ArtigoDoPainel.model_validate(artigo)


@painel.get("/artigos")
def listar_artigos(
    sessao: SessaoDaApi, ativo: bool | None = None
) -> Sequence[ArtigoDoPainel]:
    """A base de conhecimento inteira, ou só os artigos ativos ou só os inativos.

    Sem o filtro, vêm os dois: não existe exclusão, então a tela precisa dos
    inativos para reativar uma regra que saiu de circulação.
    """
    return artigos_do_painel(sessao, ativo=ativo)


@painel.post("/artigos", status_code=status.HTTP_201_CREATED)
def criar_artigo(dados: ArtigoEnviado, sessao: SessaoDaApi) -> ArtigoDoPainel:
    """Grava uma regra nova, já ativa.

    A regra criada pelo painel não tem chave: a chave identifica as regras do
    arquivo versionado, e a carga inicial não deve adotar o que foi escrito aqui.
    """
    artigo = Artigo(**dados.model_dump())
    sessao.add(artigo)
    sessao.commit()
    sessao.refresh(artigo)
    return ArtigoDoPainel.model_validate(artigo)


@painel.get("/artigos/{artigo_id}")
def obter_artigo(artigo_id: int, sessao: SessaoDaApi) -> ArtigoDoPainel:
    """Um artigo pelo id, para a tela de edição abrir por link direto."""
    artigo = sessao.get(Artigo, artigo_id)
    if artigo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ARTIGO_AUSENTE)
    return ArtigoDoPainel.model_validate(artigo)


@painel.put("/artigos/{artigo_id}")
def editar_artigo(
    artigo_id: int, dados: ArtigoEnviado, sessao: SessaoDaApi
) -> ArtigoDoPainel:
    """Reescreve o texto da regra e marca a data da edição.

    A edição não mexe no histórico: as classificações que usaram esta regra
    guardam uma cópia do texto que a IA leu na época.
    """
    artigo = _artigo_para_mudanca(sessao, artigo_id)
    for campo, valor in dados.model_dump().items():
        setattr(artigo, campo, valor)
    artigo.atualizado_em = _agora(sessao)
    sessao.commit()
    return ArtigoDoPainel.model_validate(artigo)


@painel.post("/artigos/{artigo_id}/ativacao")
def ativar_artigo(artigo_id: int, sessao: SessaoDaApi) -> ArtigoDoPainel:
    """Devolve a regra à circulação, para a busca voltar a encontrá-la."""
    return _mudar_ativacao(sessao, artigo_id, True)


@painel.delete("/artigos/{artigo_id}/ativacao")
def desativar_artigo(artigo_id: int, sessao: SessaoDaApi) -> ArtigoDoPainel:
    """Tira a regra de circulação. Não existe exclusão: o artigo fica gravado.

    Apagar quebraria as classificações que a usaram, e quem tira uma regra do ar
    hoje pode querer a redação dela de volta amanhã.
    """
    return _mudar_ativacao(sessao, artigo_id, False)
