"""Os dois roteadores da API, e a diferença entre eles.

São dois e não um porque o contrato divide as rotas em dois grupos: as que vivem
sem sessão e todo o resto. A divisão fica aqui, em uma peça pequena que os dois
módulos de rotas importam, para que **declarar uma rota já seja escolher o
grupo dela**.

O `painel` carrega as dependências de sessão e de `Origin` penduradas no
roteador, não em cada rota. Assim uma rota nova nasce protegida em vez de nascer
esquecida — e é isso que `tests/api/test_sessao.py` cobra, enumerando as rotas a
partir destes dois objetos em vez de uma lista escrita à mão.
"""

from fastapi import APIRouter, Depends

from app.api.acesso import conferir_origem, exigir_sessao

PREFIXO = "/api"

# Sem sessão, por contrato: a sonda da API, o formulário público — pedir login
# nele acabaria com o canal — e o próprio login, de que precisa justamente quem
# ainda não entrou. **Sem sessão não quer dizer sem `Origin`**: toda escrita da
# API confere a origem, e aqui ela é o freio contra despejo de ticket a partir
# de página alheia, com o navegador de quem nem sabe que está postando — um caso
# que o limite por IP alcança mal, porque cada visitante leva o próprio balde.
aberto = APIRouter(dependencies=[Depends(conferir_origem)])

# Todo o resto da API. Sem sessão válida, 401; sem `Origin` da lista nas rotas
# que escrevem, 403 — mesmo com a sessão válida.
painel = APIRouter(dependencies=[Depends(exigir_sessao), Depends(conferir_origem)])
