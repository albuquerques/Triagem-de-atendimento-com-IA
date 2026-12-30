"""Banco e usuário de apoio aos testes de senha, sessão e contadores."""

import pytest

from app.autenticacao.usuarios import criar
from tests.db.conftest import banco_teste, sessao  # noqa: F401

SENHA = "senha-ficticia-do-painel"
OUTRA_SENHA = "outra-senha-ficticia"
ENDERECO = "203.0.113.10"
OUTRO_ENDERECO = "203.0.113.11"


@pytest.fixture
def usuario(sessao):  # noqa: F811
    return criar(sessao, "atendente.ficticia", SENHA)
