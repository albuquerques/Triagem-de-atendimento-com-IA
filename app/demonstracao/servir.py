"""Sobe a demonstração: migra, carrega os exemplos e recarrega uma vez por dia.

É um processo só porque a demonstração é um serviço só. O Uvicorn roda no fio
principal; a recarga diária roda em um fio de apoio, que morre junto com ele.

**A recarga acontece ao iniciar e uma vez por dia** porque as datas dos exemplos
são relativas ao momento da carga. Uma carga única envelheceria: em uma semana a
página de indicadores mostraria sete dias vazios e o painel, uma fila parada.

Tudo aqui passa pela mesma trava de `app/demonstracao/banco.py`, e ela vem
**antes da migração**, não só antes da carga: migrar é escrever, e um banco que a
trava vai recusar não pode sair daqui com o esquema criado. Se ela recusar, o
processo termina em vez de subir — é o ponto dela.
"""

import logging
from pathlib import Path
from threading import Event, Thread

import uvicorn
from alembic import command
from alembic.config import Config

from app.demonstracao.banco import conferir_banco_demonstracao
from app.demonstracao.recarga import recarregar

INTERVALO_SEGUNDOS = 24 * 60 * 60
# Como no resto do projeto: `parents` conta diretórios, e não casa texto.
RAIZ = Path(__file__).resolve().parents[2]

logger = logging.getLogger(__name__)


def migrar(url: str) -> None:
    """Deixa o banco da demonstração em `head` antes de qualquer carga."""
    config = Config(str(RAIZ / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")


def recarregar_todo_dia(parar: Event) -> None:
    """Repõe os exemplos uma vez por dia, com as datas recontadas.

    Uma falha não derruba a demonstração: ela segue com os dados da carga
    anterior, que é melhor que sair do ar. O motivo vai para o log.
    """
    while not parar.wait(INTERVALO_SEGUNDOS):
        try:
            quantidade = recarregar()
            logger.info("Demonstração recarregada: %s tickets.", quantidade)
        except Exception:
            logger.exception("Falha ao recarregar a demonstração.")


def principal() -> int:
    # A trava primeiro, inteira: a variável **e** a identidade do banco. A
    # migração já é escrita, então conferir depois dela deixaria um banco alheio
    # com o esquema criado antes de o processo recusar — que foi exatamente o
    # que aconteceu apontando a demonstração para um banco de outro nome.
    url = conferir_banco_demonstracao()
    migrar(url)
    recarregar()

    parar = Event()
    fio = Thread(target=recarregar_todo_dia, args=(parar,), daemon=True)
    fio.start()
    try:
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=8000,
            proxy_headers=False,
        )
    finally:
        parar.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
