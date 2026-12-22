"""Leitura dos tickets para o painel.

A classificação vigente é a última gravada para o ticket: o worker insere a da
IA e a correção manual entra como um registro novo, então vence o maior `id`.
Um `LATERAL` traz só esse registro por ticket, o que mantém uma linha por ticket
mesmo com várias classificações no histórico.
"""

import re
from collections.abc import Sequence

from sqlalchemy import Row, func, select, true
from sqlalchemy.orm import Session

from app.api.esquemas import FiltrosDoPainel, Resolucao, TicketDaLista
from app.db.modelos import Classificacao, Ticket

# Quanto da mensagem a lista carrega quando o ticket ainda não tem assunto.
RESUMO_MAXIMO = 160

_ESPACOS = re.compile(r"\s+")


def _resumo(inicio: str) -> str:
    """Uma linha do começo da mensagem, com reticências quando o texto foi cortado."""
    texto = _ESPACOS.sub(" ", inicio).strip()
    if len(texto) > RESUMO_MAXIMO:
        return f"{texto[:RESUMO_MAXIMO].rstrip()}…"
    return texto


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
            # Um a mais do que o resumo mostra, só para saber se houve corte.
            func.left(Ticket.mensagem, RESUMO_MAXIMO + 1).label("inicio"),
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
