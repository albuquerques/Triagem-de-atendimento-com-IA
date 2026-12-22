"""Modelos persistidos pela API e pelo worker."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket


class Base(DeclarativeBase):
    pass


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        sa.CheckConstraint("tentativas >= 0", name="ck_tickets_tentativas"),
        sa.CheckConstraint(
            "resolvido_em IS NULL OR status = 'classificado'",
            name="ck_tickets_resolvido_classificado",
        ),
        sa.Index(
            "ix_tickets_pendentes",
            "proxima_tentativa_em",
            "id",
            postgresql_where=sa.text("status = 'pendente'"),
        ),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(sa.Text)
    email: Mapped[str] = mapped_column(sa.Text)
    mensagem: Mapped[str] = mapped_column(sa.Text)
    status: Mapped[StatusTicket] = mapped_column(
        sa.Enum(
            StatusTicket,
            name="ck_tickets_status",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        ),
        server_default=StatusTicket.PENDENTE.value,
    )
    tentativas: Mapped[int] = mapped_column(server_default=sa.text("0"))
    proxima_tentativa_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    resolvido_em: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class Classificacao(Base):
    __tablename__ = "classificacoes"
    __table_args__ = (sa.Index("ix_classificacoes_ticket_id", "ticket_id"),)

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("tickets.id"))
    origem: Mapped[OrigemClassificacao] = mapped_column(
        sa.Enum(
            OrigemClassificacao,
            name="ck_classificacoes_origem",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    categoria: Mapped[Categoria] = mapped_column(
        sa.Enum(
            Categoria,
            name="ck_classificacoes_categoria",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    prioridade: Mapped[Prioridade] = mapped_column(
        sa.Enum(
            Prioridade,
            name="ck_classificacoes_prioridade",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    assunto: Mapped[str] = mapped_column(sa.Text)
    resposta_sugerida: Mapped[str | None] = mapped_column(sa.Text)
    modelo: Mapped[str | None] = mapped_column(sa.Text)
    versao_prompt: Mapped[str | None] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class TentativaIA(Base):
    __tablename__ = "tentativas_ia"
    __table_args__ = (sa.Index("ix_tentativas_ia_ticket_id", "ticket_id"),)

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("tickets.id"))
    resultado: Mapped[str] = mapped_column(sa.Text)
    erro: Mapped[str | None] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
