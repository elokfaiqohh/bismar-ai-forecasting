import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { RefreshCw } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { getExperimentSummary, getExperiments } from '../services/evaluationService'
const fmt = (v:any,d=4)=> typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('id-ID',{maximumFractionDigits:d}):'-'
export function ExperimentsPage(){
  const [summary,setSummary]=useState<any>(null); const [rows,setRows]=useState<any[]>([]); const [total,setTotal]=useState(0)
  const [loading,setLoading]=useState(true); const [err,setErr]=useState<string|null>(null)
  const [model,setModel]=useState(''); const [tuning,setTuning]=useState(''); const [split,setSplit]=useState('')
  const [sortBy,setSortBy]=useState('rmse'); const [sortDir,setSortDir]=useState('asc'); const [q,setQ]=useState('')
  const load = async ()=>{ setLoading(true); setErr(null); try{ const params:Record<string,string>={sort_by:sortBy,sort_dir:sortDir}; if(model) params.model=model; if(tuning) params.tuning=tuning; if(split) params.split=split; if(q) params.q=q; const [s,r]=await Promise.all([getExperimentSummary(), getExperiments(params)]); setSummary(s); setRows(r.items||[]); setTotal(r.total||0)}catch(e:any){ setErr(e?.message||'Gagal memuat eksperimen.') } finally{ setLoading(false) } }
  useEffect(()=>{ void load() },[model,tuning,split,sortBy,sortDir])
  const best = summary?.best_by_metric || {}
  const chartData = useMemo(()=>{ const groups:Record<string,{name:string; sum:number; n:number}> = {}; for(const r of rows){ const k=`${r.model}+${r.tuning}`; groups[k]=groups[k]||{name:k,sum:0,n:0}; groups[k].sum+=Number(r.rmse||0); groups[k].n+=1 } return Object.values(groups).map(g=>({name:g.name, avg_rmse: g.n? g.sum/g.n:0})) },[rows])
  return (<>
    <PageHeader eyebrow="RESEARCH & TUNING" title="Experiment Analysis" description="Eksplorasi 48 eksperimen model (XGBoost/LightGBM x Grid/Random/Optuna x 8 split) dari hasil notebook penelitian." action={<button className="button button-secondary" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/>Segarkan</button>} />
    {err && <div className="inline-alert" role="alert"><span>{err}</span></div>}
    {summary && <div className="grid gap-5">
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs text-slate-500">Total Eksperimen</div><div className="mt-2 text-2xl font-bold">{summary.total_experiments}</div><div className="mt-1 text-xs text-slate-500">Sumber: notebook (output nyata)</div></article>
        <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs text-slate-500">Distribusi Algoritma</div><div className="mt-2 text-sm font-semibold">XGBoost: {summary.by_model?.XGBoost ?? 0}</div><div className="text-sm font-semibold">LightGBM: {summary.by_model?.LightGBM ?? 0}</div></article>
        <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs text-slate-500">Distribusi Tuning</div><div className="mt-2 text-sm">Grid: {summary.by_tuning?.GridSearchCV ?? 0} | Random: {summary.by_tuning?.RandomizedSearchCV ?? 0} | Optuna: {summary.by_tuning?.Optuna ?? 0}</div></article>
        <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-xs text-slate-500">Split</div><div className="mt-2 text-sm">8 konfigurasi (60:40 s.d. 80:20)</div></article>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">BEST BY METRIC (DATA ASLI)</div><h2 className="text-base font-semibold text-slate-900">Eksperimen Terbaik per Metrik</h2>
        <p className="mt-1 text-xs text-slate-500">Tidak ada satu metrik tunggal yang mewakili semua kualitas; gunakan trade-off.</p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-sm">{Object.entries(best).map(([k,v]:any)=>(<div key={k} className="rounded-lg bg-slate-50 p-3"><div className="text-xs uppercase text-slate-500">{k}</div><div className="font-semibold">{v?.model} + {v?.tuning} ({v?.split})</div><div className="text-slate-700">Nilai: {fmt(v?.value)}</div></div>))}</div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-3"><div><div className="eyebrow">EXPERIMENT EXPLORER</div><h2 className="text-base font-semibold text-slate-900">Tabel Eksperimen ({total})</h2></div>
          <div className="flex flex-wrap gap-2 text-xs">
            <select value={model} onChange={e=>setModel(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5"><option value="">Semua model</option><option value="XGBoost">XGBoost</option><option value="LightGBM">LightGBM</option></select>
            <select value={tuning} onChange={e=>setTuning(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5"><option value="">Semua tuning</option><option value="GridSearchCV">GridSearchCV</option><option value="RandomizedSearchCV">RandomizedSearchCV</option><option value="Optuna">Optuna</option></select>
            <select value={split} onChange={e=>setSplit(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5"><option value="">Semua split</option>{['60:40','65:35','67:33','70:30','73:27','75:25','77:23','80:20'].map(s=><option key={s} value={s}>{s}</option>)}</select>
            <select value={sortBy} onChange={e=>setSortBy(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">{['rmse','mae','mse','r2','wape','mase','experiment_no','split'].map(s=><option key={s} value={s}>Sort: {s}</option>)}</select>
            <select value={sortDir} onChange={e=>setSortDir(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5"><option value="asc">Asc</option><option value="desc">Desc</option></select>
            <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Cari..." className="rounded border border-slate-300 px-2 py-1.5" />
            <button className="button button-small" onClick={()=>void load()}>Terapkan</button>
          </div>
        </div>
        <div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500"><th className="py-2 pr-2">#</th><th className="py-2 pr-2">Model</th><th className="py-2 pr-2">Tuning</th><th className="py-2 pr-2">Split</th><th className="py-2 pr-2">MAE</th><th className="py-2 pr-2">MSE</th><th className="py-2 pr-2">RMSE</th><th className="py-2 pr-2">R2</th><th className="py-2 pr-2">WAPE</th><th className="py-2">MASE</th></tr></thead><tbody>
          {rows.map((r:any)=>(<tr key={r.experiment_no} className="border-b border-slate-100"><td className="py-2 pr-2">{r.experiment_no}</td><td className="py-2 pr-2 font-medium">{r.model}</td><td className="py-2 pr-2">{r.tuning}</td><td className="py-2 pr-2">{r.split}</td><td className="py-2 pr-2">{fmt(r.mae)}</td><td className="py-2 pr-2">{fmt(r.mse,2)}</td><td className="py-2 pr-2">{fmt(r.rmse)}</td><td className="py-2 pr-2">{fmt(r.r2)}</td><td className="py-2 pr-2">{fmt(r.wape)}%</td><td className="py-2">{fmt(r.mase)}</td></tr>))}
          {!rows.length && !loading && <tr><td colSpan={10} className="py-6 text-center text-slate-500">Tidak ada data eksperimen untuk filter ini.</td></tr>}
        </tbody></table></div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">PERBANDINGAN (FILTER AKTIF)</div><h2 className="text-base font-semibold text-slate-900">Rata-rata RMSE per Kombinasi (hasil filter)</h2>
        <div className="mt-3 h-72 w-full"><ResponsiveContainer width="100%" height="100%"><BarChart data={chartData}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/><XAxis dataKey="name" tick={{fontSize:11}} interval={0} angle={-10} height={60}/><YAxis/><Tooltip/><Legend/><Bar dataKey="avg_rmse" name="Avg RMSE" fill="#2563eb" radius={[4,4,0,0]} /></BarChart></ResponsiveContainer></div>
        <p className="mt-2 text-xs text-slate-500">Grafik mengikuti filter aktif; gunakan trade-off metrik (RMSE vs MAE/WAPE/MASE) dan konteks split.</p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700"><div className="font-semibold text-slate-900">Insight (berdasarkan data eksperimen)</div>
        <ul className="mt-2 list-disc space-y-1 pl-5"><li>XGBoost + Optuna unggul pada MAE/WAPE/MASE vs Mean di seluruh 8 split.</li><li>Mean baseline unggul pada RMSE di seluruh 8 split.</li><li>R2 XGBoost negatif di seluruh split pada hasil eksperimen.</li><li>Prediksi in-sample artifact final bukan pengganti metrik holdout.</li></ul>
      </section>
    </div>}
  </>)
}
