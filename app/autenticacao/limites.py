"""Conta tentativas de login e tickets do formulário, por janela de tempo.

Os contadores ficam no PostgreSQL, e não em memória do processo: a API pode subir
em mais de um processo, e um contador por processo multiplicaria o limite pelo
número deles. O banco já é a fila do projeto; ser também o contador não
acrescenta peça nenhuma.

Uma linha por evento, e as linhas são apagadas ao fim da janela, na mesma escrita
que acrescenta a próxima. Sem a limpeza, a tabela só cresce guardando justamente
o que não se quer guardar.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address, ip_address

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.modelos import LimiteDeAcesso
from app.formatos import TipoDeLimite

# Um provedor entrega um /64 ou maior a cada cliente, então contar por endereço
# daria a um visitante bilhões de baldes e o limite não existiria.
PREFIXO_IPV6 = 64


@dataclass(frozen=True)
class Bloqueio:
    """O limite que estourou e quanto falta para ele liberar."""

    tipo: TipoDeLimite
    espera_segundos: int


def normalizar_endereco(endereco: str) -> str:
    """IPv4 inteiro; IPv6 pelo prefixo /64, que é o que identifica o cliente."""
    try:
        analisado = ip_address(endereco.strip())
    except ValueError:
        # Um endereço que não se lê ainda precisa de um balde, senão quem manda
        # lixo no cabeçalho escapa do limite. Todos caem no mesmo.
        return f"invalido:{endereco.strip()[:64]}"
    if isinstance(analisado, IPv6Address):
        rede = int(analisado) >> (128 - PREFIXO_IPV6) << (128 - PREFIXO_IPV6)
        return f"{IPv6Address(rede)}/{PREFIXO_IPV6}"
    return str(analisado)


def hash_do_endereco(endereco: str) -> str:
    """`sha256` da forma normalizada.

    Tira o endereço em claro da tabela e dos backups. **Não é segredo contra quem
    tem o banco**: o espaço do IPv4 é pequeno o bastante para ser varrido
    inteiro. O que limita a exposição é a linha viver minutos.
    """
    return hashlib.sha256(normalizar_endereco(endereco).encode("utf-8")).hexdigest()


def _contar(
    sessao: Session,
    tipo: TipoDeLimite,
    endereco_hash: str,
    usuario: str | None,
    desde: datetime,
) -> int:
    consulta = select(func.count()).where(
        LimiteDeAcesso.tipo == tipo,
        LimiteDeAcesso.endereco_hash == endereco_hash,
        LimiteDeAcesso.criado_em > desde,
    )
    if usuario is not None:
        consulta = consulta.where(LimiteDeAcesso.usuario == usuario)
    return sessao.scalar(consulta) or 0


def _mais_antigo(
    sessao: Session,
    tipo: TipoDeLimite,
    endereco_hash: str,
    usuario: str | None,
    desde: datetime,
) -> datetime | None:
    consulta = select(func.min(LimiteDeAcesso.criado_em)).where(
        LimiteDeAcesso.tipo == tipo,
        LimiteDeAcesso.endereco_hash == endereco_hash,
        LimiteDeAcesso.criado_em > desde,
    )
    if usuario is not None:
        consulta = consulta.where(LimiteDeAcesso.usuario == usuario)
    return sessao.scalar(consulta)


def limpar(sessao: Session, *, antes_de: datetime) -> int:
    """Apaga as linhas que já saíram de toda janela."""
    return sessao.execute(
        delete(LimiteDeAcesso).where(LimiteDeAcesso.criado_em <= antes_de)
    ).rowcount


def registrar(
    sessao: Session,
    tipo: TipoDeLimite,
    endereco: str,
    *,
    usuario: str | None = None,
    agora: datetime | None = None,
    janela_minutos: int,
) -> None:
    """Acrescenta o evento e, na mesma escrita, apaga o que saiu da janela."""
    instante = agora or datetime.now(UTC)
    limpar(sessao, antes_de=instante - timedelta(minutes=janela_minutos))
    sessao.add(
        LimiteDeAcesso(
            tipo=tipo,
            endereco_hash=hash_do_endereco(endereco),
            usuario=usuario,
            criado_em=instante,
        )
    )
    sessao.flush()


def conferir_login(
    sessao: Session,
    *,
    usuario: str,
    endereco: str,
    teto_usuario_ip: int,
    teto_ip: int,
    janela_minutos: int,
    agora: datetime | None = None,
) -> Bloqueio | None:
    """Os dois contadores do login. **Nunca um só por usuário.**

    Um contador por nome deixaria qualquer pessoa, de qualquer lugar, travar o
    acesso do dono do sistema só errando a senha dele cinco vezes. O par usuário
    + IP tranca o atacante sem trancar quem está em outro endereço, e o limite
    por IP é o que ainda alcança a varredura de nomes inexistentes.

    É conferido **antes** do `scrypt`: ao contrário, a tentativa barrada ainda
    pagaria os 32 MiB e o limite deixaria de ser defesa para virar o ataque.
    """
    instante = agora or datetime.now(UTC)
    desde = instante - timedelta(minutes=janela_minutos)
    endereco_hash = hash_do_endereco(endereco)

    for tipo, teto, nome in (
        (TipoDeLimite.LOGIN_USUARIO_IP, teto_usuario_ip, usuario),
        (TipoDeLimite.LOGIN_IP, teto_ip, None),
    ):
        if _contar(sessao, tipo, endereco_hash, nome, desde) < teto:
            continue
        primeiro = _mais_antigo(sessao, tipo, endereco_hash, nome, desde)
        libera_em = (primeiro or desde) + timedelta(minutes=janela_minutos)
        espera = max(1, int((libera_em - instante).total_seconds()) + 1)
        return Bloqueio(tipo=tipo, espera_segundos=espera)
    return None


def registrar_falha_de_login(
    sessao: Session,
    *,
    usuario: str,
    endereco: str,
    janela_minutos: int,
    agora: datetime | None = None,
) -> None:
    """Uma falha conta nos dois baldes: no do par e no do endereço."""
    instante = agora or datetime.now(UTC)
    registrar(
        sessao,
        TipoDeLimite.LOGIN_USUARIO_IP,
        endereco,
        usuario=usuario,
        agora=instante,
        janela_minutos=janela_minutos,
    )
    registrar(
        sessao,
        TipoDeLimite.LOGIN_IP,
        endereco,
        agora=instante,
        janela_minutos=janela_minutos,
    )


def conferir_formulario(
    sessao: Session,
    *,
    endereco: str,
    teto: int,
    janela_minutos: int,
    agora: datetime | None = None,
) -> Bloqueio | None:
    """O limite por IP do formulário público, no mesmo contador."""
    instante = agora or datetime.now(UTC)
    desde = instante - timedelta(minutes=janela_minutos)
    endereco_hash = hash_do_endereco(endereco)
    if _contar(sessao, TipoDeLimite.FORMULARIO_IP, endereco_hash, None, desde) < teto:
        return None
    primeiro = _mais_antigo(
        sessao, TipoDeLimite.FORMULARIO_IP, endereco_hash, None, desde
    )
    libera_em = (primeiro or desde) + timedelta(minutes=janela_minutos)
    return Bloqueio(
        tipo=TipoDeLimite.FORMULARIO_IP,
        espera_segundos=max(1, int((libera_em - instante).total_seconds()) + 1),
    )
