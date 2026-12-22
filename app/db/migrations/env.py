"""Configuração do Alembic para o PostgreSQL da aplicação."""

from alembic import context

from app.db.conexao import criar_engine
from app.db.modelos import Base

config = context.config
engine = criar_engine(config.attributes.get("database_url"))


def executar_migracoes() -> None:
    if context.is_offline_mode():
        context.configure(
            url=engine.url,
            target_metadata=Base.metadata,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    with engine.connect() as conexao:
        context.configure(connection=conexao, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


try:
    executar_migracoes()
finally:
    engine.dispose()
