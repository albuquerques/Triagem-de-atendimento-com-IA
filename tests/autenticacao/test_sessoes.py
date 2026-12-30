"""Sessões: o banco guarda o hash, e quem decide a validade é a linha."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.autenticacao.sessoes import (
    abrir,
    apagar_do_usuario,
    apagar_vencidas,
    fechar,
    hash_do_token,
    usuario_da_sessao,
)
from app.db.modelos import Sessao

AGORA = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def test_a_tabela_guarda_o_hash_e_nunca_o_token(sessao, usuario):
    aberta = abrir(sessao, usuario, validade_horas=168, agora=AGORA)

    linha = sessao.scalars(select(Sessao)).one()
    assert linha.token_hash == hash_do_token(aberta.token)
    assert linha.token_hash != aberta.token
    # O token não aparece em coluna nenhuma da linha.
    for coluna in Sessao.__table__.columns:
        assert str(getattr(linha, coluna.name)) != aberta.token


def test_o_token_abre_a_sessao_enquanto_a_linha_vale(sessao, usuario):
    aberta = abrir(sessao, usuario, validade_horas=168, agora=AGORA)

    encontrado = usuario_da_sessao(sessao, aberta.token, agora=AGORA)

    assert encontrado is not None
    assert encontrado.id == usuario.id
    assert aberta.expira_em == AGORA + timedelta(hours=168)


def test_sessao_vencida_nao_abre_mesmo_com_o_token_certo(sessao, usuario):
    """Quem decide é `expira_em`, não o cookie que chegou."""
    aberta = abrir(sessao, usuario, validade_horas=1, agora=AGORA)

    assert usuario_da_sessao(sessao, aberta.token, agora=AGORA) is not None
    depois = AGORA + timedelta(hours=1, seconds=1)
    assert usuario_da_sessao(sessao, aberta.token, agora=depois) is None
    # A linha continua lá: vencer não é apagar.
    assert sessao.scalars(select(Sessao)).all()


def test_token_desconhecido_nao_abre_nada(sessao, usuario):
    abrir(sessao, usuario, validade_horas=168, agora=AGORA)

    assert usuario_da_sessao(sessao, "token-que-nunca-existiu", agora=AGORA) is None


def test_sair_apaga_a_linha_e_o_mesmo_token_para_de_funcionar(sessao, usuario):
    aberta = abrir(sessao, usuario, validade_horas=168, agora=AGORA)

    assert fechar(sessao, aberta.token) == 1

    assert sessao.scalars(select(Sessao)).all() == []
    assert usuario_da_sessao(sessao, aberta.token, agora=AGORA) is None


def test_apagar_vencidas_tira_as_vencidas_e_deixa_as_vigentes(sessao, usuario):
    vencida = abrir(sessao, usuario, validade_horas=1, agora=AGORA)
    vigente = abrir(sessao, usuario, validade_horas=168, agora=AGORA)
    depois = AGORA + timedelta(hours=2)

    assert apagar_vencidas(sessao, agora=depois) == 1

    restantes = {linha.token_hash for linha in sessao.scalars(select(Sessao))}
    assert restantes == {hash_do_token(vigente.token)}
    assert usuario_da_sessao(sessao, vencida.token, agora=depois) is None
    assert usuario_da_sessao(sessao, vigente.token, agora=depois) is not None


def test_apagar_do_usuario_fecha_tudo_dele_inclusive_o_que_nao_venceu(sessao, usuario):
    primeira = abrir(sessao, usuario, validade_horas=168, agora=AGORA)
    segunda = abrir(sessao, usuario, validade_horas=168, agora=AGORA)

    assert apagar_do_usuario(sessao, usuario.id) == 2

    assert sessao.scalars(select(Sessao)).all() == []
    for aberta in (primeira, segunda):
        assert usuario_da_sessao(sessao, aberta.token, agora=AGORA) is None


def test_cada_abertura_gera_um_token_proprio(sessao, usuario):
    tokens = {abrir(sessao, usuario, validade_horas=1, agora=AGORA).token for _ in range(5)}

    assert len(tokens) == 5
