"""API JSON da triagem, servida sob /api.

O `roteador` é a junção dos dois grupos de rotas: o `aberto`, sem sessão, e o
`painel`, com o portão. Importar os dois módulos de rotas é o que registra cada
uma no seu grupo.
"""

from fastapi import APIRouter

from app.api import rotas, sessao  # noqa: F401  (registram as rotas)
from app.api.roteadores import PREFIXO, aberto, painel

roteador = APIRouter(prefix=PREFIXO)
roteador.include_router(aberto)
roteador.include_router(painel)

__all__ = ["roteador"]
