"""O que muda na API quando ela é a demonstração para recrutadores.

São duas trocas, e as duas acontecem **no servidor**: o portão da sessão passa a
devolver um usuário fictício em vez de 401, e toda escrita passa a responder
403. A tela avisa que é uma demonstração e desliga os botões que gravam, mas
isso é cortesia com quem olha — quem recusa é a rota. Uma tela que só esconde o
botão deixa a rota no mesmo lugar.

O motivo de existir banco separado está no formulário público: ele fica aberto,
como tem de ficar, e quem escreve nele pode digitar dado real. Um visitante que
abre o painel da demonstração não pode ver isso.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.db.modelos import Usuario

# Não vem do banco e não é gravado: a demonstração não tem usuário nenhum, e
# inventar um de verdade seria criar credencial onde o desenho diz que não há.
# É o nome que aparece no rodapé do menu, então é escrito como se lê, e não como
# um login: quem olha a demonstração é um visitante, não uma conta.
NOME_FICTICIO = "Visitante"
RECUSA_DE_ESCRITA = "Esta é uma demonstração com dados fictícios: nada é gravado."
METODOS_QUE_ESCREVEM = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def usuario_ficticio() -> Usuario:
    """O usuário que o portão devolve no lugar do 401.

    É uma instância solta, que nunca entra na sessão do banco: as rotas do
    painel só leem o nome dela.
    """
    return Usuario(id=0, nome=NOME_FICTICIO, senha_hash="")


def registrar_recusa_de_escrita(app: FastAPI) -> None:
    """Responde 403 a toda `POST`, `PUT`, `PATCH` e `DELETE`.

    Em middleware, e não em cada rota, porque é o único jeito de a recusa valer
    para uma rota que ainda não foi escrita. Pendurar a conferência rota a rota
    deixaria a próxima nascer gravando, e numa demonstração pública o custo de
    esquecer é um visitante escrevendo no banco que o painel mostra.

    Vale **inclusive para `POST /api/tickets`**, que é aberto em todo o resto do
    sistema: o formulário é justamente por onde entraria dado real.
    """

    @app.middleware("http")
    async def recusar_escrita(pedido: Request, seguir):
        if pedido.method in METODOS_QUE_ESCREVEM:
            return JSONResponse(
                {"detail": RECUSA_DE_ESCRITA},
                status_code=status.HTTP_403_FORBIDDEN,
                headers={"Cache-Control": "no-store"},
            )
        return await seguir(pedido)
