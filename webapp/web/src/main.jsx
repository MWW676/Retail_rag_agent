import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './app/Layout.jsx'
import AskPage from './features/ask/AskPage.jsx'
import EvaluationPage from './features/evaluation/EvaluationPage.jsx'
import LibraryPage from './features/library/LibraryPage.jsx'
import PipelinePage from './features/pipeline/PipelinePage.jsx'
import './styles/global.css'

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<AskPage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="pipeline" element={<PipelinePage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
      </Route>
    </Routes>
  </BrowserRouter>,
)
