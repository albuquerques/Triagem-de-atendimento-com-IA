"""Leitura dos tickets para o painel.

A classificação vigente é a última gravada para o ticket: o worker insere a da
IA e a correção manual entra como um registro novo, então vence o maior `id`.
Um `LATERAL` traz só esse registro por ticket, o que mantém uma linha por ticket
mesmo com várias classificações no histórico.
"""

from collections.abc import Sequence

from sqlalchemy import Row, func, select, true
from sqlalchemy.orm import Session

from app.api.esquemas import FiltrosDoPainel, Resolucao, TicketDaLista
from app.db.modelos import Classificacao, Ticket

# Quanto da mensagem a lista carrega quando o ticket ainda não tem assunto.
RESUMO_MAXIMO = 160


def _inicio_da_mensagem():
    """Começo da mensagem já em uma linha, com um caractere a mais que o resumo.

    A redução dos espaços vem antes do corte. Ao contrário, uma mensagem que
    começasse com muitos espaços ou quebras de linha seria cortada quase toda
    antes de virar uma linha, e o resumo apareceria curto e sem reticências,
    como se a mensagem terminasse ali. O caractere a mais serve só para saber se
    houve corte.
    """
    em_uma_linha = func.btrim(func.regexp_replace(Ticket.mensagem, r"\s+", " ", "g"))
    return func.left(em_uma_linha, RESUMO_MAXIMO + 1).label("inicio")


def _resumo(inicio: str) -> str:
    """Fecha com reticências o começo de mensagem que o banco cortou."""
    if len(inicio) > RESUMO_MAXIMO:
        return f"{inicio[:RESUMO_MAXIMO].rstrip()}…"
    return inicio


def _classificacao_vigente():
    return (
        select(Classificacao.categoria, Classificacao.prioridade, Classificacao.assunto)
        .where(Classificacao.ticket_id == Ticket.id)
        .order_by(Classificacao.id.desc())
        .limit(1)
        .lateral("vigente")
    )


def _em_linha(linha: Row) -> TicketDaLista:
    return TicketDaLista(
        id=linha.id,
        nome=linha.nome,
        status=linha.status,
        criado_em=linha.criado_em,
        resolvido_em=linha.resolvido_em,
        categoria=linha.categoria,
        prioridade=linha.prioridade,
        assunto=linha.assunto,
        resumo=_resumo(linha.inicio),
    )


def tickets_do_painel(
    sessao: Session, filtros: FiltrosDoPainel
) -> Sequence[TicketDaLista]:
    """Lista os tickets do recorte pedido, dos mais recentes para os mais antigos."""
    vigente = _classificacao_vigente()
    consulta = (
        select(
            Ticket.id,
            Ticket.nome,
            Ticket.status,
            Ticket.criado_em,
            Ticket.resolvido_em,
            vigente.c.categoria,
            vigente.c.prioridade,
            vigente.c.assunto,
            _inicio_da_mensagem(),
        )
        .select_from(Ticket)
        .outerjoin(vigente, true())
        # O id desempata tickets criados no mesmo instante, para a ordem não
        # mudar entre uma atualização e outra do painel.
        .order_by(Ticket.criado_em.desc(), Ticket.id.desc())
    )

    if filtros.resolucao is Resolucao.ABERTOS:
        consulta = consulta.where(Ticket.resolvido_em.is_(None))
    elif filtros.resolucao is Resolucao.RESOLVIDOS:
        consulta = consulta.where(Ticket.resolvido_em.is_not(None))

    if filtros.status is not None:
        consulta = consulta.where(Ticket.status == filtros.status)
    # Categoria e prioridade recortam pela classificação vigente, então um
    # ticket sem classificação fica de fora quando um dos dois é pedido.
    if filtros.categoria is not None:
        consulta = consulta.where(vigente.c.categoria == filtros.categoria)
    if filtros.prioridade is not None:
        consulta = consulta.where(vigente.c.prioridade == filtros.prioridade)

    return [_em_linha(linha) for linha in sessao.execute(consulta)]
