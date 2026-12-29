/** As rotas do sistema, em um lugar só.
 *
 * Ficam em um roteador de dados — `createBrowserRouter` no `main.tsx` e
 * `createMemoryRouter` nos testes — porque é ele que oferece o bloqueio de
 * navegação do formulário da regra: sem isso, um clique no menu lateral ou o
 * "voltar" do navegador sairia do formulário sem avisar e perderia o texto.
 */

import { Route, createRoutesFromElements } from "react-router"

import { PaginaDoArtigo } from "@/paginas/artigo"
import { BaseDeConhecimento } from "@/paginas/base-de-conhecimento"
import { Detalhe } from "@/paginas/detalhe"
import { FormularioPublico } from "@/paginas/formulario-publico"
import { PaginaDeIndicadores } from "@/paginas/indicadores"
import { NaoEncontrada } from "@/paginas/nao-encontrada"
import { Painel } from "@/paginas/painel"

export const ROTAS = createRoutesFromElements(
  <>
    <Route path="/" element={<FormularioPublico />} />
    <Route path="/painel" element={<Painel />} />
    {/* Os trechos fixos vêm antes do id na ordenação do roteador, então
        "/painel/base" é a base de conhecimento, e não o ticket "base". */}
    <Route path="/painel/base" element={<BaseDeConhecimento />} />
    <Route path="/painel/base/novo" element={<PaginaDoArtigo />} />
    <Route path="/painel/base/:id" element={<PaginaDoArtigo />} />
    <Route path="/painel/indicadores" element={<PaginaDeIndicadores />} />
    <Route path="/painel/:id" element={<Detalhe />} />
    <Route path="*" element={<NaoEncontrada />} />
  </>
)
