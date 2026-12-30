"""Entrada transacional das mensagens privadas do Telegram."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Configuracao, ler_configuracao
from app.db.modelos import Mensagem, Ticket
from app.formatos import AutorMensagem, CanalTicket, EstadoDeEnvio, StatusTicket

CONFIRMACAO = "Recebemos sua mensagem. Nossa equipe vai acompanhar seu atendimento."
FORMATO_INVALIDO = "Por favor, envie sua mensagem em texto."
BOAS_VINDAS = "Olá! Envie sua dúvida em texto para abrir um atendimento."
MIDIA_SEM_LEGENDA = "[Foto ou arquivo enviado pelo Telegram]"
AVISO_DIRETO = "aviso_direto"
AVISO_LIMITE = (
    "Você enviou muitas mensagens nesta hora. As próximas mensagens não serão "
    "registradas. Tente novamente mais tarde."
)


def _enfileirar(
    sessao: Session, ticket: Ticket, texto: str, instante: datetime | None = None
) -> None:
    sessao.add(
        Mensagem(
            ticket_id=ticket.id,
            autor=AutorMensagem.SISTEMA,
            texto=texto,
            criado_em=instante or datetime.now(UTC),
            telegram_chat_id=ticket.telegram_chat_id,
            chave_envio=uuid4(),
            envio_estado=EstadoDeEnvio.PENDENTE,
            envio_proxima_tentativa_em=datetime.now(UTC),
        )
    )


def receber(
    sessoes: sessionmaker[Session],
    mensagem: dict,
    configuracao: Configuracao | None = None,
    *,
    agora: datetime | None = None,
) -> bool | str:
    """Confirma no banco antes que o polling avance o offset.

    Retorna False para atualizações fora de chat privado ou sem mensagem.
    """
    chat = mensagem.get("chat") or {}
    if chat.get("type") != "private":
        return False
    chat_id = chat.get("id")
    message_id = mensagem.get("message_id")
    if not isinstance(chat_id, int) or not isinstance(message_id, int):
        return False
    texto = mensagem.get("text")
    if isinstance(texto, str) and texto.strip().split(maxsplit=1)[0:1] == ["/start"]:
        return False
    legenda = mensagem.get("caption")
    conteudo = texto if isinstance(texto, str) and texto.strip() else legenda
    texto_valido = isinstance(conteudo, str) and bool(conteudo.strip())
    texto_recebido = conteudo if texto_valido else MIDIA_SEM_LEGENDA
    instante = agora or datetime.now(UTC)

    with sessoes.begin() as sessao:
        # Serializa a criação de ticket por chat; o índice único do banco é a
        # proteção final contra outros escritores.
        sessao.execute(text("SELECT pg_advisory_xact_lock(:chat)"), {"chat": chat_id})
        duplicata = sessao.scalar(
            select(Mensagem.id).where(
                Mensagem.telegram_chat_id == chat_id,
                Mensagem.telegram_message_id == message_id,
            )
        )
        if duplicata is not None:
            return True
        # Janela fixa de uma hora em UTC. A trava por chat cobre a contagem,
        # o aviso e a gravação da fala aceita na mesma transação.
        inicio_janela = instante.replace(minute=0, second=0, microsecond=0)
        limite = (configuracao or ler_configuracao()).telegram_limite_mensagens_hora
        quantidade = sessao.scalar(
            select(func.count(Mensagem.id)).where(
                Mensagem.telegram_chat_id == chat_id,
                Mensagem.autor == AutorMensagem.CLIENTE,
                Mensagem.criado_em >= inicio_janela,
                Mensagem.criado_em <= instante,
            )
        )
        if quantidade >= limite:
            aviso_enviado = sessao.scalar(
                select(Mensagem.id)
                .where(
                    Mensagem.telegram_chat_id == chat_id,
                    Mensagem.autor == AutorMensagem.SISTEMA,
                    Mensagem.texto == AVISO_LIMITE,
                    Mensagem.criado_em >= inicio_janela,
                )
                .limit(1)
            )
            if aviso_enviado is None:
                ultimo_ticket = sessao.scalar(
                    select(Ticket)
                    .where(Ticket.telegram_chat_id == chat_id)
                    .order_by(Ticket.id.desc())
                    .limit(1)
                )
                if ultimo_ticket is not None:
                    _enfileirar(sessao, ultimo_ticket, AVISO_LIMITE, instante)
            return True
        ticket = sessao.scalar(
            select(Ticket)
            .where(Ticket.telegram_chat_id == chat_id, Ticket.resolvido_em.is_(None))
            .with_for_update()
        )
        novo = ticket is None
        if novo and not texto_valido:
            # Sem ticket não existe linha à qual vincular um aviso da fila.
            return AVISO_DIRETO
        if novo:
            usuario = mensagem.get("from") or {}
            nome = (
                " ".join(
                    parte.strip()
                    for parte in (usuario.get("first_name"), usuario.get("last_name"))
                    if isinstance(parte, str) and parte.strip()
                )[:120]
                or "Cliente do Telegram"
            )
            ticket = Ticket(
                nome=nome,
                email=None,
                canal=CanalTicket.TELEGRAM,
                telegram_chat_id=chat_id,
                mensagem=texto_recebido[:4000],
                proxima_tentativa_em=instante + timedelta(seconds=15),
            )
            sessao.add(ticket)
            sessao.flush()
        elif (
            texto_valido
            and ticket.status == StatusTicket.PENDENTE
            and ticket.tentativas == 0
        ):
            ticket.mensagem = (ticket.mensagem + "\n" + conteudo)[:4000]
            ticket.proxima_tentativa_em = min(
                instante + timedelta(seconds=15),
                ticket.criado_em + timedelta(seconds=60),
            )

        sessao.add(
            Mensagem(
                ticket_id=ticket.id,
                autor=AutorMensagem.CLIENTE,
                texto=texto_recebido,
                criado_em=instante,
                telegram_chat_id=chat_id,
                telegram_message_id=message_id,
            )
        )
        if novo:
            _enfileirar(sessao, ticket, CONFIRMACAO)
        if not texto_valido:
            _enfileirar(sessao, ticket, FORMATO_INVALIDO)
        sessao.flush()
    return True
