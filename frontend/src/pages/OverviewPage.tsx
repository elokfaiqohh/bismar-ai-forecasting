import { ArrowUpRight, BarChart3, Boxes, Database, FlaskConical, LineChart, RefreshCw, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PageHeader } from '../components/common/PageHeader'
import { DependencyLine, StatusPill } from '../components/common/StatusPill'
import { IntegrationNotice } from '../components/common/IntegrationNotice'
import { useHealth } from '../hooks/useHealth'
import { listDatasets } from '../services/datasetService'
import type { DatasetVersionItem } from '../types/api'

const modules = [
  { title: 'BI Dashboard', detail: 'Ringkasan dan tren penjualan dari dataset aktif.', path: '/dashboard', icon: BarChart3, state: 'Terintegrasi API dashboard' },
  { title: 'Sales Forecasting', detail: 'Forecast permintaan harian dari layanan model.', path: '/forecasting', icon: LineChart, state: 'Terintegrasi (persisten)' },
  { title: 'Model Evaluation', detail: 'Metrik evaluasi dan perbandingan baseline.', path: '/evaluation', icon: FlaskConical, state: 'Terintegrasi (hasil eksperimen)' },
  { title: 'Experiment Analysis', detail: 'Eksplorasi eksperimen model yang terverifikasi.', path: '/experiments', icon: Boxes, state: 'Terintegrasi (48 eksperimen)' },
  { title: 'Dataset Management', detail: 'Validasi, aktivasi, dan histori versi dataset.', path: '/datasets', icon: Database, state: 'Terintegrasi API dataset' },
]

export function OverviewPage() {
  const health = useHealth()
  const [activeDataset, setActiveDataset] = useState<DatasetVersionItem | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    listDatasets(controller.signal)
      .then((res) => setActiveDataset(res.versions.find((v) => v.is_active) ?? null))
      .catch(() => setActiveDataset(null))
    return () => controller.abort()
  }, [])

  const isDemo = activeDataset?.validation_report?.is_demo === true
  return <>
    <PageHeader eyebrow="WORKSPACE OVERVIEW" title="Selamat datang di BismarAI" description="Satu ruang kerja untuk memahami performa penjualan dan mengevaluasi forecasting." action={<button className="button button-secondary" onClick={health.refresh}><RefreshCw size={15} />Segarkan status</button>} />
    {health.state === 'unavailable' && <div className="inline-alert" role="alert"><span>{health.error}</span><button className="button button-small" onClick={health.refresh}>Coba lagi</button></div>}
    <section className="overview-grid">
      <article className="welcome-card"><div className="welcome-text"><div className="welcome-kicker"><Sparkles size={15} /> ANALYTICS WORKSPACE</div><h2>Keputusan bisnis,<br />berdasarkan data.</h2><p>Hubungkan dataset dan layanan analitik untuk mulai melihat gambaran performa bisnis secara menyeluruh.</p><Link to="/dashboard" className="button button-light">Buka dashboard <ArrowUpRight size={16} /></Link></div><div className="welcome-art" aria-hidden="true"><div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" /><div className="art-bars"><i /><i /><i /><i /><i /><i /></div><div className="art-core">B<span>AI</span></div></div></article>
      <article className="system-card"><div className="card-heading"><div><div className="eyebrow">SYSTEM STATUS</div><h3>Konektivitas</h3></div><StatusPill state={health.state} /></div><div className="dependency-list"><DependencyLine label="FastAPI backend" value={health.state === 'connected' ? 'connected' : health.state === 'loading' ? undefined : 'unavailable'} /><DependencyLine label="PostgreSQL" value={health.data?.dependencies?.database} /><DependencyLine label="Model artifacts" value={health.data?.dependencies?.model_artifacts} /><DependencyLine label="Dataset aktif" value={activeDataset ? (isDemo ? 'demo_preview' : 'user_dataset') : 'none'} /></div><div className="system-foot">{activeDataset ? <>Dataset aktif: <strong>{activeDataset.version_name}</strong>{isDemo ? ' (Preview Mode sintetis)' : ''}. Cek <code>/api/health</code>.</> : <>Pemeriksaan status menggunakan endpoint <code>/api/health</code>.</>}</div></article>
    </section>
    <section className="section-block"><div className="section-heading"><div><div className="eyebrow">PLATFORM MODULES</div><h2>Ruang kerja analitik</h2></div><span className="section-note">5 modul terintegrasi</span></div><div className="module-grid">{modules.map(({ title, detail, path, icon: Icon, state }) => <Link className="module-card" key={path} to={path}><div className="module-icon"><Icon size={19} /></div><div className="module-card-top"><span className="module-state-dot" />{state}</div><h3>{title}</h3><p>{detail}</p><span className="module-link">Buka modul <ArrowUpRight size={14} /></span></Link>)}</div></section>
    <IntegrationNotice title={isDemo ? 'Preview Mode aktif (dataset default)' : 'Seluruh modul inti terintegrasi'} detail={isDemo ? 'Dataset default sedang aktif untuk demonstrasi. BI Dashboard, Forecasting (hasil tersimpan), Evaluasi Model, dan Analisis Eksperimen sudah terhubung ke backend. Anda dapat mengganti dataset di Dataset Management.' : 'BI Dashboard, Dataset Management, Forecasting (hasil tersimpan), Evaluasi Model, dan Analisis Eksperimen sudah terhubung ke backend.'} />
  </>
}
