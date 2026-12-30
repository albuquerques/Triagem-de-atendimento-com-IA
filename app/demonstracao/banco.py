"""Conexão exclusiva da demonstração, com trava antes de abrir o banco."""

from os import environ

from sqlalchemy import make_url

from app.db.conexao import criar_engine


def url_demonstracao() -> str:
    url = environ.get("DEMONSTRACAO_DATABASE_URL")
    if not url:
        raise ValueError("DEMONSTRACAO_DATABASE_URL é obrigatória na demonstração.")
    principal = environ.get("DATABASE_URL")
    if principal and make_url(url) == make_url(principal):
        raise ValueError(
            "DEMONSTRACAO_DATABASE_URL deve ser diferente de DATABASE_URL."
        )
    return url


def criar_engine_demonstracao():
    """Abre apenas a URL validada da demonstração."""
    return criar_engine(url_demonstracao())
