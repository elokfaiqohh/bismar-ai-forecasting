import type { LucideIcon } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { IntegrationNotice } from '../components/common/IntegrationNotice'

export function ModulePage({ eyebrow, title, description, icon: Icon, pending, detail }: { eyebrow: string; title: string; description: string; icon: LucideIcon; pending: string; detail: string }) {
  return <><PageHeader eyebrow={eyebrow} title={title} description={description} /><div className="module-intro-card"><div className="module-intro-icon"><Icon size={23} /></div><div><span className="eyebrow">MODUL BISMARAI</span><h2>{title}</h2><p>{detail}</p></div><span className="pending-badge"><i /> Integrasi tertunda</span></div><IntegrationNotice title="Endpoint belum tersedia" detail={pending} /><section className="empty-workspace"><div className="empty-symbol"><Icon size={24} /></div><h3>Menunggu sumber data terverifikasi</h3><p>Konten modul akan muncul setelah backend menyediakan endpoint dan dataset yang diperlukan. Tidak ada data contoh yang ditampilkan.</p></section></>
}
