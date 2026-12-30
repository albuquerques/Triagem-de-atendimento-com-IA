"""Guarda e confere a senha do painel com `hashlib.scrypt`.

Sem dependência nova: `bcrypt` e `argon2` entrariam só para isto, e o `scrypt` da
biblioteca padrão resolve com a mesma ideia de custo de memória.

Os parâmetros ficam gravados junto do hash, e não no código. Assim eles podem
subir depois sem invalidar as senhas de quem já existe: a verificação usa os
parâmetros daquela linha, e a próxima troca de senha grava os novos.
"""

import hashlib
import hmac
import secrets
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from threading import BoundedSemaphore

from app.formatos import SENHA_MAXIMA, SENHA_MINIMA

ALGORITMO = "scrypt"
TAMANHO_DO_SAL = 16

# Cerca de 32 MiB por verificação. Subir `n` sobe o custo; os parâmetros vão
# gravados, então a troca não invalida senha nenhuma.
N_PADRAO = 2**15
R_PADRAO = 8
P_PADRAO = 1
DKLEN_PADRAO = 32

# Cada `scrypt` pede uns 32 MiB, então dez logins simultâneos pediriam 320 MiB de
# uma vez e derrubariam o processo — um jeito barato de tirar o painel do ar sem
# acertar nenhuma senha. Duas vagas seguram as demais.
VERIFICACOES_SIMULTANEAS = 2
ESPERA_MAXIMA_SEGUNDOS = 5.0

_vagas = BoundedSemaphore(VERIFICACOES_SIMULTANEAS)


class SenhaInvalida(ValueError):
    """A senha não cabe nos limites de tamanho."""


class SenhaCurta(SenhaInvalida):
    """A senha não alcança o mínimo de caracteres."""


class SenhaLonga(SenhaInvalida):
    """A senha passa do máximo de caracteres."""


class HashIlegivel(ValueError):
    """O campo gravado não está no formato que esta versão sabe ler."""


class MuitasVerificacoes(Exception):
    """As vagas de verificação estão ocupadas há tempo demais."""


@dataclass(frozen=True)
class Parametros:
    """O custo de uma derivação, do jeito que ele é gravado na linha."""

    n: int = N_PADRAO
    r: int = R_PADRAO
    p: int = P_PADRAO
    dklen: int = DKLEN_PADRAO

    @property
    def maxmem(self) -> int:
        """O que o OpenSSL exige para `n`, `r` e `p`, e não só `128 * n * r`."""
        return 128 * self.r * (self.n + self.p + 2)

    def em_texto(self) -> str:
        return f"n={self.n},r={self.r},p={self.p},dklen={self.dklen}"

    @classmethod
    def de_texto(cls, texto: str) -> "Parametros":
        try:
            campos = dict(parte.split("=", 1) for parte in texto.split(","))
            return cls(
                n=int(campos["n"]),
                r=int(campos["r"]),
                p=int(campos["p"]),
                dklen=int(campos["dklen"]),
            )
        except (KeyError, ValueError) as erro:
            raise HashIlegivel(f"Parâmetros do hash ilegíveis: {erro}") from None


def _derivar(senha: str, sal: bytes, parametros: Parametros) -> bytes:
    return hashlib.scrypt(
        senha.encode("utf-8"),
        salt=sal,
        n=parametros.n,
        r=parametros.r,
        p=parametros.p,
        dklen=parametros.dklen,
        maxmem=parametros.maxmem,
    )


def _com_vaga(funcao, *argumentos):
    """Roda a derivação dentro de uma das vagas, ou recusa em vez de pendurar."""
    if not _vagas.acquire(timeout=ESPERA_MAXIMA_SEGUNDOS):
        raise MuitasVerificacoes(
            "Há verificações de senha demais ao mesmo tempo; tente de novo."
        )
    try:
        return funcao(*argumentos)
    finally:
        _vagas.release()


def conferir_tamanho(senha: str) -> None:
    """Recusa senha curta ou longa demais **antes** de gastar qualquer derivação.

    O piso é o que defende o login de senha adivinhável. O teto defende o
    processo: o `scrypt` deriva sobre a senha inteira, então um campo sem teto
    deixaria mandar megabytes e cobrar o custo deles do servidor — e ainda por
    cima pelo lado de dentro do semáforo.
    """
    if len(senha) < SENHA_MINIMA:
        raise SenhaCurta(f"A senha precisa de ao menos {SENHA_MINIMA} caracteres.")
    if len(senha) > SENHA_MAXIMA:
        raise SenhaLonga(f"A senha passa de {SENHA_MAXIMA} caracteres.")


def gerar_hash(senha: str, parametros: Parametros | None = None) -> str:
    """Devolve o campo pronto para gravar, com os parâmetros junto do hash."""
    conferir_tamanho(senha)
    usados = parametros or Parametros()
    sal = secrets.token_bytes(TAMANHO_DO_SAL)
    derivado = _com_vaga(_derivar, senha, sal, usados)
    return "$".join(
        (
            ALGORITMO,
            usados.em_texto(),
            urlsafe_b64encode(sal).decode("ascii").rstrip("="),
            urlsafe_b64encode(derivado).decode("ascii").rstrip("="),
        )
    )


def _decodificar(texto: str) -> bytes:
    return urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def conferir(senha: str, guardado: str) -> bool:
    """Compara a senha com o hash gravado, usando os parâmetros daquela linha.

    A comparação é com `hmac.compare_digest` para o tempo não contar quantos
    bytes bateram.
    """
    partes = guardado.split("$")
    if len(partes) != 4 or partes[0] != ALGORITMO:
        raise HashIlegivel("O hash gravado não é um `scrypt` desta versão.")
    parametros = Parametros.de_texto(partes[1])
    try:
        sal = _decodificar(partes[2])
        esperado = _decodificar(partes[3])
    except (ValueError, TypeError) as erro:
        raise HashIlegivel(f"Sal ou hash ilegível: {erro}") from None

    derivado = _com_vaga(_derivar, senha, sal, parametros)
    return hmac.compare_digest(derivado, esperado)


def gastar_verificacao_descartavel() -> None:
    """Paga o mesmo custo de uma verificação, para um usuário que não existe.

    Sem isto, a diferença de tempo entre "senha errada" e "usuário inexistente"
    diria quais nomes existem. Também passa pelas vagas, senão seria a porta que
    o semáforo acabou de fechar.
    """
    _com_vaga(
        _derivar,
        secrets.token_urlsafe(16),
        secrets.token_bytes(TAMANHO_DO_SAL),
        Parametros(),
    )
