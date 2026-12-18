import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { RefreshCw } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { getModelEvaluation } from '../services/evaluationService'
import { getModelStatus } from '../services/forecastingService'
const fmt = (v: any, d=4) => (typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString('id-ID', { maximumFractionDigits: d }) : '-')
export function EvaluationPage() {
  const [data, setData] = useState<any>(null); const [model, setModel] = useState<any>(null); const [err, setErr] = useState<string | null>(null); const [loading, setLoading] = useState(true)
  const load = async () => { setLoading(true); setErr(null); try { const [e,m] = await Promise.all([getModelEvaluation(), getModelStatus()]); setData(e); setModel(m)} catch(e:any){ setErr(e?.message||'Gagal memuat evaluasi.')} finally { setLoading(false)} }
  useEffect(()=>{ void load() },[])
  const xo = data?.xgboost_optuna_per_split ?? []
  const comp = (data?.per_split_comparison ?? []).map((r:any)=>({ split:r.split, 'XGBoost RMSE': r.xgboost_optuna?.rmse, 'Mean RMSE': r.mean_baseline?.rmse }))
  const shap = data?.shap_summary?.items ?? []
  return (<>
    <PageHeader eyebrow="MODEL QUALITY" title="Model Evaluation" description="Evaluasi performa model XGBoost+Optuna vs baseline Mean berdasarkan hasil eksperimen holdout (8 split) dari notebook penelitian." action={<button className="button button-secondary" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/>Segarkan</button>} />
    {err && <div className="inline-alert" role="alert"><span>{err}</span></div>}
    {loading && <section className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Memuat evaluasi model...</section>}
    {data && (<div className="grid gap-5">
      <section className="grid gap-4 lg:grid-cols-2">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">MODEL OVERVIEW</div><h2 className="text-base font-semibold text-slate-900">XGBoost + Optuna (Model Utama)</h2>
          <div className="mt-3 grid gap-2 text-sm">
            <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Algoritma</span><span className="font-medium">{data.model_overview?.algorithm}</span></div>
            <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Fitur / Observasi</span><span className="font-medium">{data.model_overview?.n_features} fitur / {data.model_overview?.n_observations} observasi</span></div>
            <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Target / Scaler</span><span className="font-medium">Target_Qty / MinMaxScaler</span></div>
            <div className="flex justify-between border-b border-slate-100 pb-2"><span className="text-slate-500">Status artifact</span><span className={`font-semibold ${model?.ready?'text-emerald-700':'text-amber-700'}`}>{model?.ready?'Loaded / Ready':(model?.loading_status ?? '-')}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Sumber evaluasi</span><span className="font-medium text-right">48 eksperimen holdout (notebook)</span></div>
          </div>
          <p className="mt-3 text-xs text-slate-500">Catatan: artifact final dilatih pada seluruh 260 observasi; metrik di halaman ini berasal dari evaluasi holdout 8 split (bukan prediksi in-sample artifact final).</p>
        </article>
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">TRADE-OFF (RATA-RATA 8 SPLIT)</div><h2 className="text-base font-semibold text-slate-900">XGBoost+Optuna vs Mean Baseline</h2>
          <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-lg bg-slate-50 p-3"><div className="text-xs text-slate-500">RMSE (lebih rendah lebih baik)</div><div className="mt-1 font-semibold">XGBoost: {fmt(data.averages?.xgboost_optuna?.rmse)}</div><div className="font-semibold text-emerald-700">Mean: {fmt(data.averages?.mean_baseline?.rmse)} (unggul)</div></div>
            <div className="rounded-lg bg-slate-50 p-3"><div className="text-xs text-slate-500">MAE (lebih rendah lebih baik)</div><div className="mt-1 font-semibold text-emerald-700">XGBoost: {fmt(data.averages?.xgboost_optuna?.mae)} (unggul)</div><div className="font-semibold">Mean: {fmt(data.averages?.mean_baseline?.mae)}</div></div>
            <div className="rounded-lg bg-slate-50 p-3"><div className="text-xs text-slate-500">WAPE</div><div className="mt-1 font-semibold text-emerald-700">XGBoost: {fmt(data.averages?.xgboost_optuna?.wape)}% (unggul)</div></div>
            <div className="rounded-lg bg-slate-50 p-3"><div className="text-xs text-slate-500">R2 (XGBoost)</div><div className="mt-1 font-semibold text-amber-700">{fmt(data.averages?.xgboost_optuna?.r2)}</div><div className="text-xs text-slate-500">Negatif di seluruh split</div></div>
          </div>
          <p className="mt-3 text-xs text-slate-600">{data.tradeoff?.note}</p>
        </article>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">PER-SPLIT COMPARISON</div><h2 className="text-base font-semibold text-slate-900">RMSE per Data Split (XGBoost+Optuna vs Mean)</h2>
        <div className="mt-4 h-72 w-full"><ResponsiveContainer width="100%" height="100%"><LineChart data={comp}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/><XAxis dataKey="split"/><YAxis/><Tooltip/><Legend/><Line type="monotone" dataKey="XGBoost RMSE" stroke="#2563eb" strokeWidth={2}/><Line type="monotone" dataKey="Mean RMSE" stroke="#64748b" strokeWidth={2}/></LineChart></ResponsiveContainer></div>
        <p className="mt-2 text-xs text-slate-500">Mean lebih rendah (lebih baik) pada RMSE di semua split; XGBoost+Optuna lebih baik pada MAE/WAPE/MASE.</p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">DETAIL METRIK (HOLDOUT)</div><h2 className="text-base font-semibold text-slate-900">XGBoost+Optuna per Split</h2>
        <div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500"><th className="py-2 pr-3">Split</th><th className="py-2 pr-3">MAE</th><th className="py-2 pr-3">MSE</th><th className="py-2 pr-3">RMSE</th><th className="py-2 pr-3">R2</th><th className="py-2 pr-3">WAPE</th><th className="py-2">MASE</th></tr></thead><tbody>
          {xo.map((r:any)=>(<tr key={r.split} className="border-b border-slate-100"><td className="py-2 pr-3 font-medium">{r.split}</td><td className="py-2 pr-3">{fmt(r.mae)}</td><td className="py-2 pr-3">{fmt(r.mse,2)}</td><td className="py-2 pr-3">{fmt(r.rmse)}</td><td className="py-2 pr-3">{fmt(r.r2)}</td><td className="py-2 pr-3">{fmt(r.wape)}%</td><td className="py-2">{fmt(r.mase)}</td></tr>))}
        </tbody></table></div>
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">BOOTSTRAP CI (RINGKASAN)</div><h2 className="text-base font-semibold text-slate-900">Lebar CI 95% (XGBoost+Optuna)</h2>
          <p className="mt-1 text-xs text-slate-500">Sumber: ringkasan lebar confidence interval bootstrap 1.000 iterasi (output notebook). Ringkasan, bukan CI buatan per prediksi.</p>
          <div className="mt-3 overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-slate-200 text-xs uppercase text-slate-500"><th className="py-2 pr-3 text-left">Metrik</th><th className="py-2 pr-3 text-left">Rata-rata Lebar CI</th><th className="py-2 text-left">SD Lebar CI</th></tr></thead><tbody>
            {(data.bootstrap_ci_width_summary?.xgboost_optuna ?? []).map((r:any)=>(<tr key={r.metric} className="border-b border-slate-100"><td className="py-2 pr-3 font-medium">{r.metric}</td><td className="py-2 pr-3">{fmt(r.avg_ci_width)}</td><td className="py-2">{fmt(r.std_ci_width)}</td></tr>))}
          </tbody></table></div>
        </article>
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><div className="eyebrow">SHAP (DARI NOTEBOOK)</div><h2 className="text-base font-semibold text-slate-900">Kontribusi Fitur (XGBoost, SHAP)</h2>
          <p className="mt-1 text-xs text-slate-500">{data.shap_summary?.note}</p>
          {shap.length ? <div className="mt-3 h-72 w-full"><ResponsiveContainer width="100%" height="100%"><BarChart data={shap.slice(0,10)} layout="vertical" margin={{left:20}}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/><XAxis type="number"/><YAxis type="category" dataKey="feature" width={100} tick={{fontSize:11}}/><Tooltip/><Bar dataKey="contribution_pct" name="Kontribusi %" fill="#2563eb" radius={[0,4,4,0]} /></BarChart></ResponsiveContainer></div> : <p className="mt-3 text-sm text-slate-500">Data SHAP tidak tersedia.</p>}
        </article>
      </section>

      <section className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700"><div className="font-semibold text-slate-900">Interpretasi</div>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Model utama: <strong>XGBoost + Optuna</strong>; baseline pembanding: <strong>Mean</strong>.</li>
          <li>XGBoost+Optuna unggul pada <strong>MAE, WAPE, MASE</strong> di seluruh 8 split; Mean unggul pada <strong>RMSE</strong> di seluruh 8 split.</li>
          <li>R2 XGBoost negatif di seluruh split (keterbatasan penting; tidak disembunyikan).</li>
          <li>Prediksi in-sample artifact final bukan metrik holdout. Halaman ini memakai hasil eksperimen holdout dari notebook.</li>
        </ul>
      </section>
    </div>)}
  </>)
}
