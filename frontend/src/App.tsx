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
 *
 * E "/" não é sempre a mesma tela. Na demonstração ela leva direto ao painel:
 * é o painel que o recrutador veio ver, e o formulário dali não escreveria nada
 * — o servidor recusa toda escrita, inclusive a dele.
 */

import { Navigate, Route, createRoutesFromElements } from "react-router"

import { ENDERECO_DA_ENTRADA } from "@/api/sessao"
import {
  FaixaDaDemonstracao,
  ProvedorDaDemonstracao,
  useAmbienteRespondido,
  useDemonstracao,
} from "@/componentes/demonstracao"
import { Antessala, ProvedorDeSessao, Protegida } from "@/componentes/sessao"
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
    <Route path="/" element={<Raiz />} />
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

/** O que "/" mostra: o formulário público, ou o painel na demonstração.
 *
 * A demonstração é para ser olhada, e o que há para olhar é o painel. O
 * formulário continua desenhado e continua sendo o endereço público do sistema
 * de verdade; o que muda aqui é só quem chega a ele.
 *
 * A escolha espera a resposta sobre o ambiente. Mostrar o formulário enquanto
 * ela não chega e trocar depois piscaria a tela errada justamente para quem
 * acabou de abrir o endereço — e o que pisca parece defeito.
 */
function Raiz() {
  const demonstracao = useDemonstracao()
  const respondido = useAmbienteRespondido()

  if (!respondido) {
    return (
      <Antessala>
        <div aria-busy="true" aria-live="polite" className="sr-only">
          Abrindo o sistema.
        </div>
      </Antessala>
    )
  }

  return demonstracao ? (
    <Navigate to="/painel" replace />
  ) : (
    <FormularioPublico />
  )
}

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
