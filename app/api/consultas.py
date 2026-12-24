"""Leitura dos tickets para o painel e para o detalhe.

A classificação vigente é a última gravada para o ticket: o worker insere a da
IA e a correção manual entra como um registro novo, então vence o maior `id`.
Um `LATERAL` traz só esse registro por ticket, o que mantém uma linha por ticket
mesmo com várias classificações no histórico.
"""

from collections.abc import Sequence

from sqlalchemy import Row, func, select, true
from sqlalchemy.orm import Session

from app.api.esquemas import (
    ClassificacaoVigente,
    ContagensDoPainel,
    FiltrosDoPainel,
    Resolucao,
    TicketDaLista,
    TicketDetalhado,
)
from app.db.modelos import Classificacao, Ticket
from app.formatos import StatusTicket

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


def _classificacao_vigente(*colunas):
    """Junta a classificação vigente ao ticket dentro da mesma consulta.

    Ler o ticket e a classificação em dois comandos abriria uma brecha no
    `READ COMMITTED`: uma classificação gravada entre um comando e outro faria o
    detalhe mostrar o status anterior ao lado de uma classificação já vigente.
    Com um `LATERAL`, os dois valores vêm da mesma leitura.
    """
    return (
        select(*colunas)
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
    vigente = _classificacao_vigente(
        Classificacao.categoria, Classificacao.prioridade, Classificacao.assunto
    )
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


def ticket_detalhado(sessao: Session, ticket_id: int) -> TicketDetalhado | None:
    """Detalhe de um ticket, ou nulo quando o id não existe.

    Ao contrário da listagem, aqui a mensagem vem inteira: é o que a tela do
    detalhe mostra na coluna da esquerda. O status do ticket e a classificação
    vigente saem da mesma consulta, para a tela nunca juntar um status antigo a
    uma classificação recém-gravada por outra transação.
    """
    vigente = _classificacao_vigente(
        Classificacao.origem,
        Classificacao.categoria,
        Classificacao.prioridade,
        Classificacao.assunto,
        Classificacao.resposta_sugerida,
        # O ticket também tem `criado_em`: o rótulo separa as duas datas.
        Classificacao.criado_em.label("classificado_em"),
    )
    consulta = (
        select(
            Ticket.id,
            Ticket.nome,
            Ticket.email,
            Ticket.mensagem,
            Ticket.status,
            Ticket.criado_em,
            Ticket.resolvido_em,
            vigente.c.origem,
            vigente.c.categoria,
            vigente.c.prioridade,
            vigente.c.assunto,
            vigente.c.resposta_sugerida,
            vigente.c.classificado_em,
        )
        .select_from(Ticket)
        .outerjoin(vigente, true())
        .where(Ticket.id == ticket_id)
    )
    linha = sessao.execute(consulta).first()
    if linha is None:
        return None

    return TicketDetalhado(
        id=linha.id,
        nome=linha.nome,
        email=linha.email,
        mensagem=linha.mensagem,
        status=linha.status,
        criado_em=linha.criado_em,
        resolvido_em=linha.resolvido_em,
        classificacao=_vigente_da_linha(linha),
    )


def _vigente_da_linha(linha: Row) -> ClassificacaoVigente | None:
    """`origem` nunca é nula na tabela, então um nulo aqui vem do `OUTER JOIN`."""
    if linha.origem is None:
        return None

    return ClassificacaoVigente(
        origem=linha.origem,
        categoria=linha.categoria,
        prioridade=linha.prioridade,
        assunto=linha.assunto,
        resposta_sugerida=linha.resposta_sugerida,
        criado_em=linha.classificado_em,
    )


def contagens_do_painel(sessao: Session) -> ContagensDoPainel:
    """As três contagens do menu em uma consulta só.

    Três consultas separadas poderiam cair em instantes diferentes no
    `READ COMMITTED` e somar um ticket duas vezes, ou nenhuma, enquanto o worker
    classifica. Os filtros de agregação resolvem tudo em uma varredura.
    """
    aberto = Ticket.resolvido_em.is_(None)
    consulta = select(
        func.count().filter(aberto).label("abertos"),
        func.count()
        .filter(aberto, Ticket.status == StatusTicket.REVISAO_MANUAL)
        .label("revisao_manual"),
        func.count().filter(Ticket.resolvido_em.is_not(None)).label("resolvidos"),
    ).select_from(Ticket)

    return ContagensDoPainel.model_validate(sessao.execute(consulta).one())
