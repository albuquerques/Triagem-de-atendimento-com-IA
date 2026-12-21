"""Conexões síncronas com Psycopg 3."""

from os import environ

from sqlalchemy import create_engine, make_url
from sqlalchemy.engine import Engine


def criar_engine(database_url: str | None = None) -> Engine:
    url = make_url(database_url if database_url is not None else environ["DATABASE_URL"])
    if url.drivername != "postgresql+psycopg":
        raise ValueError("Use postgresql+psycopg na URL do banco.")
    return create_engine(url, pool_pre_ping=True)
