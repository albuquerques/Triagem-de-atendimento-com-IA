"""Rotas JSON da API. Todas ficam sob o prefixo /api."""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.consultas import (
    contagens_do_painel,
    ticket_detalhado,
    tickets_do_painel,
)
from app.api.dependencias import SessaoDaApi
from app.api.esquemas import (
    ContagensDoPainel,
    FiltrosDoPainel,
    NovaClassificacao,
    NovoTicket,
    TicketCriado,
    TicketDaLista,
    TicketDetalhado,
)
from app.db.modelos import Classificacao, Ticket
from app.formatos import OrigemClassificacao, StatusTicket

roteador = APIRouter(prefix="/api")

TICKET_AUSENTE = "Ticket não encontrado."
RESOLVER_SO_CLASSIFICADO = "Só um ticket classificado pode ser marcado como resolvido."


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


@roteador.get("/saude")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}


@roteador.post("/tickets", status_code=status.HTTP_201_CREATED)
def criar_ticket(dados: NovoTicket, sessao: SessaoDaApi) -> TicketCriado:
    """Grava o ticket como pendente e confirma o envio.

    A classificação fica a cargo do worker, que lê a fila depois. Por isso a
    confirmação não chama a IA e não muda se ela estiver indisponível.
    """
    ticket = Ticket(nome=dados.nome, email=dados.email, mensagem=dados.mensagem)
    sessao.add(ticket)
    sessao.flush()
    # Lê o status e a data que o banco preencheu, para confirmar o que ficou gravado.
    sessao.refresh(ticket)
    sessao.commit()
    return TicketCriado.model_validate(ticket)


@roteador.get("/tickets")
def listar_tickets(
    filtros: Annotated[FiltrosDoPainel, Query()], sessao: SessaoDaApi
) -> Sequence[TicketDaLista]:
    """Lista os tickets do painel no recorte pedido.

    Sem filtro de resolução, a lista traz só os abertos, que são os tickets com
    `resolvido_em` nulo. Os filtros se combinam.
    """
    return tickets_do_painel(sessao, filtros)


@roteador.get("/contagens")
def contar_tickets(sessao: SessaoDaApi) -> ContagensDoPainel:
    """Quantos tickets há em cada visão do menu.

    Fica fora de `/tickets` porque não é um recorte da lista: o menu precisa dos
    três números juntos, inclusive os das visões que não estão abertas.
    """
    return contagens_do_painel(sessao)


@roteador.get("/tickets/{ticket_id}")
def obter_ticket(ticket_id: int, sessao: SessaoDaApi) -> TicketDetalhado:
    """Detalhe do ticket, com a mensagem inteira e a classificação vigente."""
    return _detalhe(sessao, ticket_id)


@roteador.post(
    "/tickets/{ticket_id}/classificacao", status_code=status.HTTP_201_CREATED
)
def classificar_ticket(
    ticket_id: int, dados: NovaClassificacao, sessao: SessaoDaApi
) -> TicketDetalhado:
    """Grava a classificação manual ou a correção e devolve o detalhe atualizado.

    A classificação com origem `manual` e o status `classificado` entram na mesma
    transação: um único commit, para o ticket nunca aparecer classificado sem a
    classificação correspondente, nem o contrário.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)
    sessao.add(
        Classificacao(
            ticket_id=ticket.id,
            origem=OrigemClassificacao.MANUAL,
            **dados.model_dump(),
        )
    )
    ticket.status = StatusTicket.CLASSIFICADO
    sessao.commit()
    return _detalhe(sessao, ticket_id)


@roteador.post("/tickets/{ticket_id}/resolucao")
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


@roteador.delete("/tickets/{ticket_id}/resolucao")
def reabrir_ticket(ticket_id: int, sessao: SessaoDaApi) -> TicketDetalhado:
    """Reabre o ticket deixando `resolvido_em` nulo e mantendo o status da triagem.

    Reabrir um ticket que já está aberto não muda nada e devolve o mesmo detalhe,
    para a tela não precisar adivinhar o estado antes de agir.
    """
    ticket = _ticket_para_mudanca(sessao, ticket_id)
    ticket.resolvido_em = None
    sessao.commit()
    return _detalhe(sessao, ticket_id)
