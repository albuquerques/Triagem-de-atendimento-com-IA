"""Conexão exclusiva da demonstração e verificação da identidade do banco."""

from os import environ

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.db.conexao import criar_engine


def url_demonstracao() -> str:
    url = environ.get("DEMONSTRACAO_DATABASE_URL")
    if not url:
        raise ValueError("DEMONSTRACAO_DATABASE_URL é obrigatória na demonstração.")
    return url


def criar_engine_demonstracao():
    """Abre apenas a URL da demonstração; o banco é validado antes da escrita."""
    return criar_engine(url_demonstracao())


def conferir_banco_demonstracao() -> str:
    """Confere a identidade do banco e devolve a URL, sem escrever nada.

    Existe para quem precisa da conferência **antes** de abrir a sessão que vai
    escrever — a subida do serviço, que migra. A migração é escrita como
    qualquer outra: conferir depois dela deixaria um banco alheio com o esquema
    inteiro criado antes de o processo dizer não.
    """
    url = url_demonstracao()
    banco = criar_engine(url)
    try:
        with banco.connect() as conexao:
            validar_banco_demonstracao(conexao)
    finally:
        banco.dispose()
    return url


def _identidade(conexao: Connection) -> tuple[int, str]:
    identificador = conexao.scalar(text("SELECT system_identifier FROM pg_control_system()"))
    nome = conexao.scalar(text("SELECT current_database()"))
    if identificador is None or not nome:
        raise ValueError("Não foi possível identificar o banco PostgreSQL.")
    return identificador, nome


def validar_banco_demonstracao(conexao: Connection) -> None:
    """Recusa um banco real ou indistinguível, usando a conexão que será escrita."""
    try:
        identidade_demo = _identidade(conexao)
    except Exception as erro:
        raise ValueError(
            "Não foi possível identificar o banco da demonstração; recarga recusada."
        ) from erro
    if not identidade_demo[1].endswith("_demonstracao"):
        raise ValueError(
            "O banco da demonstração deve terminar em _demonstracao; recarga recusada."
        )

    url_principal = environ.get("DATABASE_URL")
    if not url_principal:
        return
    try:
        principal = criar_engine(url_principal)
        try:
            with principal.connect() as conexao_principal:
                identidade_principal = _identidade(conexao_principal)
        finally:
            principal.dispose()
    except Exception as erro:
        raise ValueError(
            "Não foi possível identificar DATABASE_URL; recarga recusada."
        ) from erro
    if identidade_demo == identidade_principal:
        raise ValueError(
            "DEMONSTRACAO_DATABASE_URL aponta para o mesmo banco de DATABASE_URL; "
            "recarga recusada."
        )
