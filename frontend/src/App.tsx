import { Route, Routes } from "react-router"

import { PaginaDoArtigo } from "@/paginas/artigo"
import { BaseDeConhecimento } from "@/paginas/base-de-conhecimento"
import { Detalhe } from "@/paginas/detalhe"
import { FormularioPublico } from "@/paginas/formulario-publico"
import { NaoEncontrada } from "@/paginas/nao-encontrada"
import { Painel } from "@/paginas/painel"

export function App() {
  return (
    <Routes>
      <Route path="/" element={<FormularioPublico />} />
      <Route path="/painel" element={<Painel />} />
      {/* Os trechos fixos vêm antes do id na ordenação do roteador, então
          "/painel/base" é a base de conhecimento, e não o ticket "base". */}
      <Route path="/painel/base" element={<BaseDeConhecimento />} />
      <Route path="/painel/base/novo" element={<PaginaDoArtigo />} />
      <Route path="/painel/base/:id" element={<PaginaDoArtigo />} />
      <Route path="/painel/:id" element={<Detalhe />} />
      <Route path="*" element={<NaoEncontrada />} />
    </Routes>
  )
}

export default App
