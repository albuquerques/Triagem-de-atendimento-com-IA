"""Classificação e conclusão de uma reserva da fila."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from time import monotonic, sleep

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import MAXIMO_TENTATIVAS, Configuracao
from app.conhecimento.busca import ArtigoEncontrado, buscar_artigos
from app.db.modelos import ArtigoDaClassificacao, Classificacao, TentativaIA, Ticket
from app.formatos import OrigemClassificacao, StatusTicket
from app.ia.contrato import (
    APIIndisponivel,
    ClassificacaoIA,
    ClienteIA,
    RespostaInvalida,
    TempoLimiteIA,
)
from app.worker.fila import ReservaTicket

logger = logging.getLogger(__name__)


@dataclass
class IntervaloChamadas:
    segundos: float
    proxima_chamada_em: float = field(init=False, default=0.0)


def aguardar_ate(instante: float, parar: Callable[[], bool]) -> bool:
    """Espera pelo relógio monotônico, consultando o sinal de encerramento."""
    while not parar():
        restante = instante - monotonic()
        if restante <= 0:
            return True
        sleep(min(restante, 0.25))
    return False


def _chamar_ia(
    sessoes: sessionmaker[Session],
    cliente: ClienteIA,
    reserva: ReservaTicket,
    prazo_total: float,
    limite_chamada: float,
    intervalo: IntervaloChamadas,
    artigos: list[ArtigoEncontrado],
) -> ClassificacaoIA:
    inicio = monotonic()
    timeout = min(limite_chamada, prazo_total - inicio)
    if timeout <= 0:
        raise TempoLimiteIA("Prazo total esgotado antes da chamada")

    intervalo.proxima_chamada_em = inicio + intervalo.segundos
    resultado = "sucesso"
    erro = None
    try:
        try:
            # Clientes antigos do teste integrado aceitam só mensagem e timeout.
            # Sem resultado da busca, o parâmetro opcional pode ser omitido.
            resposta = cliente.classificar(
                reserva.mensagem,
                timeout_segundos=timeout,
                **({"artigos": artigos} if artigos else {}),
            )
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
    artigos: list[ArtigoEncontrado],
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
            nova = Classificacao(
                ticket_id=ticket.id,
                origem=OrigemClassificacao.IA,
                **classificacao.model_dump(exclude={"artigos_usados"}),
            )
            sessao.add(nova)
            sessao.flush()
            oferecidos = {artigo.id: artigo for artigo in artigos}
            usados = set()
            for artigo_id in classificacao.artigos_usados:
                if artigo_id not in oferecidos:
                    logger.warning(
                        "Ticket %s: regra não oferecida %s descartada",
                        ticket.id,
                        artigo_id,
                    )
                    continue
                if artigo_id in usados:
                    continue
                usados.add(artigo_id)
                artigo = oferecidos[artigo_id]
                sessao.add(
                    ArtigoDaClassificacao(
                        classificacao_id=nova.id,
                        artigo_id=artigo.id,
                        titulo=artigo.titulo,
                        conteudo=artigo.conteudo,
                    )
                )
        if status == StatusTicket.PENDENTE:
            ticket.proxima_tentativa_em = agora + timedelta(
                seconds=configuracao.reagendamento_segundos(reserva.tentativa)
            )


def processar_ticket(
    sessoes: sessionmaker[Session],
    cliente: ClienteIA,
    configuracao: Configuracao,
    reserva: ReservaTicket,
    *,
    intervalo: IntervaloChamadas | None = None,
    parar: Callable[[], bool] = lambda: False,
) -> None:
    if intervalo is None:
        intervalo = IntervaloChamadas(configuracao.intervalo_entre_chamadas_segundos)
    with sessoes() as sessao:
        artigos = buscar_artigos(sessao, reserva.mensagem)
    prazo_total = monotonic() + configuracao.ia_timeout_total_segundos
    classificacao = None
    status = (
        StatusTicket.PENDENTE
        if reserva.tentativa < MAXIMO_TENTATIVAS
        else StatusTicket.REVISAO_MANUAL
    )
    for _ in range(2):
        if not aguardar_ate(min(intervalo.proxima_chamada_em, prazo_total), parar):
            break
        try:
            classificacao = _chamar_ia(
                sessoes,
                cliente,
                reserva,
                prazo_total,
                configuracao.ia_timeout_chamada_segundos,
                intervalo,
                artigos,
            )
        except RespostaInvalida:
            continue
        except APIIndisponivel:
            break
        else:
            status = StatusTicket.CLASSIFICADO
            break
    else:
        status = StatusTicket.REVISAO_MANUAL

    _concluir_reserva(sessoes, configuracao, reserva, status, classificacao, artigos)
