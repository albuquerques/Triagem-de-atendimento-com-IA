"""Cria usuário e troca senha, sem passar por tela nenhuma."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.autenticacao.senha import conferir_tamanho, gerar_hash
from app.autenticacao.sessoes import apagar_do_usuario
from app.db.modelos import Usuario
from app.formatos import NOME_DE_USUARIO_MAXIMO


class NomeInvalido(ValueError):
    """O nome está em branco ou é maior que o limite."""


class UsuarioJaExiste(ValueError):
    """Já há um usuário com esse nome."""


class UsuarioNaoExiste(ValueError):
    """Não há usuário com esse nome para trocar a senha."""


@dataclass(frozen=True)
class TrocaDeSenha:
    """O que a troca fez, para o comando poder dizer em voz alta."""

    usuario: str
    sessoes_apagadas: int


def conferir_nome(nome: str) -> str:
    limpo = nome.strip()
    if not 1 <= len(limpo) <= NOME_DE_USUARIO_MAXIMO:
        raise NomeInvalido(
            f"O nome precisa ter de 1 a {NOME_DE_USUARIO_MAXIMO} caracteres."
        )
    return limpo


def buscar(sessao: Session, nome: str) -> Usuario | None:
    return sessao.scalar(select(Usuario).where(Usuario.nome == nome.strip()))


def criar(sessao: Session, nome: str, senha: str) -> Usuario:
    """Cria o usuário, recusando nome repetido antes de derivar a senha."""
    limpo = conferir_nome(nome)
    conferir_tamanho(senha)
    if buscar(sessao, limpo) is not None:
        raise UsuarioJaExiste(f"Já existe um usuário chamado {limpo}.")
    usuario = Usuario(nome=limpo, senha_hash=gerar_hash(senha))
    sessao.add(usuario)
    sessao.flush()
    return usuario


def trocar_senha(
    sessao: Session, nome: str, senha: str, *, agora: datetime | None = None
) -> TrocaDeSenha:
    """Troca a senha e **apaga todas as sessões daquele usuário**.

    Quem troca a senha está quase sempre tirando alguém de dentro; uma sessão que
    sobrevivesse à troca manteria aberta exatamente a porta que a troca queria
    fechar.
    """
    limpo = conferir_nome(nome)
    conferir_tamanho(senha)
    usuario = buscar(sessao, limpo)
    if usuario is None:
        raise UsuarioNaoExiste(f"Não existe usuário chamado {limpo}.")
    usuario.senha_hash = gerar_hash(senha)
    usuario.senha_trocada_em = agora or datetime.now(UTC)
    apagadas = apagar_do_usuario(sessao, usuario.id)
    sessao.flush()
    return TrocaDeSenha(usuario=limpo, sessoes_apagadas=apagadas)
