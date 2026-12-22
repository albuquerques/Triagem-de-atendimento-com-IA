from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket


def test_migracao_cria_tabelas_com_vinculos_e_indice_da_fila(banco_teste):
    inspetor = inspect(banco_teste)

    assert {"tickets", "classificacoes", "tentativas_ia"} <= set(inspetor.get_table_names())
    for tabela in ("classificacoes", "tentativas_ia"):
        assert any(
            vinculo["constrained_columns"] == ["ticket_id"]
            and vinculo["referred_table"] == "tickets"
            for vinculo in inspetor.get_foreign_keys(tabela)
        )
    assert any(
        indice["name"] == "ix_tickets_pendentes"
        and indice["column_names"] == ["proxima_tentativa_em", "id"]
        for indice in inspetor.get_indexes("tickets")
    )


def test_classificacao_manual_pode_ser_salva_sem_resposta_sugerida(sessao):
    ticket = Ticket(nome="Cliente fictício", email="cliente@example.test", mensagem="Ajuda")
    sessao.add(ticket)
    sessao.flush()

    classificacao = Classificacao(
        ticket_id=ticket.id,
        origem=OrigemClassificacao.MANUAL,
        categoria=Categoria.OUTROS,
        prioridade=Prioridade.MEDIA,
        assunto="Suporte",
    )
    sessao.add(classificacao)
    sessao.flush()
    sessao.refresh(classificacao)

    assert classificacao.resposta_sugerida is None


def test_resolver_e_reabrir_preserva_o_status_da_triagem(sessao):
    ticket = Ticket(nome="Cliente fictício", email="cliente@example.test", mensagem="Ajuda")
    sessao.add(ticket)
    sessao.flush()
    sessao.refresh(ticket)
    assert ticket.resolvido_em is None
    assert ticket.status == StatusTicket.PENDENTE

    resolucao = datetime(2026, 1, 10, 12, tzinfo=UTC)
    ticket.status = StatusTicket.CLASSIFICADO
    ticket.resolvido_em = resolucao
    sessao.flush()
    sessao.refresh(ticket)
    assert ticket.resolvido_em == resolucao

    ticket.resolvido_em = None
    sessao.flush()
    sessao.refresh(ticket)
    assert ticket.resolvido_em is None
    assert ticket.status == StatusTicket.CLASSIFICADO


@pytest.mark.parametrize("status", [StatusTicket.PENDENTE, StatusTicket.REVISAO_MANUAL])
def test_banco_recusa_resolucao_de_ticket_sem_status_classificado(sessao, status):
    ticket = Ticket(
        nome="Cliente fictício",
        email="cliente@example.test",
        mensagem="Ajuda",
        status=status,
        resolvido_em=datetime(2026, 1, 10, 12, tzinfo=UTC),
    )
    sessao.add(ticket)

    with pytest.raises(IntegrityError, match="ck_tickets_resolvido_classificado"):
        sessao.flush()
