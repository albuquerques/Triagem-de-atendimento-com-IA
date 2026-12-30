"""A linha de comando: a senha vem sem eco e nunca por argumento."""

from getpass import getpass
from inspect import signature

import pytest

import app.criar_usuario as comando

LONGA = "senha-ficticia-grande"


@pytest.mark.parametrize(
    "argumentos",
    [
        ["atendente.ficticia", "--senha", LONGA],
        ["atendente.ficticia", "--password", LONGA],
        ["atendente.ficticia", LONGA],
    ],
)
def test_a_senha_nao_e_aceita_por_argumento(argumentos, capsys):
    """Senha em argumento ficaria no histórico do shell e na lista de processos."""
    with pytest.raises(SystemExit) as saida:
        comando.principal(argumentos, pedir_senha=lambda _: LONGA)

    assert saida.value.code != 0
    assert LONGA not in capsys.readouterr().out


def test_a_senha_e_pedida_sem_eco_por_padrao():
    """`getpass` é o padrão do parâmetro: nada é mostrado enquanto se digita."""
    padrao = signature(comando.principal).parameters["pedir_senha"].default

    assert padrao is getpass


def test_pede_a_senha_duas_vezes_e_recusa_quando_diferem(capsys):
    respostas = iter([LONGA, "outra-senha-diferente"])

    codigo = comando.principal(
        ["atendente.ficticia"], pedir_senha=lambda _: next(respostas)
    )

    assert codigo == comando.RECUSA
    assert "não são iguais" in capsys.readouterr().err


def test_recusa_senha_curta_antes_de_tocar_no_banco(capsys, monkeypatch):
    def nao_deve_abrir(*argumentos, **nomeados):
        raise AssertionError("O comando abriu o banco antes de conferir a senha.")

    monkeypatch.setattr(comando, "criar_engine", nao_deve_abrir)

    codigo = comando.principal(["atendente.ficticia"], pedir_senha=lambda _: "curta")

    assert codigo == comando.RECUSA
    assert "12 caracteres" in capsys.readouterr().err


def test_entrada_interrompida_recusa_sem_estourar(capsys, monkeypatch):
    def interromper(_):
        raise EOFError

    monkeypatch.setattr(comando, "criar_engine", lambda *a, **k: pytest.fail("abriu o banco"))

    assert comando.principal(["atendente.ficticia"], pedir_senha=interromper) == comando.RECUSA
    assert "Senha não aceita" in capsys.readouterr().err
