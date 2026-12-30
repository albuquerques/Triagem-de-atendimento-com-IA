"""Senha: `scrypt` da biblioteca padrão, parâmetros junto do hash e o semáforo.

Nada aqui toca banco: a regra da senha é testável sem subir nada.
"""

import threading
import time

import pytest

from app.autenticacao import senha as modulo
from app.autenticacao.senha import (
    HashIlegivel,
    Parametros,
    SenhaCurta,
    SenhaLonga,
    conferir,
    gastar_verificacao_descartavel,
    gerar_hash,
)
from app.formatos import SENHA_MAXIMA, SENHA_MINIMA

# Parâmetros baratos: o custo real é testado uma vez, nos padrões.
BARATOS = Parametros(n=2**10, r=8, p=1, dklen=32)
SENHA = "senha-ficticia-123"


def test_o_mesmo_texto_com_sais_diferentes_gera_hashes_diferentes():
    primeiro = gerar_hash(SENHA, BARATOS)
    segundo = gerar_hash(SENHA, BARATOS)

    assert primeiro != segundo
    assert conferir(SENHA, primeiro)
    assert conferir(SENHA, segundo)


def test_confere_a_senha_certa_e_recusa_a_errada():
    guardado = gerar_hash(SENHA, BARATOS)

    assert conferir(SENHA, guardado)
    assert not conferir(SENHA + "x", guardado)
    assert not conferir("", guardado)


def test_os_parametros_ficam_gravados_junto_do_hash():
    guardado = gerar_hash(SENHA, BARATOS)

    algoritmo, parametros, sal, derivado = guardado.split("$")
    assert algoritmo == "scrypt"
    assert Parametros.de_texto(parametros) == BARATOS
    assert sal and derivado
    # Nem a senha nem nada legível dela aparece no campo gravado.
    assert SENHA not in guardado


def test_hash_com_parametros_antigos_continua_valido_depois_de_subirem():
    """O custo pode subir sem invalidar a senha de quem já existe."""
    antigo = gerar_hash(SENHA, Parametros(n=2**10, r=8, p=1, dklen=32))

    assert conferir(SENHA, antigo)

    novo = gerar_hash(SENHA, Parametros(n=2**12, r=8, p=1, dklen=32))

    # O antigo segue valendo; os dois convivem, cada um com o seu custo.
    assert conferir(SENHA, antigo)
    assert conferir(SENHA, novo)
    assert Parametros.de_texto(antigo.split("$")[1]).n == 2**10
    assert Parametros.de_texto(novo.split("$")[1]).n == 2**12


@pytest.mark.parametrize("tamanho", [0, 1, SENHA_MINIMA - 1])
def test_senha_mais_curta_que_o_minimo_e_recusada(tamanho):
    with pytest.raises(SenhaCurta, match=str(SENHA_MINIMA)):
        gerar_hash("a" * tamanho, BARATOS)


def test_senha_no_minimo_exato_e_aceita():
    guardado = gerar_hash("a" * SENHA_MINIMA, BARATOS)

    assert conferir("a" * SENHA_MINIMA, guardado)


@pytest.mark.parametrize("tamanho", [SENHA_MAXIMA + 1, SENHA_MAXIMA * 100])
def test_senha_maior_que_o_maximo_e_recusada_antes_de_derivar(tamanho, monkeypatch):
    """O `scrypt` deriva sobre a senha inteira: sem teto, paga-se por megabytes."""

    def nao_deveria_derivar(*argumentos, **nomeados):
        raise AssertionError("A senha longa chegou a derivar.")

    monkeypatch.setattr(modulo, "_derivar", nao_deveria_derivar)

    with pytest.raises(SenhaLonga, match=str(SENHA_MAXIMA)):
        gerar_hash("a" * tamanho, BARATOS)


def test_senha_no_maximo_exato_e_aceita():
    guardado = gerar_hash("a" * SENHA_MAXIMA, BARATOS)

    assert conferir("a" * SENHA_MAXIMA, guardado)


@pytest.mark.parametrize(
    "guardado",
    [
        "",
        "scrypt$n=1024,r=8,p=1",
        "argon2$n=1024,r=8,p=1,dklen=32$c2Fs$aGFzaA",
        "scrypt$n=x,r=8,p=1,dklen=32$c2Fs$aGFzaA",
    ],
)
def test_hash_ilegivel_nao_passa_por_senha_certa(guardado):
    with pytest.raises(HashIlegivel):
        conferir(SENHA, guardado)


def test_o_padrao_pede_a_memoria_que_o_openssl_exige():
    """`128 * n * r` não basta: o OpenSSL cobra `128 * r * (n + p + 2)`."""
    padrao = Parametros()

    assert padrao.maxmem == 128 * padrao.r * (padrao.n + padrao.p + 2)
    assert padrao.maxmem > 128 * padrao.n * padrao.r
    # Com os parâmetros reais, e não os baratos: é a conta que vai para produção.
    assert conferir(SENHA, gerar_hash(SENHA))


def _contar_simultaneas(alvo, vezes: int) -> int:
    """Roda `alvo` em paralelo e devolve o pico de execuções ao mesmo tempo."""
    trava = threading.Lock()
    estado = {"agora": 0, "pico": 0}

    def rodar():
        with trava:
            estado["agora"] += 1
            estado["pico"] = max(estado["pico"], estado["agora"])
        try:
            alvo()
        finally:
            with trava:
                estado["agora"] -= 1

    fios = [threading.Thread(target=rodar) for _ in range(vezes)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    return estado["pico"]


def test_no_maximo_duas_verificacoes_de_senha_ao_mesmo_tempo(monkeypatch):
    """Dez logins juntos pediriam 320 MiB; o semáforo segura em duas vagas."""
    dentro = threading.Lock()
    estado = {"agora": 0, "pico": 0}
    derivar = modulo._derivar

    def devagar(senha, sal, parametros):
        with dentro:
            estado["agora"] += 1
            estado["pico"] = max(estado["pico"], estado["agora"])
        try:
            # Tempo suficiente para os outros fios chegarem ao semáforo.
            time.sleep(0.05)
            return derivar(senha, sal, parametros)
        finally:
            with dentro:
                estado["agora"] -= 1

    monkeypatch.setattr(modulo, "_derivar", devagar)
    guardado = gerar_hash(SENHA, BARATOS)
    estado["pico"] = 0

    _contar_simultaneas(lambda: conferir(SENHA, guardado), 8)

    assert estado["pico"] <= modulo.VERIFICACOES_SIMULTANEAS == 2


def test_a_verificacao_descartavel_tambem_passa_pelo_semaforo(monkeypatch):
    """Senão ela seria a porta que o semáforo acabou de fechar."""
    chamadas = []
    adquirir = modulo._vagas.acquire

    def anotando(*argumentos, **nomeados):
        chamadas.append(True)
        return adquirir(*argumentos, **nomeados)

    monkeypatch.setattr(modulo._vagas, "acquire", anotando)

    gastar_verificacao_descartavel()

    assert chamadas == [True]
