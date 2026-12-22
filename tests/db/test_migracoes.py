from sqlalchemy import inspect

from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade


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
