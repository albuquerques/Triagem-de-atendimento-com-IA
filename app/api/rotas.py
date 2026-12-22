"""Rotas JSON da API. Todas ficam sob o prefixo /api."""

from fastapi import APIRouter, status

from app.api.dependencias import SessaoDaApi
from app.api.esquemas import NovoTicket, TicketCriado
from app.db.modelos import Ticket

roteador = APIRouter(prefix="/api")


@roteador.get("/saude")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}


@roteador.post("/tickets", status_code=status.HTTP_201_CREATED)
def criar_ticket(dados: NovoTicket, sessao: SessaoDaApi) -> TicketCriado:
    """Grava o ticket como pendente e confirma o envio.

    A classificação fica a cargo do worker, que lê a fila depois. Por isso a
    confirmação não chama a IA e não muda se ela estiver indisponível.
    """
    ticket = Ticket(nome=dados.nome, email=dados.email, mensagem=dados.mensagem)
    sessao.add(ticket)
    sessao.flush()
    # Lê o status e a data que o banco preencheu, para confirmar o que ficou gravado.
    sessao.refresh(ticket)
    sessao.commit()
    return TicketCriado.model_validate(ticket)
