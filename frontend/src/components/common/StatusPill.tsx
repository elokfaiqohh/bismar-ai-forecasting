import { CheckCircle2, CircleAlert, LoaderCircle, WifiOff } from 'lucide-react'
import type { ApiState } from '../../types/api'

const labels: Record<ApiState, string> = {
  loading: 'Memeriksa API',
  connected: 'API terhubung',
  unavailable: 'API tidak tersedia',
}

export function StatusPill({ state }: { state: ApiState }) {
  const Icon = state === 'connected' ? CheckCircle2 : state === 'loading' ? LoaderCircle : WifiOff
  return <span className={`status-pill status-${state}`}><Icon size={14} className={state === 'loading' ? 'spin' : ''} />{labels[state]}</span>
}

export function DependencyLine({ label, value }: { label: string; value?: string }) {
  const connected = value === 'connected' || value === 'available'
  const unknown = !value
  const Icon = unknown ? CircleAlert : connected ? CheckCircle2 : WifiOff
  const text = unknown ? 'Belum diketahui' : value === 'not_configured' ? 'Belum dikonfigurasi' : value === 'not_available' ? 'Belum tersedia' : value === 'unavailable' ? 'Tidak terjangkau' : connected ? 'Siap' : value
  return <div className="dependency-line"><span>{label}</span><span className={connected ? 'dependency-ok' : 'dependency-pending'}><Icon size={14} />{text}</span></div>
}
