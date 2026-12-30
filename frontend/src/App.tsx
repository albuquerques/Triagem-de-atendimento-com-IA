/** As rotas do sistema, em um lugar só.
 *
 * Ficam em um roteador de dados — `createBrowserRouter` no `main.tsx` e
 * `createMemoryRouter` nos testes — porque é ele que oferece o bloqueio de
 * navegação do formulário da regra: sem isso, um clique no menu lateral ou o
 * "voltar" do navegador sairia do formulário sem avisar e perderia o texto.
 *
 * Desde a v1.4 há duas camadas sem endereço próprio. O **provedor da sessão**
 * envolve tudo, inclusive as telas abertas, porque o 401 pode chegar de uma
 * chamada que ninguém está esperando. A **Protegida** envolve só o painel: é
 * dela a decisão de mandar para a entrada, e é por ela estar aqui, em volta do
 * grupo inteiro, que uma tela nova do painel nasce protegida em vez de nascer
 * esquecida.
 *
 * Fora dela ficam o formulário público, a tela de entrada e a página não
 * encontrada. Nenhuma das três depende de sessão, e pedir login em um endereço
 * errado seria pedir login para dizer que ele não existe.
 *
 * O **provedor da demonstração** fica por fora de todas, inclusive das abertas:
 * o aviso de que nada é gravado precisa aparecer também no formulário público,
 * que é justamente onde um visitante tentaria escrever.
 */

import { Route, createRoutesFromElements } from "react-router"

import { ENDERECO_DA_ENTRADA } from "@/api/sessao"
import {
  FaixaDaDemonstracao,
  ProvedorDaDemonstracao,
} from "@/componentes/demonstracao"
import { ProvedorDeSessao, Protegida } from "@/componentes/sessao"
import { PaginaDoArtigo } from "@/paginas/artigo"
import { BaseDeConhecimento } from "@/paginas/base-de-conhecimento"
import { Detalhe } from "@/paginas/detalhe"
import { Entrada } from "@/paginas/entrada"
import { FormularioPublico } from "@/paginas/formulario-publico"
import { PaginaDeIndicadores } from "@/paginas/indicadores"
import { NaoEncontrada } from "@/paginas/nao-encontrada"
import { Painel } from "@/paginas/painel"

export const ROTAS = createRoutesFromElements(
  <Route element={<Moldura />}>
    <Route path="/" element={<FormularioPublico />} />
    <Route path={ENDERECO_DA_ENTRADA} element={<Entrada />} />

    <Route element={<Protegida />}>
      <Route path="/painel" element={<Painel />} />
      {/* Os trechos fixos vêm antes do id na ordenação do roteador, então
          "/painel/base" é a base de conhecimento, e não o ticket "base". */}
      <Route path="/painel/base" element={<BaseDeConhecimento />} />
      <Route path="/painel/base/novo" element={<PaginaDoArtigo />} />
      <Route path="/painel/base/:id" element={<PaginaDoArtigo />} />
      <Route path="/painel/indicadores" element={<PaginaDeIndicadores />} />
      <Route path="/painel/:id" element={<Detalhe />} />
    </Route>

    <Route path="*" element={<NaoEncontrada />} />
  </Route>
)

/** A casca de todas as telas: a demonstração por fora, a sessão por dentro.
 *
 * A faixa fica acima do `Outlet` para aparecer em qualquer tela, aberta ou não.
 */
function Moldura() {
  return (
    <ProvedorDaDemonstracao>
      <FaixaDaDemonstracao />
      <ProvedorDeSessao />
    </ProvedorDaDemonstracao>
  )
}
