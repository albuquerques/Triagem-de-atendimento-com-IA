"""Carrega as regras iniciais da base de conhecimento.

    python -m app.carregar_regras

Lê `app/conhecimento/regras_iniciais.json` e grava no banco de `DATABASE_URL` as
regras cujas chaves ainda não existem. Rodar de novo não duplica nem sobrescreve
o que foi editado pelo painel: o comando é seguro de repetir depois de cada
atualização do sistema.
"""

import sys

from sqlalchemy.orm import Session

from app.conhecimento.regras import RegraInvalida, carregar_regras, ler_regras
from app.db.conexao import criar_engine

RECUSA = 2


def principal() -> int:
    try:
        regras = ler_regras()
    except (RegraInvalida, ValueError) as erro:
        print(f"As regras iniciais não puderam ser lidas: {erro}", file=sys.stderr)
        return RECUSA

    engine = criar_engine()
    try:
        with Session(engine) as sessao, sessao.begin():
            resultado = carregar_regras(sessao, regras)
    finally:
        engine.dispose()

    print(f"{len(resultado.criadas)} regra(s) criada(s).")
    for chave in resultado.criadas:
        print(f"  + {chave}")
    if resultado.mantidas:
        print(f"{len(resultado.mantidas)} regra(s) já existiam e não foram tocadas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
