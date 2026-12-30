"""Cria, confere e apaga as sessões do painel.

O token é aleatório e não carrega informação: é só uma chave de linha. A tabela
guarda o **hash** dele, nunca o token — `sha256` basta, porque 256 bits de
aleatoriedade não têm o que ser adivinhado por força bruta, e um hash caro
custaria tempo em toda requisição do painel.

Quem decide a validade é a linha, não o cookie. A API confere `expira_em` em toda
requisição: cookie é dado do cliente, e dado do cliente não decide validade.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.modelos import Sessao, Usuario

TAMANHO_DO_TOKEN = 32


@dataclass(frozen=True)
class SessaoAberta:
    """O que o login devolve: o token para o cookie e a linha que o sustenta."""

    token: str
    sessao_id: int
    usuario_id: int
    usuario: str
    expira_em: datetime


def gerar_token() -> str:
    return secrets.token_urlsafe(TAMANHO_DO_TOKEN)


def hash_do_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def abrir(
    sessao: Session,
    usuario: Usuario,
    *,
    validade_horas: int,
    agora: datetime | None = None,
) -> SessaoAberta:
    """Grava uma sessão e devolve o token, que não volta a existir depois daqui."""
    instante = agora or datetime.now(UTC)
    token = gerar_token()
    expira_em = instante + timedelta(hours=validade_horas)
    linha = Sessao(
        usuario_id=usuario.id,
        token_hash=hash_do_token(token),
        criado_em=instante,
        expira_em=expira_em,
    )
    sessao.add(linha)
    sessao.flush()
    return SessaoAberta(
        token=token,
        sessao_id=linha.id,
        usuario_id=usuario.id,
        usuario=usuario.nome,
        expira_em=expira_em,
    )


def usuario_da_sessao(
    sessao: Session, token: str, *, agora: datetime | None = None
) -> Usuario | None:
    """O usuário de uma sessão vigente, ou nada se o token não vale mais.

    A vigência sai de `expira_em`, mesmo que o cookie tenha chegado: uma sessão
    vencida responde 401 ainda que o navegador não a tenha descartado.
    """
    instante = agora or datetime.now(UTC)
    return sessao.scalar(
        select(Usuario)
        .join(Sessao, Sessao.usuario_id == Usuario.id)
        .where(Sessao.token_hash == hash_do_token(token), Sessao.expira_em > instante)
    )


def fechar(sessao: Session, token: str) -> int:
    """Sair apaga a linha, em vez de marcá-la vencida.

    O que não existe não volta a valer por engano, e o painel é sessão por
    cookie: não há histórico que precise da linha antiga.
    """
    resultado = sessao.execute(
        delete(Sessao).where(Sessao.token_hash == hash_do_token(token))
    )
    return resultado.rowcount


def apagar_vencidas(sessao: Session, *, agora: datetime | None = None) -> int:
    """Tira da tabela as sessões que já não valem.

    Roda a cada login, que é a hora certa: já há uma escrita na tabela, o custo
    entra em uma rota que não é quente, e nenhuma tarefa agendada precisa existir
    só para isso. Sem a limpeza, a tabela só cresce e um dump antigo carrega hash
    de sessão de meses atrás.
    """
    instante = agora or datetime.now(UTC)
    return sessao.execute(delete(Sessao).where(Sessao.expira_em <= instante)).rowcount


def apagar_do_usuario(sessao: Session, usuario_id: int) -> int:
    """Fecha todas as sessões de um usuário, vencidas ou não.

    É o que a troca de senha faz: quem troca a senha está quase sempre tirando
    alguém de dentro, e uma sessão que sobrevivesse à troca manteria aberta
    exatamente a porta que a troca queria fechar.
    """
    return sessao.execute(
        delete(Sessao).where(Sessao.usuario_id == usuario_id)
    ).rowcount
