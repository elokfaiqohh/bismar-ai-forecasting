import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BarChart3,
  Boxes,
  CalendarRange,
  Database,
  Layers,
  Package,
  RefreshCw,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { PageHeader } from '../components/common/PageHeader'
import { ApiError } from '../services/apiClient'
import {
  getDashboardCategoryDistribution,
  getDashboardOverview,
  getDashboardSalesTrend,
  getDashboardTopProducts,
} from '../services/dashboardService'
import type {
  DashboardCategoryDistributionResponse,
  DashboardOverviewResponse,
  DashboardSalesTrendResponse,
  DashboardTopProductsResponse,
} from '../types/api'

export function DashboardPage() {
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [category, setCategory] = useState('')
  const [granularity, setGranularity] = useState<'daily' | 'monthly'>('daily')
  const [limit, setLimit] = useState(10)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [overview, setOverview] = useState<DashboardOverviewResponse | null>(null)
  const [trend, setTrend] = useState<DashboardSalesTrendResponse | null>(null)
  const [topProducts, setTopProducts] = useState<DashboardTopProductsResponse | null>(null)
  const [categories, setCategories] = useState<DashboardCategoryDistributionResponse | null>(null)

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError(null)
    const params = {
      startDate: startDate || undefined,
      endDate: endDate || undefined,
      category: category || undefined,
      granularity,
      limit,
    }
    try {
      const [ovRes, trRes, topRes, catRes] = await Promise.all([
        getDashboardOverview(params),
        getDashboardSalesTrend(params),
        getDashboardTopProducts(params),
        getDashboardCategoryDistribution(params),
      ])
      setOverview(ovRes)
      setTrend(trRes)
      setTopProducts(topRes)
      setCategories(catRes)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Gagal memuat data BI Dashboard.')
    } finally {
      setLoading(false)
    }
  }, [startDate, endDate, category, granularity, limit])

  useEffect(() => {
    void loadDashboard()
  }, [loadDashboard])

  function handleResetFilters() {
    setStartDate('')
    setEndDate('')
    setCategory('')
  }

  const hasActiveDataset = overview?.has_active_dataset ?? false
  const availableCategories = overview?.filters.available_categories ?? []

  return (
    <>
      <PageHeader
        eyebrow="BUSINESS INTELLIGENCE"
        title="BI Dashboard"
        description="Ringkasan performa kuantitas penjualan, tren historis, distribusi kategori, dan produk teratas dari dataset aktif."
        action={
          <button className="button button-secondary" onClick={() => void loadDashboard()} disabled={loading}>
            <RefreshCw size={15} />
            Segarkan data
          </button>
        }
      />

      {error && (
        <div className="inline-alert" role="alert">
          <span>{error}</span>
          <button className="button button-small" onClick={() => void loadDashboard()}>
            Coba lagi
          </button>
        </div>
      )}

      {loading && !overview ? (
        <section className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-sm">
          Memuat metrik BI Dashboard dari dataset aktif...
        </section>
      ) : !hasActiveDataset ? (
        <section className="empty-workspace">
          <div className="empty-symbol">
            <Database size={24} />
          </div>
          <h3>Belum ada dataset aktif</h3>
          <p>
            BI Dashboard hanya menampilkan data nyata dari dataset aktif. Unggah dan aktifkan file CSV penjualan di Dataset Management terlebih dahulu.
          </p>
          <Link
            to="/datasets"
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            Buka Dataset Management
          </Link>
        </section>
      ) : (
        <div className="grid gap-5">
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 shadow-sm">
            <div className="flex flex-wrap items-center gap-3">
              <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold ${overview?.active_dataset?.is_demo ? 'bg-amber-100 text-amber-900' : 'bg-emerald-100 px-2.5 py-0.5 text-emerald-800'}`}>
                {overview?.active_dataset?.is_demo ? 'Preview Mode (Demo Dataset)' : 'Dataset Aktif'}: {overview?.active_dataset?.version_name}
              </span>
              <span>File: {overview?.active_dataset?.source_filename}</span>
              <span>
                Cakupan asli: {overview?.active_dataset?.date_min ?? '-'} s.d.{' '}
                {overview?.active_dataset?.date_max ?? '-'}
              </span>
            </div>
            <span className="text-slate-500">Satuan analitik: Kuantitas unit (bukan revenue)</span>
          </section>

          {overview?.active_dataset?.is_demo && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <strong>Preview Mode.</strong> Dashboard menampilkan data sintetis demo untuk demonstrasi, bukan data penjualan aktual PT Indo Bismar. Unggah dan aktifkan dataset sendiri di Dataset Management untuk analisis data nyata.
            </div>
          )}

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <label className="grid gap-1 text-xs font-medium text-slate-700">
                Tanggal mulai
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-900"
                />
              </label>
              <label className="grid gap-1 text-xs font-medium text-slate-700">
                Tanggal akhir
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-900"
                />
              </label>
              <label className="grid gap-1 text-xs font-medium text-slate-700">
                Kategori
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
                >
                  <option value="">Semua kategori</option>
                  {availableCategories.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-xs font-medium text-slate-700">
                Granularitas tren
                <select
                  value={granularity}
                  onChange={(e) => setGranularity(e.target.value as 'daily' | 'monthly')}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
                >
                  <option value="daily">Harian (hari aktif)</option>
                  <option value="monthly">Bulanan</option>
                </select>
              </label>
              <div className="flex items-end">
                <button type="button" className="button button-secondary w-full" onClick={handleResetFilters}>
                  Reset filter
                </button>
              </div>
            </div>
          </section>

          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Total Kuantitas Terjual</span>
                <BarChart3 size={16} className="text-blue-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {(overview?.kpis?.total_quantity ?? 0).toLocaleString('id-ID')}
              </div>
              <div className="mt-1 text-xs text-slate-500">Akumulasi unit terjual</div>
            </article>

            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Baris Transaksi CSV</span>
                <Layers size={16} className="text-slate-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {(overview?.kpis?.transaction_row_count ?? 0).toLocaleString('id-ID')}
              </div>
              <div className="mt-1 text-xs text-slate-500">Baris item tervalidasi</div>
            </article>

            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Produk Unik</span>
                <Package size={16} className="text-slate-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {(overview?.kpis?.unique_products ?? 0).toLocaleString('id-ID')}
              </div>
              <div className="mt-1 text-xs text-slate-500">Nama_Barang berbeda</div>
            </article>

            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Kategori Produk</span>
                <Boxes size={16} className="text-slate-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {(overview?.kpis?.unique_categories ?? 0).toLocaleString('id-ID')}
              </div>
              <div className="mt-1 text-xs text-slate-500">Kategori aktif terfilter</div>
            </article>

            <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Periode Terfilter</span>
                <CalendarRange size={16} className="text-slate-600" />
              </div>
              <div className="mt-2 text-lg font-bold text-slate-900">
                {overview?.kpis?.active_days ?? 0} hari aktif
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {overview?.kpis?.date_min ?? '-'} s.d. {overview?.kpis?.date_max ?? '-'}
              </div>
            </article>
          </section>

          <section className="grid gap-5 lg:grid-cols-[1.35fr_0.65fr]">
            <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <div className="eyebrow">SALES TREND</div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Tren Kuantitas ({granularity === 'daily' ? 'Harian' : 'Bulanan'})
                  </h2>
                </div>
                <span className="text-xs text-slate-500">{trend?.points.length ?? 0} titik observasi</span>
              </div>
              {trend && trend.points.length > 0 ? (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trend.points} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#64748b' }} />
                      <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="total_quantity"
                        name="Kuantitas"
                        stroke="#2466e8"
                        strokeWidth={2}
                        dot={granularity === 'monthly'}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-sm text-slate-500">
                  Tidak ada data tren pada kombinasi filter yang dipilih.
                </p>
              )}
            </article>

            <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4">
                <div className="eyebrow">CATEGORY SHARE</div>
                <h2 className="text-base font-semibold text-slate-900">Distribusi Kategori</h2>
              </div>
              {categories && categories.items.length > 0 ? (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={categories.items}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 16, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} />
                      <YAxis
                        type="category"
                        dataKey="category"
                        width={120}
                        tick={{ fontSize: 11, fill: '#334155' }}
                      />
                      <Tooltip
                        formatter={(value: number) => `${value.toLocaleString('id-ID')} unit`}
                      />
                      <Bar dataKey="total_quantity" name="Kuantitas" fill="#1d4ed8" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-sm text-slate-500">
                  Tidak ada distribusi kategori pada filter ini.
                </p>
              )}
            </article>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="eyebrow">PRODUCT RANKING</div>
                <h2 className="text-base font-semibold text-slate-900">Produk Teratas</h2>
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                Tampilkan
                <select
                  value={limit}
                  onChange={(e) => setLimit(Number(e.target.value))}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
                >
                  <option value={5}>Top 5</option>
                  <option value={10}>Top 10</option>
                  <option value={20}>Top 20</option>
                </select>
              </label>
            </div>

            {topProducts && topProducts.items.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500">
                      <th className="py-2.5 pr-4">#</th>
                      <th className="py-2.5 pr-4">Nama Produk</th>
                      <th className="py-2.5 pr-4">Kategori</th>
                      <th className="py-2.5 pr-4">Satuan</th>
                      <th className="py-2.5 pr-4 text-right">Baris Transaksi</th>
                      <th className="py-2.5 text-right">Total Kuantitas</th>
                    </tr>
                  </thead>
                  <tbody>
                    {topProducts.items.map((item) => (
                      <tr key={item.product_name} className="border-b border-slate-100 last:border-0">
                        <td className="py-2.5 pr-4 text-slate-500">{item.rank}</td>
                        <td className="py-2.5 pr-4 font-semibold text-slate-900">{item.product_name}</td>
                        <td className="py-2.5 pr-4 text-slate-600">{item.category}</td>
                        <td className="py-2.5 pr-4 text-slate-600">{item.unit}</td>
                        <td className="py-2.5 pr-4 text-right text-slate-600">
                          {item.transaction_row_count.toLocaleString('id-ID')}
                        </td>
                        <td className="py-2.5 text-right font-semibold text-slate-900">
                          {item.total_quantity.toLocaleString('id-ID')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="py-6 text-center text-sm text-slate-500">
                Tidak ada produk pada kombinasi filter yang dipilih.
              </p>
            )}
          </section>

          <p className="text-xs text-slate-500">{overview?.notes}</p>
        </div>
      )}
    </>
  )
}
