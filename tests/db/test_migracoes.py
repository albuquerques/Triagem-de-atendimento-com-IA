from sqlalchemy import inspect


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
