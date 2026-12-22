"""Classificação e conclusão de uma reserva da fila."""

from datetime import timedelta
from time import monotonic

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import MAXIMO_TENTATIVAS, Configuracao
from app.db.modelos import Classificacao, TentativaIA, Ticket
from app.formatos import OrigemClassificacao, StatusTicket
from app.ia.contrato import (
    APIIndisponivel,
    ClassificacaoIA,
    ClienteIA,
    RespostaInvalida,
    TempoLimiteIA,
)
from app.worker.fila import ReservaTicket


def _chamar_ia(
    sessoes: sessionmaker[Session],
    cliente: ClienteIA,
    reserva: ReservaTicket,
    prazo_total: float,
    limite_chamada: float,
) -> ClassificacaoIA:
    inicio = monotonic()
    timeout = min(limite_chamada, prazo_total - inicio)
    if timeout <= 0:
        raise TempoLimiteIA("Prazo total esgotado antes da chamada")

    resultado = "sucesso"
    erro = None
    try:
        try:
            resposta = cliente.classificar(reserva.mensagem, timeout_segundos=timeout)
        except RespostaInvalida as falha:
            if monotonic() >= inicio + timeout:
                raise TempoLimiteIA(
                    "Resposta recebida após o prazo da chamada"
                ) from falha
            raise
        if monotonic() >= inicio + timeout:
            raise TempoLimiteIA("Resposta recebida após o prazo da chamada")
        return resposta
    except Exception as falha:
        erro = type(falha).__name__
        match falha:
            case TempoLimiteIA():
                resultado = "timeout"
            case RespostaInvalida():
                resultado = "resposta_invalida"
            case APIIndisponivel():
                resultado = "api_indisponivel"
            case _:
                resultado = "erro_inesperado"
        raise
    finally:
        # Cada chamada tem seu próprio commit, inclusive se a reserva perder a
        # vigência ou se a etapa seguinte falhar.
        with sessoes.begin() as sessao:
            sessao.add(
                TentativaIA(ticket_id=reserva.ticket_id, resultado=resultado, erro=erro)
            )


def _concluir_reserva(
    sessoes: sessionmaker[Session],
    configuracao: Configuracao,
    reserva: ReservaTicket,
    status: StatusTicket,
    classificacao: ClassificacaoIA | None,
) -> None:
    with sessoes.begin() as sessao:
        ticket = sessao.get(Ticket, reserva.ticket_id, with_for_update=True)
        agora = sessao.scalar(select(func.clock_timestamp()))
        if (
            ticket is None
            or ticket.status != StatusTicket.PENDENTE
            or ticket.tentativas != reserva.tentativa
            or ticket.proxima_tentativa_em != reserva.expira_em
            or ticket.proxima_tentativa_em <= agora
        ):
            return

        classificacao_manual = select(Classificacao.id).where(
            Classificacao.ticket_id == ticket.id,
            Classificacao.origem == OrigemClassificacao.MANUAL,
        )
        if sessao.scalar(select(classificacao_manual.exists())):
            return

        ticket.status = status
        if classificacao is not None:
            sessao.add(
                Classificacao(
                    ticket_id=ticket.id,
                    origem=OrigemClassificacao.IA,
                    **classificacao.model_dump(),
                )
            )
        if status == StatusTicket.PENDENTE:
            ticket.proxima_tentativa_em = agora + timedelta(
                seconds=configuracao.worker_reagendamento_segundos
            )


def processar_ticket(
    sessoes: sessionmaker[Session],
    cliente: ClienteIA,
    configuracao: Configuracao,
    reserva: ReservaTicket,
) -> None:
    prazo_total = monotonic() + configuracao.ia_timeout_total_segundos
    classificacao = None
    status = StatusTicket.REVISAO_MANUAL
    for _ in range(2):
        try:
            classificacao = _chamar_ia(
                sessoes,
                cliente,
                reserva,
                prazo_total,
                configuracao.ia_timeout_chamada_segundos,
            )
        except RespostaInvalida:
            continue
        except APIIndisponivel:
            if reserva.tentativa < MAXIMO_TENTATIVAS:
                status = StatusTicket.PENDENTE
            break
        else:
            status = StatusTicket.CLASSIFICADO
            break

    _concluir_reserva(sessoes, configuracao, reserva, status, classificacao)
