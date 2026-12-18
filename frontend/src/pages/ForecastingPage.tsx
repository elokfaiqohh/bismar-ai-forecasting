import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, CalendarDays, Database, LineChart as LineChartIcon, RefreshCw } from 'lucide-react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { PageHeader } from '../components/common/PageHeader'
import { ApiError } from '../services/apiClient'
import { generateForecast, getLatestForecast, getModelStatus } from '../services/forecastingService'
import { listDatasets } from '../services/datasetService'
import type { DatasetVersionItem, ForecastResponse, ModelStatusResponse } from '../types/api'

const HORIZONS = [7, 14, 30]

export function ForecastingPage() {
  const [model, setModel] = useState<ModelStatusResponse | null>(null)
  const [activeDataset, setActiveDataset] = useState<DatasetVersionItem | null>(null)
  const [horizon, setHorizon] = useState(7)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [restoreError, setRestoreError] = useState<string | null>(null)
  const [result, setResult] = useState<ForecastResponse | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    setRestoreError(null)
    try {
      const [m, ds] = await Promise.all([getModelStatus(), listDatasets()])
      setModel(m)
      setActiveDataset(ds.versions.find((v) => v.is_active) ?? null)
      try {
        const latest = await getLatestForecast()
        setResult((prev) => prev ?? latest)
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 404)) {
          setRestoreError(e instanceof ApiError ? e.message : 'Gagal memulihkan riwayat forecast.')
        }
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Gagal memuat status forecasting.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const isDemo = activeDataset?.validation_report?.is_demo === true
  const canGenerate = !!model?.ready && !!activeDataset && !running

  async function onGenerate() {
    if (!canGenerate) return
    setRunning(true)
    setError(null)
    try {
      const res = await generateForecast(horizon)
      setResult(res)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Gagal menghasilkan forecast.')
    } finally {
      setRunning(false)
    }
  }

  const chartData = useMemo(() => {
    if (!result) return []
    const hist = result.historical.map((p) => ({ date: p.date, Aktual: p.actual_quantity, Prediksi: null as number | null }))
    const fc = result.forecast.map((p) => ({ date: p.date, Aktual: null as number | null, Prediksi: p.predicted_quantity }))
    if (hist.length && fc.length) {
      // bridge point for visual continuity
      hist[hist.length - 1] = { ...hist[hist.length - 1], Prediksi: hist[hist.length - 1].Aktual }
    }
    return [...hist, ...fc]
  }, [result])

  return (
    <>
      <PageHeader
        eyebrow="DEMAND PLANNING"
        title="Sales Forecasting"
        description="Prediksi kebutuhan penjualan menggunakan Machine Learning untuk mendukung perencanaan bisnis."
        action={<button className="button button-secondary" onClick={() => void load()} disabled={loading || running}><RefreshCw size={15} />Segarkan status</button>}
      />

      {error && <div className="inline-alert" role="alert"><span>{error}</span><button className="button button-small" onClick={() => setError(null)}>Tutup</button></div>}
      {restoreError && <div className="inline-alert" role="alert"><span>{restoreError}</span><button className="button button-small" onClick={() => void load()}>Coba lagi</button></div>}

      <section className="grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2.5"><div className="grid h-9 w-9 place-items-center rounded-lg bg-blue-50 text-blue-600"><Activity size={18} /></div><div><div className="eyebrow">MODEL INFORMATION</div><h2 className="text-base font-semibold text-slate-900">XGBoost + Optuna</h2></div></div>
          <div className="grid gap-2.5 text-sm">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Status model</span><span className={`font-semibold ${model?.ready ? 'text-emerald-700' : 'text-amber-700'}`}>{model?.ready ? 'Loaded / Ready' : (model?.loading_status ?? 'Memuat...')}</span></div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Algoritma</span><span className="font-medium text-slate-800">{model?.model_type ?? 'XGBRegressor'}</span></div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Cadence forecast</span><span className="font-medium text-slate-800">Senin–Sabtu (Minggu dilewati)</span></div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Fitur input</span><span className="font-medium text-slate-800">{model?.feature_count ?? 20} fitur</span></div>
            <div className="flex items-center justify-between"><span className="text-slate-500">Target</span><span className="font-medium text-slate-800">{model?.target ?? 'Target_Qty'} (kuantitas)</span></div>
          </div>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2.5"><div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-700"><CalendarDays size={18} /></div><div><div className="eyebrow">FORECAST CONFIGURATION</div><h2 className="text-base font-semibold text-slate-900">Konfigurasi Forecast</h2></div></div>
          <div className="grid gap-3 text-sm">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Dataset aktif</span><span className="font-medium text-slate-800">{activeDataset?.version_name ?? 'Belum ada dataset aktif'}</span></div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Sumber dataset</span><span className="font-medium text-slate-800">{activeDataset ? (activeDataset.source_filename ?? 'Dataset aktif') : '-'}</span></div>
            <label className="grid gap-1.5 text-xs font-medium text-slate-700">Horizon forecast (hari operasional)
              <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" disabled={running}>
                {HORIZONS.map((h) => <option key={h} value={h}>{h} hari operasional</option>)}
              </select>
            </label>
            <p className="text-xs text-slate-500">Horizon dihitung dalam hari operasional (Senin–Sabtu). Minggu dilewati.</p>
            <button type="button" className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60" disabled={!canGenerate} onClick={() => void onGenerate()}>
              <LineChartIcon size={15} />{running ? 'Menghasilkan forecast...' : 'Generate Forecast'}
            </button>
            {isDemo && (
              <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900">
                <div className="flex items-start gap-2"><Database size={15} className="mt-0.5 shrink-0" /><div>Dataset default sedang aktif. Anda dapat langsung menjalankan forecasting, atau mengganti dengan dataset historis sendiri di <Link to="/datasets" className="font-semibold underline">Dataset Management</Link>.</div></div>
              </div>
            )}
            {!activeDataset && !loading && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">Belum ada dataset aktif. <Link to="/datasets" className="font-semibold text-blue-700 underline">Buka Dataset Management</Link>.</div>
            )}
          </div>
        </article>
      </section>

      {!loading && !result && !error && (
        <section className="mt-5 rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-full bg-slate-100 text-slate-600"><LineChartIcon size={22} /></div>
          <h3 className="text-base font-semibold text-slate-900">Belum ada hasil forecast tersimpan</h3>
          <p className="mx-auto mt-1 max-w-xl text-sm text-slate-500">Jalankan Generate Forecast untuk membuat prediksi. Hasil forecast yang berhasil akan disimpan dan dipulihkan otomatis saat Anda kembali ke halaman ini.</p>
        </section>
      )}

      {result && (
        <div className="mt-5 grid gap-5">
          {activeDataset && result.dataset_id !== activeDataset.id && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <strong>Dataset aktif berubah.</strong> Hasil di bawah adalah forecast tersimpan dari dataset <strong>{result.dataset_name}</strong> (saat forecast dibuat), bukan dari dataset aktif saat ini ({activeDataset.version_name}).
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 shadow-sm">
            <span>Forecast tersimpan: <strong className="text-slate-900">{result.dataset_name}</strong> | {new Date(result.generated_at).toLocaleString('id-ID')} | horizon {result.horizon} hari operasional</span>
            <span className="text-slate-500">ID #{result.forecast_id ?? '-'}</span>
          </div>
          {result.forecast_mode === 'demo' && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
              Hasil dihasilkan oleh model XGBoost dari dataset aktif menggunakan pipeline forecasting rekursif (Senin–Sabtu).
            </div>
          )}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs font-medium text-slate-500">Total Prediksi</div><div className="mt-2 text-2xl font-bold text-slate-900">{result.summary.total_predicted_quantity.toLocaleString('id-ID', { maximumFractionDigits: 2 })}</div><div className="mt-1 text-xs text-slate-500">Unit ({result.horizon} hari operasional)</div></article>
            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs font-medium text-slate-500">Rata-rata Harian</div><div className="mt-2 text-2xl font-bold text-slate-900">{result.summary.average_predicted_quantity.toLocaleString('id-ID', { maximumFractionDigits: 2 })}</div><div className="mt-1 text-xs text-slate-500">Per hari operasional</div></article>
            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs font-medium text-slate-500">Prediksi Tertinggi</div><div className="mt-2 text-2xl font-bold text-slate-900">{result.summary.maximum_predicted_quantity.toLocaleString('id-ID', { maximumFractionDigits: 2 })}</div><div className="mt-1 text-xs text-slate-500">Unit</div></article>
            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs font-medium text-slate-500">Prediksi Terendah</div><div className="mt-2 text-2xl font-bold text-slate-900">{result.summary.minimum_predicted_quantity.toLocaleString('id-ID', { maximumFractionDigits: 2 })}</div><div className="mt-1 text-xs text-slate-500">Unit</div></article>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center justify-between"><div><div className="eyebrow">FORECAST CHART</div><h2 className="text-base font-semibold text-slate-900">Aktual vs Prediksi (Rekursif)</h2></div><span className="text-xs text-slate-500">Dataset: {result.dataset_name}</span></div>
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="Aktual" stroke="#334155" strokeWidth={2} dot={false} connectNulls={false} />
                  <Line type="monotone" dataKey="Prediksi" stroke="#2563eb" strokeWidth={2} strokeDasharray="6 3" dot={{ r: 3 }} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4"><div className="eyebrow">FORECAST DETAIL</div><h2 className="text-base font-semibold text-slate-900">Tabel Prediksi per Hari Operasional</h2><p className="mt-1 text-xs text-slate-500">Minggu tidak termasuk dalam horizon forecast.</p></div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead><tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500"><th className="py-2.5 pr-4">Step</th><th className="py-2.5 pr-4">Tanggal</th><th className="py-2.5 pr-4">Hari</th><th className="py-2.5 text-right">Prediksi Kuantitas</th></tr></thead>
                <tbody>
                  {result.forecast.map((p) => (
                    <tr key={p.date} className="border-b border-slate-100 last:border-0">
                      <td className="py-2.5 pr-4 text-slate-500">{p.forecast_step}</td>
                      <td className="py-2.5 pr-4 text-slate-800">{p.date}</td>
                      <td className="py-2.5 pr-4 text-slate-600">{p.day_name}</td>
                      <td className="py-2.5 text-right font-semibold text-slate-900">{p.predicted_quantity.toLocaleString('id-ID', { maximumFractionDigits: 4 })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
            <div className="mb-1 font-semibold text-slate-900">Penjelasan Forecast</div>
            <p>Forecasting menggunakan pendekatan <strong>recursive multi-step</strong>. Prediksi pada setiap hari operasional menjadi bagian dari histori untuk membentuk fitur (lag/rolling) pada hari berikutnya. Minggu dilewati dan bukan observasi demand nol.</p>
            <p className="mt-2">Model dilatih pada histori penjualan Bismar (data transaksi aktual). Hasil forecast adalah estimasi pendukung perencanaan, bukan jaminan. Performa model pada dataset di luar konteks training aslinya belum tervalidasi.</p>
          </section>
        </div>
      )}
    </>
  )
}
