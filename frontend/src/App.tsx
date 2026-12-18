import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/layout/AppLayout'
import { OverviewPage } from './pages/OverviewPage'
import { DashboardPage } from './pages/DashboardPage'
import { DatasetsPage } from './pages/DatasetsPage'
import { ForecastingPage } from './pages/ForecastingPage'
import { EvaluationPage } from './pages/EvaluationPage'
import { ExperimentsPage } from './pages/ExperimentsPage'

export default function App() {
  return <BrowserRouter><Routes><Route element={<AppLayout />}><Route index element={<OverviewPage />} /><Route path="dashboard" element={<DashboardPage />} /><Route path="forecasting" element={<ForecastingPage />} /><Route path="evaluation" element={<EvaluationPage />} /><Route path="experiments" element={<ExperimentsPage />} /><Route path="datasets" element={<DatasetsPage />} /><Route path="*" element={<OverviewPage />} /></Route></Routes></BrowserRouter>
}
