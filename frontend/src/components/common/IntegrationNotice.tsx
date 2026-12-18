import { Cable, CircleAlert } from 'lucide-react'

export function IntegrationNotice({ title = 'Integrasi backend belum tersedia', detail }: { title?: string; detail: string }) {
  return <section className="integration-notice" role="status"><div className="notice-icon"><Cable size={19} /></div><div><h3>{title}</h3><p>{detail}</p></div><CircleAlert className="notice-mark" size={18} /></section>
}
