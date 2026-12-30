"""Cria um usuário do painel ou troca a senha de um que já existe.

    python -m app.criar_usuario <nome>
    python -m app.criar_usuario <nome> --trocar-senha

A senha é pedida sem eco e **nunca é aceita por argumento**: o que vai na linha de
comando fica no histórico do shell e na lista de processos de quem estiver na
mesma máquina.

A troca apaga todas as sessões daquele usuário, inclusive as que ainda não
venceram.
"""

import argparse
import sys
from getpass import getpass

from sqlalchemy.orm import Session

from app.autenticacao.senha import SenhaCurta, SenhaInvalida
from app.autenticacao.usuarios import (
    NomeInvalido,
    UsuarioJaExiste,
    UsuarioNaoExiste,
    criar,
    trocar_senha,
)
from app.db.conexao import criar_engine
from app.formatos import SENHA_MINIMA

RECUSA = 2


class SenhasDiferentes(ValueError):
    """A confirmação não bateu com a primeira digitação."""


def _pedir_senha(pedir=getpass) -> str:
    """Pede duas vezes e confere o tamanho antes de qualquer acesso ao banco."""
    senha = pedir("Senha: ")
    if senha != pedir("Repita a senha: "):
        raise SenhasDiferentes("As duas senhas não são iguais.")
    if len(senha) < SENHA_MINIMA:
        raise SenhaCurta(f"A senha precisa de ao menos {SENHA_MINIMA} caracteres.")
    return senha


def principal(argv: list[str] | None = None, *, pedir_senha=getpass) -> int:
    analisador = argparse.ArgumentParser(
        prog="python -m app.criar_usuario",
        description="Cria um usuário do painel ou troca a senha de um existente.",
    )
    analisador.add_argument("nome", help="Nome de usuário.")
    analisador.add_argument(
        "--trocar-senha",
        action="store_true",
        help="Troca a senha de quem já existe e apaga todas as sessões dele.",
    )
    opcoes = analisador.parse_args(argv)

    try:
        senha = _pedir_senha(pedir_senha)
    except (SenhaInvalida, SenhasDiferentes, EOFError, KeyboardInterrupt) as erro:
        print(f"Senha não aceita: {erro or 'entrada interrompida'}", file=sys.stderr)
        return RECUSA

    engine = criar_engine()
    try:
        with Session(engine) as sessao, sessao.begin():
            if opcoes.trocar_senha:
                troca = trocar_senha(sessao, opcoes.nome, senha)
                print(f"Senha de {troca.usuario} trocada.")
                print(f"{troca.sessoes_apagadas} sessão(ões) apagada(s).")
            else:
                usuario = criar(sessao, opcoes.nome, senha)
                print(f"Usuário {usuario.nome} criado.")
    except (NomeInvalido, SenhaInvalida, UsuarioJaExiste, UsuarioNaoExiste) as erro:
        print(f"{erro}", file=sys.stderr)
        return RECUSA
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
