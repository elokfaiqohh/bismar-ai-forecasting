import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  Database,
  Download,
  Eye,
  FileSpreadsheet,
  History,
  PlayCircle,
  RefreshCw,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { ApiError, baseUrl } from '../services/apiClient'
import {
  activateDataset,
  activateDemoDataset,
  getDatasetPreview,
  getDatasetSummary,
  listDatasetHistory,
  listDatasets,
  listDemoDatasets,
  uploadDataset,
} from '../services/datasetService'
import type {
  DatasetHistoryEntry,
  DatasetPreviewResponse,
  DatasetSummaryResponse,
  DatasetVersionItem,
  DemoDatasetItem,
} from '../types/api'

function formatDateTime(value: string): string {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString('id-ID', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function DatasetsPage() {
  const [versions, setVersions] = useState<DatasetVersionItem[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [history, setHistory] = useState<DatasetHistoryEntry[]>([])
  const [demoDatasets, setDemoDatasets] = useState<DemoDatasetItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [versionName, setVersionName] = useState('')
  const [uploadMode, setUploadMode] = useState<'replace' | 'append'>('replace')
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)
  const [demoLoadingKey, setDemoLoadingKey] = useState<string | null>(null)

  const [preview, setPreview] = useState<DatasetPreviewResponse | null>(null)
  const [summary, setSummary] = useState<DatasetSummaryResponse | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const [pendingActivate, setPendingActivate] = useState<DatasetVersionItem | null>(null)
  const [activatingId, setActivatingId] = useState<number | null>(null)

  const refreshAll = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [listRes, historyRes, demoRes] = await Promise.all([listDatasets(), listDatasetHistory(), listDemoDatasets()])
      setVersions(listRes.versions)
      setActiveId(listRes.active_dataset_id)
      setHistory(historyRes.entries)
      setDemoDatasets(demoRes.demos)
    } catch (error) {
      setLoadError(error instanceof ApiError ? error.message : 'Gagal memuat daftar versi dataset.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshAll()
  }, [refreshAll])

  const activeVersion = useMemo(
    () => versions.find((item) => item.id === activeId) ?? null,
    [versions, activeId],
  )

  async function handleUpload(event: FormEvent) {
    event.preventDefault()
    setUploadError(null)
    setFeedback(null)

    if (!selectedFile) {
      setUploadError('Pilih file CSV terlebih dahulu sebelum mengunggah.')
      return
    }
    if (!selectedFile.name.toLowerCase().endsWith('.csv')) {
      setUploadError('Format file harus .csv sesuai standar validasi BismarAI.')
      return
    }

    setUploading(true)
    try {
      const csvContent = await selectedFile.text()
      const created = await uploadDataset({
        filename: selectedFile.name,
        csv_content: csvContent,
        version_name: versionName.trim() || undefined,
        mode: uploadMode,
      })
      setSelectedFile(null)
      setVersionName('')
      setFeedback(
        `Versi "${created.version_name}" berhasil divalidasi (${created.row_count} baris valid). Klik Aktifkan untuk menjadikannya dataset aktif.`,
      )
      await refreshAll()
      await handleInspect(created.id)
    } catch (error) {
      setUploadError(error instanceof ApiError ? error.message : 'Gagal mengunggah dan memvalidasi CSV.')
    } finally {
      setUploading(false)
    }
  }

  async function handleInspect(versionId: number) {
    setDetailLoading(true)
    setDetailError(null)
    try {
      const [previewRes, summaryRes] = await Promise.all([
        getDatasetPreview(versionId),
        getDatasetSummary(versionId),
      ])
      setPreview(previewRes)
      setSummary(summaryRes)
    } catch (error) {
      setDetailError(error instanceof ApiError ? error.message : 'Gagal memuat preview dan ringkasan dataset.')
    } finally {
      setDetailLoading(false)
    }
  }

  async function handleConfirmActivate() {
    if (!pendingActivate) return
    setActivatingId(pendingActivate.id)
    setUploadError(null)
    setFeedback(null)
    try {
      const result = await activateDataset(pendingActivate.id, true)
      setFeedback(`Dataset "${result.activated_version.version_name}" sekarang menjadi dataset aktif.`)
      setPendingActivate(null)
      await refreshAll()
      if (summary?.version_id === result.activated_version.id) {
        await handleInspect(result.activated_version.id)
      }
    } catch (error) {
      setUploadError(error instanceof ApiError ? error.message : 'Gagal mengaktifkan versi dataset.')
    } finally {
      setActivatingId(null)
    }
  }

  async function handleActivateDemo(key: string) {
    setDemoLoadingKey(key)
    setUploadError(null)
    setFeedback(null)
    try {
      const result = await activateDemoDataset(key)
      setFeedback(`Dataset demo "${result.activated_version.version_name}" aktif. Hasil forecasting kini mengikuti dataset ini.`)
      await refreshAll()
      await handleInspect(result.activated_version.id)
    } catch (error) {
      setUploadError(error instanceof ApiError ? error.message : 'Gagal mengaktifkan dataset demo.')
    } finally {
      setDemoLoadingKey(null)
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="DATA GOVERNANCE"
        title="Dataset Management"
        description="Unggah CSV transaksi, periksa hasil validasi, lihat preview, dan kelola versi dataset aktif."
        action={
          <button className="button button-secondary" onClick={() => void refreshAll()} disabled={loading}>
            <RefreshCw size={15} />
            Segarkan data
          </button>
        }
      />

      {loadError && (
        <div className="inline-alert" role="alert">
          <span>{loadError}</span>
          <button className="button button-small" onClick={() => void refreshAll()}>
            Coba lagi
          </button>
        </div>
      )}

      {feedback && (
        <div className="mb-4 flex items-center gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <CheckCircle2 size={17} className="shrink-0 text-emerald-600" />
          <span>{feedback}</span>
        </div>
      )}

      {uploadError && (
        <div className="inline-alert" role="alert">
          <span>{uploadError}</span>
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-emerald-50 text-emerald-700">
              <PlayCircle size={18} />
            </div>
            <div>
              <div className="eyebrow">DEMO DATASETS</div>
              <h2 className="text-base font-semibold text-slate-900">Pilih Dataset Demo (A/B) untuk Coba Forecast</h2>
              <p className="mt-1 text-xs text-slate-500">Pilih salah satu dataset demo agar hasil prediksi/forecasting berbeda. Anda juga bisa download CSV-nya lalu unggah ulang untuk mencoba alur upload.</p>
            </div>
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          {demoDatasets.map((demo) => {
            const isActiveDemo = activeVersion?.version_name === demo.version_name
            return (
              <div key={demo.key} className={`rounded-lg border p-4 ${isActiveDemo ? 'border-emerald-300 bg-emerald-50/50' : 'border-slate-200 bg-slate-50'}`}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900">{demo.version_name}</h3>
                      {isActiveDemo && <span className="inline-flex rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">Aktif</span>}
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{demo.description}</p>
                    <p className="mt-2 text-[11px] text-slate-500">
                      {demo.row_count.toLocaleString('id-ID')} baris • {demo.date_min ?? '-'} s.d. {demo.date_max ?? '-'}
                    </p>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleActivateDemo(demo.key)}
                    disabled={!demo.available || demoLoadingKey !== null}
                    className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                  >
                    <PlayCircle size={13} />
                    {demoLoadingKey === demo.key ? 'Mengaktifkan...' : 'Pakai Dataset Ini'}
                  </button>
                  <a
                    href={`${baseUrl}${demo.download_url}`}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    download={demo.filename}
                  >
                    <Download size={13} />
                    Download CSV
                  </a>
                </div>
              </div>
            )
          })}
          {!loading && demoDatasets.length === 0 && (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
              Demo dataset belum tersedia di server.
            </div>
          )}
        </div>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-blue-50 text-blue-600">
              <Upload size={18} />
            </div>
            <div>
              <div className="eyebrow">UPLOAD &amp; VALIDATION</div>
              <h2 className="text-base font-semibold text-slate-900">Unggah Dataset CSV Transaksi</h2>
            </div>
          </div>

          <form onSubmit={(e) => void handleUpload(e)} className="grid gap-3.5">
            <label className="grid gap-1.5 text-xs font-medium text-slate-700">
              File CSV sumber
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm text-slate-800 file:mr-3 file:rounded-md file:border-0 file:bg-blue-600 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white"
              />
            </label>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1.5 text-xs font-medium text-slate-700">
                Nama versi (opsional)
                <input
                  type="text"
                  value={versionName}
                  onChange={(e) => setVersionName(e.target.value)}
                  placeholder="Contoh: penjualan-nov-2025"
                  maxLength={120}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </label>

              <label className="grid gap-1.5 text-xs font-medium text-slate-700">
                Mode impor
                <select
                  value={uploadMode}
                  onChange={(e) => setUploadMode(e.target.value as 'replace' | 'append')}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  <option value="replace">Replace (versi baru terpisah)</option>
                  <option value="append">Append (catatan penambahan)</option>
                </select>
              </label>
            </div>

            <p className="text-xs leading-relaxed text-slate-500">
              Kolom wajib: Tanggal, Nama_Barang, Tipe_Transaksi, Kuantitas (&gt; 0), Satuan, Kategori. Upload tidak langsung menimpa dataset aktif sebelum Anda mengonfirmasi aktivasi.
            </p>

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="submit"
                disabled={uploading}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                <Upload size={15} />
                {uploading ? 'Memvalidasi CSV...' : 'Unggah & Validasi'}
              </button>
            </div>
          </form>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-700">
              <ShieldCheck size={18} />
            </div>
            <div>
              <div className="eyebrow">ACTIVE DATASET</div>
              <h2 className="text-base font-semibold text-slate-900">Status Dataset Aktif</h2>
            </div>
          </div>

          {activeVersion ? (
            <div className="grid gap-2.5 text-sm">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Versi aktif</span>
                <div className="flex items-center gap-2">
                  {activeVersion.validation_report.is_demo === true && (
                    <span className="inline-flex rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                      Preview Demo
                    </span>
                  )}
                  <strong className="text-slate-900">{activeVersion.version_name}</strong>
                </div>
              </div>
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">File sumber</span>
                <span className="font-medium text-slate-800">{activeVersion.source_filename}</span>
              </div>
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Baris valid</span>
                <span className="font-medium text-slate-800">{activeVersion.row_count.toLocaleString('id-ID')}</span>
              </div>
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <span className="text-slate-500">Rentang tanggal</span>
                <span className="font-medium text-slate-800">
                  {activeVersion.validation_report.date_min ?? '-'} s.d.{' '}
                  {activeVersion.validation_report.date_max ?? '-'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Observasi harian</span>
                <span className="font-medium text-slate-800">
                  {activeVersion.validation_report.modeling_readiness?.daily_observations ?? '-'} hari
                </span>
              </div>
              {activeVersion.validation_report.is_demo === true && (
                <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
                  Dataset ini adalah data sintetis demo (Preview Mode), bukan data penjualan aktual PT Indo Bismar. Anda dapat mengunggah dan mengaktifkan dataset sendiri kapan saja.
                </p>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600">
              Belum ada dataset aktif. Unggah file CSV lalu aktifkan versi yang telah tervalidasi.
            </div>
          )}
        </article>
      </section>

      {pendingActivate && (
        <div
          className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
          role="dialog"
          aria-label="Konfirmasi aktivasi dataset"
        >
          <div>
            <strong>Konfirmasi aktivasi dataset "{pendingActivate.version_name}"</strong>
            <p className="mt-0.5 text-xs text-amber-800">
              Versi aktif sebelumnya tetap tersimpan di riwayat versi dan dapat diaktifkan kembali kapan saja.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="button button-secondary"
              onClick={() => setPendingActivate(null)}
              disabled={activatingId !== null}
            >
              Batal
            </button>
            <button
              type="button"
              onClick={() => void handleConfirmActivate()}
              disabled={activatingId !== null}
              className="rounded-lg bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
            >
              {activatingId === pendingActivate.id ? 'Mengaktifkan...' : 'Ya, Aktifkan Versi Ini'}
            </button>
          </div>
        </div>
      )}

      <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Database size={18} className="text-slate-600" />
            <div>
              <div className="eyebrow">VERSION REGISTRY</div>
              <h2 className="text-base font-semibold text-slate-900">Daftar Versi Dataset ({versions.length})</h2>
            </div>
          </div>
        </div>

        {loading ? (
          <p className="py-6 text-center text-sm text-slate-500">Memuat daftar versi dataset...</p>
        ) : versions.length === 0 ? (
          <section className="empty-workspace">
            <div className="empty-symbol">
              <FileSpreadsheet size={24} />
            </div>
            <h3>Belum ada dataset terunggah</h3>
            <p>              Jika backend baru dijalankan, demo dataset bawaan akan dimuat otomatis saat tersedia. Anda juga dapat mengunggah file CSV penjualan BismarAI untuk memulai validasi dan manajemen versi.</p>
          </section>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500">
                  <th className="py-2.5 pr-4">Versi</th>
                  <th className="py-2.5 pr-4">File</th>
                  <th className="py-2.5 pr-4">Baris Valid</th>
                  <th className="py-2.5 pr-4">Rentang Tanggal</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5 pr-4">Dibuat</th>
                  <th className="py-2.5 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {versions.map((item) => (
                  <tr key={item.id} className="border-b border-slate-100 last:border-0">
                    <td className="py-3 pr-4 font-semibold text-slate-900">{item.version_name}</td>
                    <td className="py-3 pr-4 text-slate-600">{item.source_filename}</td>
                    <td className="py-3 pr-4 text-slate-700">{item.row_count.toLocaleString('id-ID')}</td>
                    <td className="py-3 pr-4 text-slate-600">
                      {item.validation_report.date_min ?? '-'} s.d. {item.validation_report.date_max ?? '-'}
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {item.is_active ? (
                          <span className="inline-flex rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                            Aktif
                          </span>
                        ) : (
                          <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                            Arsip
                          </span>
                        )}
                        {item.validation_report.is_demo === true && (
                          <span className="inline-flex rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                            Demo
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-500">{formatDateTime(item.created_at)}</td>
                    <td className="py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void handleInspect(item.id)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Eye size={13} />
                          Preview
                        </button>
                        {!item.is_active && (
                          <button
                            type="button"
                            onClick={() => setPendingActivate(item)}
                            className="rounded-md bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-700"
                          >
                            Aktifkan
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {(detailLoading || detailError || (preview && summary)) && (
        <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {detailLoading && <p className="text-sm text-slate-500">Memuat preview dan ringkasan dataset...</p>}
          {detailError && (
            <div className="inline-alert" role="alert">
              <span>{detailError}</span>
            </div>
          )}
          {!detailLoading && !detailError && preview && summary && (
            <div className="grid gap-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <div className="eyebrow">DATASET INSPECTION</div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Preview &amp; Ringkasan: {summary.version_name}
                  </h2>
                </div>
                <span className="text-xs text-slate-500">
                  Menampilkan {preview.preview_count} dari {preview.total_rows.toLocaleString('id-ID')} baris valid
                </span>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">Total Kuantitas</div>
                  <div className="mt-1 text-lg font-semibold text-slate-900">
                    {(summary.validation_report.total_quantity ?? 0).toLocaleString('id-ID')}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">Hari Transaksi Unik</div>
                  <div className="mt-1 text-lg font-semibold text-slate-900">
                    {summary.validation_report.unique_dates ?? 0}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">Baris Modeling (pasca warm-up)</div>
                  <div className="mt-1 text-lg font-semibold text-slate-900">
                    {summary.validation_report.modeling_readiness?.modeling_rows_after_warmup ?? 0}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">Ditolak / Duplikat</div>
                  <div className="mt-1 text-lg font-semibold text-slate-900">
                    {summary.validation_report.rejected_row_count ?? 0} /{' '}
                    {summary.validation_report.skipped_duplicate_count ?? 0}
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      {preview.columns.map((col) => (
                        <th key={col} className="whitespace-nowrap border-b border-slate-200 px-3 py-2 font-semibold">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row, idx) => (
                      <tr key={idx} className="border-b border-slate-100 last:border-0">
                        {preview.columns.map((col) => (
                          <td key={col} className="whitespace-nowrap px-3 py-2 text-slate-700">
                            {String(row[col] ?? '')}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex items-center gap-2">
          <History size={17} className="text-slate-600" />
          <div>
            <div className="eyebrow">AUDIT TRAIL</div>
            <h2 className="text-base font-semibold text-slate-900">Histori Perubahan Versi</h2>
          </div>
        </div>
        {history.length === 0 ? (
          <p className="text-sm text-slate-500">Belum ada aktivitas perubahan versi dataset.</p>
        ) : (
          <ul className="grid gap-2 text-sm">
            {history.map((entry, idx) => (
              <li
                key={`${entry.version_id}-${entry.timestamp}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2"
              >
                <div>
                  <span className="font-semibold text-slate-900">{entry.version_name}</span>{' '}
                  <span className="text-slate-500">({entry.action})</span> —{' '}
                  <span className="text-slate-700">{entry.note}</span>
                </div>
                <span className="text-xs text-slate-500">{formatDateTime(entry.timestamp)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
