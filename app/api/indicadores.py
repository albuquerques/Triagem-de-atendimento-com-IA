"""Contas dos indicadores, com recortes por criação e por resolução."""

from collections import Counter
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from app.api.esquemas import (
    CorrigidosPelaEquipe,
    IndicadoresDoPainel,
    TempoAteResolver,
    VolumePorCategoria,
    VolumePorPrioridade,
)
from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

FUSO = ZoneInfo("America/Fortaleza")
PRIORIDADES = (Prioridade.ALTA, Prioridade.MEDIA, Prioridade.BAIXA)


def agora_do_banco(sessao: Session) -> datetime:
    """Usa a hora do PostgreSQL para definir o dia do relatório."""
    return sessao.scalar(select(func.clock_timestamp()))


def limites(periodo: int, agora: datetime) -> tuple[datetime, datetime]:
    hoje = agora.astimezone(FUSO).date()
    inicio = datetime.combine(hoje - timedelta(days=periodo - 1), time.min, FUSO)
    fim = datetime.combine(hoje + timedelta(days=1), time.min, FUSO)
    return inicio, fim


def consulta_por_criacao(inicio: datetime, fim: datetime):
    """Uma linha por ticket, com a classificação vigente e a última da IA."""
    vigente = (
        select(
            Classificacao.origem,
            Classificacao.categoria,
            Classificacao.prioridade,
        )
        .where(Classificacao.ticket_id == Ticket.id)
        .order_by(Classificacao.id.desc())
        .limit(1)
        .lateral("vigente")
    )
    ultima_ia = (
        select(
            Classificacao.id,
            Classificacao.categoria,
            Classificacao.prioridade,
        )
        .where(
            Classificacao.ticket_id == Ticket.id,
            Classificacao.origem == OrigemClassificacao.IA,
        )
        .order_by(Classificacao.id.desc())
        .limit(1)
        .lateral("ultima_ia")
    )
    return (
        select(
            Ticket.status,
            vigente.c.origem.label("vigente_origem"),
            vigente.c.categoria.label("vigente_categoria"),
            vigente.c.prioridade.label("vigente_prioridade"),
            ultima_ia.c.id.label("ultima_ia_id"),
            ultima_ia.c.categoria.label("ia_categoria"),
            ultima_ia.c.prioridade.label("ia_prioridade"),
        )
        .select_from(Ticket)
        .outerjoin(vigente, true())
        .outerjoin(ultima_ia, true())
        .where(Ticket.criado_em >= inicio, Ticket.criado_em < fim)
    )


def consulta_por_resolucao(inicio: datetime, fim: datetime):
    segundos = func.extract("epoch", Ticket.resolvido_em - Ticket.criado_em)
    return select(
        func.percentile_cont(0.5).within_group(segundos), func.count()
    ).where(Ticket.resolvido_em >= inicio, Ticket.resolvido_em < fim)


def calcular_indicadores(sessao: Session, periodo: int) -> IndicadoresDoPainel:
    inicio, fim = limites(periodo, agora_do_banco(sessao))
    categorias: Counter[Categoria] = Counter()
    prioridades: Counter[Prioridade] = Counter()
    total = com_ia = pendentes = sem_ia = corrigidos = 0

    for linha in sessao.execute(consulta_por_criacao(inicio, fim)):
        total += 1
        if linha.ultima_ia_id is not None:
            com_ia += 1
        elif linha.status == StatusTicket.PENDENTE:
            pendentes += 1
        else:
            sem_ia += 1

        if linha.vigente_categoria is not None:
            categorias[linha.vigente_categoria] += 1
            prioridades[linha.vigente_prioridade] += 1

        if (
            linha.ultima_ia_id is not None
            and linha.vigente_origem == OrigemClassificacao.MANUAL
            and (
                linha.vigente_categoria != linha.ia_categoria
                or linha.vigente_prioridade != linha.ia_prioridade
            )
        ):
            corrigidos += 1

    mediana, resolvidos = sessao.execute(consulta_por_resolucao(inicio, fim)).one()
    return IndicadoresDoPainel(
        periodo_dias=periodo,
        fuso=FUSO.key,
        inicio=inicio,
        fim=fim,
        tickets_no_periodo=total,
        tempo_ate_resolver=TempoAteResolver(
            mediana_segundos=round(float(mediana)) if mediana is not None else None,
            tickets=resolvidos,
        ),
        volume_por_categoria=[
            VolumePorCategoria(categoria=categoria, tickets=categorias[categoria])
            for categoria in sorted(Categoria, key=lambda valor: -categorias[valor])
        ],
        volume_por_prioridade=[
            VolumePorPrioridade(prioridade=prioridade, tickets=prioridades[prioridade])
            for prioridade in PRIORIDADES
        ],
        corrigidos_pela_equipe=CorrigidosPelaEquipe(
            tickets=corrigidos, classificados_pela_ia=com_ia
        ),
        pendentes=pendentes,
        nao_classificados_pela_ia=sem_ia,
    )
