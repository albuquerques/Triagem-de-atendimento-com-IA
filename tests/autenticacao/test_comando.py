"""O comando que cria usuário e troca senha, e o que a troca faz com as sessões."""

import pytest
from sqlalchemy import select

from app.autenticacao.senha import SenhaCurta, conferir
from app.autenticacao.sessoes import abrir, hash_do_token, usuario_da_sessao
from app.autenticacao.usuarios import (
    NomeInvalido,
    UsuarioJaExiste,
    UsuarioNaoExiste,
    buscar,
    criar,
    trocar_senha,
)
from app.db.modelos import Sessao, Usuario
from app.formatos import NOME_DE_USUARIO_MAXIMO, SENHA_MINIMA

SENHA = "senha-ficticia-do-painel"
NOVA = "nova-senha-ficticia-2026"


def test_cria_o_usuario_com_a_senha_guardada_em_hash(sessao):
    usuario = criar(sessao, "atendente.ficticia", SENHA)

    assert usuario.nome == "atendente.ficticia"
    assert conferir(SENHA, usuario.senha_hash)
    # A senha não fica em lugar nenhum da linha.
    for coluna in Usuario.__table__.columns:
        assert SENHA not in str(getattr(usuario, coluna.name))


def test_recusa_nome_repetido(sessao):
    criar(sessao, "atendente.ficticia", SENHA)

    with pytest.raises(UsuarioJaExiste, match="atendente.ficticia"):
        criar(sessao, "atendente.ficticia", NOVA)

    assert len(sessao.scalars(select(Usuario)).all()) == 1


@pytest.mark.parametrize("nome", ["", "   ", "a" * (NOME_DE_USUARIO_MAXIMO + 1)])
def test_recusa_nome_invalido(sessao, nome):
    with pytest.raises(NomeInvalido):
        criar(sessao, nome, SENHA)


def test_recusa_senha_curta_na_criacao(sessao):
    with pytest.raises(SenhaCurta, match=str(SENHA_MINIMA)):
        criar(sessao, "atendente.ficticia", "a" * (SENHA_MINIMA - 1))

    assert sessao.scalars(select(Usuario)).all() == []


def test_troca_a_senha_de_quem_ja_existe(sessao):
    usuario = criar(sessao, "atendente.ficticia", SENHA)

    troca = trocar_senha(sessao, "atendente.ficticia", NOVA)

    assert troca.usuario == "atendente.ficticia"
    atual = buscar(sessao, "atendente.ficticia")
    assert conferir(NOVA, atual.senha_hash)
    assert not conferir(SENHA, atual.senha_hash)
    assert atual.id == usuario.id


def test_a_troca_apaga_todas_as_sessoes_do_usuario(sessao):
    """Inclusive as que ainda não venceram: é o ponto da troca."""
    usuario = criar(sessao, "atendente.ficticia", SENHA)
    outro = criar(sessao, "outro.ficticio", SENHA)
    dele = [abrir(sessao, usuario, validade_horas=168) for _ in range(2)]
    do_outro = abrir(sessao, outro, validade_horas=168)

    troca = trocar_senha(sessao, "atendente.ficticia", NOVA)

    assert troca.sessoes_apagadas == 2
    for aberta in dele:
        assert usuario_da_sessao(sessao, aberta.token) is None
    # A sessão de outro usuário não é tocada.
    assert usuario_da_sessao(sessao, do_outro.token) is not None
    restantes = {linha.token_hash for linha in sessao.scalars(select(Sessao))}
    assert restantes == {hash_do_token(do_outro.token)}


def test_troca_em_usuario_que_nao_existe_e_recusada(sessao):
    with pytest.raises(UsuarioNaoExiste, match="fantasma"):
        trocar_senha(sessao, "fantasma", NOVA)


def test_a_troca_recusa_senha_curta_sem_apagar_sessao(sessao):
    usuario = criar(sessao, "atendente.ficticia", SENHA)
    aberta = abrir(sessao, usuario, validade_horas=168)

    with pytest.raises(SenhaCurta):
        trocar_senha(sessao, "atendente.ficticia", "a" * (SENHA_MINIMA - 1))

    assert usuario_da_sessao(sessao, aberta.token) is not None
    assert conferir(SENHA, buscar(sessao, "atendente.ficticia").senha_hash)
