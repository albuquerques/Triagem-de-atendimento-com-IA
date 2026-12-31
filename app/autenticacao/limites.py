"""Conta tentativas de login e tickets do formulário, por janela de tempo.

Os contadores ficam no PostgreSQL, e não em memória do processo: a API pode subir
em mais de um processo, e um contador por processo multiplicaria o limite pelo
número deles. O banco já é a fila do projeto; ser também o contador não
acrescenta peça nenhuma.

Uma linha por evento, e as linhas são apagadas ao fim da janela, na mesma escrita
que acrescenta a próxima. Sem a limpeza, a tabela só cresce guardando justamente
o que não se quer guardar. **A limpeza é por tipo**: cada tipo tem a sua janela,
e apagar as linhas de todos os tipos usando a janela do tipo da vez liberaria um
endereço bloqueado — uma falha de login, de janela curta, apagaria os tickets do
formulário, de janela longa.

Conferir e registrar são **uma operação só**, com trava por endereço e em
transação curta. Conferir, derivar a senha e só então registrar deixaria
tentativas simultâneas furarem o limite: todas leriam o mesmo contador antes de
qualquer uma escrever, e doze pedidos ao mesmo tempo passariam com o limite em
cinco. A trava é por endereço porque é esse o balde, e a transação fecha antes do
`scrypt`: uma trava presa durante a derivação enfileiraria os logins de todo
mundo atrás dos 32 MiB de um só.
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

# Classe da trava consultiva dos contadores. O PostgreSQL separa as travas de
# dois inteiros das de um só, então este número não briga com o `TRAVA_TETO_IA`
# do worker nem com nenhuma outra trava de chave única.
TRAVA_LIMITES = 34_401


@dataclass(frozen=True)
class Bloqueio:
    """O limite que estourou e quanto falta para ele liberar."""

    tipo: TipoDeLimite
    espera_segundos: int


@dataclass(frozen=True)
class Tentativa:
    """A tentativa já registrada, com as linhas que ela acrescentou.

    Quem acerta a senha devolve esta tentativa a `descartar`, e as linhas sem as
    quais ela nunca existiu saem da contagem. Quem erra não devolve nada: as
    linhas ficam, e são elas a falha contada.
    """

    ids: tuple[int, ...]


def normalizar_endereco(endereco: str) -> str:
    """IPv4 inteiro; IPv6 pelo prefixo /64, que é o que identifica o cliente.

    **Um IPv4 mapeado em IPv6 volta a ser o IPv4 que ele é.** Um soquete de pilha
    dupla entrega todo cliente IPv4 como `::ffff:a.b.c.d`, e tratar isso como
    IPv6 jogaria o `/64` inteiro em um balde só: todos os endereços mapeados
    viram `::/64`. Seriam dois estragos ao mesmo tempo — o mesmo cliente
    ganharia um segundo balde conforme a forma que chegasse, e, pior, clientes
    sem relação nenhuma passariam a dividir o balde do limite por IP, de modo
    que vinte falhas de um trancariam todos os outros. É a negação de serviço
    que o contrato queria evitar quando recusou o contador só por usuário.
    """
    try:
        analisado = ip_address(endereco.strip())
    except ValueError:
        # Um endereço que não se lê ainda precisa de um balde, senão quem manda
        # lixo no cabeçalho escapa do limite. Todos caem no mesmo.
        return f"invalido:{endereco.strip()[:64]}"
    if isinstance(analisado, IPv6Address):
        if analisado.ipv4_mapped is not None:
            return str(analisado.ipv4_mapped)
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


def limpar(sessao: Session, tipo: TipoDeLimite, *, antes_de: datetime) -> int:
    """Apaga as linhas **daquele tipo** que já saíram da janela dele.

    O tipo não é detalhe: cada um tem a sua janela — 15 minutos no login, 60 no
    formulário —, e apagar sem filtrar usaria a janela de quem está escrevendo
    para julgar a linha de quem não está. Uma falha de login apagaria tickets do
    formulário com menos de uma hora e devolveria o balde cheio a um endereço que
    estava bloqueado.
    """
    return sessao.execute(
        delete(LimiteDeAcesso).where(
            LimiteDeAcesso.tipo == tipo,
            LimiteDeAcesso.criado_em <= antes_de,
        )
    ).rowcount


def _chave_da_trava(endereco_hash: str) -> int:
    """Os 32 bits altos do hash, com sinal, que é o que `pg_advisory` aceita."""
    bruto = int(endereco_hash[:8], 16)
    return bruto - 2**32 if bruto >= 2**31 else bruto


def _travar(sessao: Session, endereco_hash: str) -> None:
    """Segura o endereço até o fim da transação, que é curta de propósito.

    Sem ela, duas tentativas simultâneas leem o mesmo contador antes de qualquer
    uma escrever, e as duas passam. Com ela, a segunda espera a primeira gravar e
    vê o contador já somado. A trava é por endereço porque é esse o balde: quem
    vem de outro endereço não espera por ninguém.
    """
    sessao.execute(
        select(
            func.pg_advisory_xact_lock(TRAVA_LIMITES, _chave_da_trava(endereco_hash))
        )
    )


def _reservar(
    sessao: Session,
    baldes: tuple[tuple[TipoDeLimite, int, str | None], ...],
    *,
    endereco: str,
    janela_minutos: int,
    agora: datetime | None = None,
) -> Bloqueio | Tentativa:
    """Confere todos os baldes e, se couber, já registra a tentativa em todos.

    É uma operação só, e **termina a transação antes de voltar**: o `scrypt` de
    quem chamou roda com a trava já solta. Recusa sem registrar nada — a
    tentativa barrada não pode engordar o contador que a barrou, senão o limite
    se renovaria sozinho a cada batida na porta.
    """
    instante = agora or datetime.now(UTC)
    desde = instante - timedelta(minutes=janela_minutos)
    endereco_hash = hash_do_endereco(endereco)

    _travar(sessao, endereco_hash)
    for tipo, teto, nome in baldes:
        if _contar(sessao, tipo, endereco_hash, nome, desde) < teto:
            continue
        primeiro = _mais_antigo(sessao, tipo, endereco_hash, nome, desde)
        libera_em = (primeiro or desde) + timedelta(minutes=janela_minutos)
        espera = max(1, int((libera_em - instante).total_seconds()) + 1)
        sessao.commit()
        return Bloqueio(tipo=tipo, espera_segundos=espera)

    linhas = []
    for tipo, _teto, nome in baldes:
        limpar(sessao, tipo, antes_de=desde)
        linha = LimiteDeAcesso(
            tipo=tipo,
            endereco_hash=endereco_hash,
            usuario=nome,
            criado_em=instante,
        )
        sessao.add(linha)
        linhas.append(linha)
    sessao.flush()
    ids = tuple(linha.id for linha in linhas)
    sessao.commit()
    return Tentativa(ids=ids)


def reservar_tentativa_de_login(
    sessao: Session,
    *,
    usuario: str,
    endereco: str,
    teto_usuario_ip: int,
    teto_ip: int,
    janela_minutos: int,
    agora: datetime | None = None,
) -> Bloqueio | Tentativa:
    """Os dois contadores do login, conferidos e registrados de uma vez só.

    **Nunca um contador só por usuário.** Um contador por nome deixaria qualquer
    pessoa, de qualquer lugar, travar o acesso do dono do sistema só errando a
    senha dele cinco vezes. O par usuário + IP tranca o atacante sem trancar quem
    está em outro endereço, e o limite por IP é o que ainda alcança a varredura
    de nomes inexistentes.

    A tentativa é registrada **antes** do `scrypt`, não depois: conferir, derivar
    e então registrar deixa doze tentativas simultâneas passarem por um limite de
    cinco, porque as doze leem o contador antes de a primeira escrever. Quem
    acerta a senha devolve a `Tentativa` a `descartar`.
    """
    return _reservar(
        sessao,
        (
            (TipoDeLimite.LOGIN_USUARIO_IP, teto_usuario_ip, usuario),
            (TipoDeLimite.LOGIN_IP, teto_ip, None),
        ),
        endereco=endereco,
        janela_minutos=janela_minutos,
        agora=agora,
    )


def reservar_tentativa_de_formulario(
    sessao: Session,
    *,
    endereco: str,
    teto: int,
    janela_minutos: int,
    agora: datetime | None = None,
) -> Bloqueio | Tentativa:
    """O limite por IP do formulário público, pelo mesmo caminho do login.

    Um caminho só, e não dois: era o segundo caminho que deixava as tentativas
    simultâneas passarem. Aqui ninguém chama `descartar` — o ticket aceito é
    justamente o evento que se quer contar.
    """
    return _reservar(
        sessao,
        ((TipoDeLimite.FORMULARIO_IP, teto, None),),
        endereco=endereco,
        janela_minutos=janela_minutos,
        agora=agora,
    )


def descartar(sessao: Session, tentativa: Tentativa) -> int:
    """Tira da contagem a tentativa que deu certo.

    Não fecha a transação: quem acerta a senha ainda vai abrir a sessão e apagar
    as vencidas, e as três coisas cabem na mesma escrita.
    """
    if not tentativa.ids:
        return 0
    return sessao.execute(
        delete(LimiteDeAcesso).where(LimiteDeAcesso.id.in_(tentativa.ids))
    ).rowcount
