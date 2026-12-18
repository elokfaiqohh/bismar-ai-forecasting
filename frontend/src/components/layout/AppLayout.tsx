import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Activity, BarChart3, Boxes, ChevronLeft, ChevronRight, Database, FlaskConical, LayoutDashboard, Menu, PanelLeftClose, PanelLeftOpen, X, type LucideIcon } from 'lucide-react'
import { useHealth } from '../../hooks/useHealth'
import { StatusPill } from '../common/StatusPill'

const links: { label: string; path: string; icon: LucideIcon }[] = [
  { label: 'Overview', path: '/', icon: LayoutDashboard },
  { label: 'BI Dashboard', path: '/dashboard', icon: BarChart3 },
  { label: 'Sales Forecasting', path: '/forecasting', icon: Activity },
  { label: 'Model Evaluation', path: '/evaluation', icon: FlaskConical },
  { label: 'Experiment Analysis', path: '/experiments', icon: Boxes },
  { label: 'Dataset Management', path: '/datasets', icon: Database },
]

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const health = useHealth()
  const location = useLocation()
  const current = links.find((item) => item.path === location.pathname) ?? links[0]

  return <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
    {mobileOpen && <button className="mobile-scrim" aria-label="Tutup menu" onClick={() => setMobileOpen(false)} />}
    <aside className={`sidebar ${mobileOpen ? 'mobile-open' : ''}`}>
      <div className="brand"><div className="brand-mark"><span>B</span><i /></div><div className="brand-copy"><strong>Bismar<span>AI</span></strong><small>BUSINESS INTELLIGENCE</small></div><button className="mobile-close icon-button" aria-label="Tutup navigasi" onClick={() => setMobileOpen(false)}><X size={18} /></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="side-nav" aria-label="Navigasi utama">{links.map(({ label, path, icon: Icon }) => <NavLink key={path} to={path} end={path === '/'} title={collapsed ? label : undefined} onClick={() => setMobileOpen(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><Icon size={19} strokeWidth={1.8} /><span>{label}</span>{label === 'BI Dashboard' && <ChevronRight className="nav-chevron" size={14} />}</NavLink>)}</nav>
      <div className="sidebar-spacer" />
      <div className="sidebar-status"><span className="status-dot" /><span>Environment</span><b>LOCAL</b></div>
      <button className="collapse-button" onClick={() => setCollapsed(!collapsed)} aria-label={collapsed ? 'Perluas sidebar' : 'Ciutkan sidebar'}>{collapsed ? <PanelLeftOpen size={17} /> : <><PanelLeftClose size={17} /><span>Ciutkan menu</span><ChevronLeft size={15} className="collapse-chevron" /></>}</button>
    </aside>
    <div className="main-column">
      <header className="topbar"><button className="mobile-menu icon-button" aria-label="Buka navigasi" onClick={() => setMobileOpen(true)}><Menu size={20} /></button><div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} /><strong>{current.label}</strong></div><div className="topbar-right"><span className="topbar-caption">PT Indo Bismar</span><StatusPill state={health.state} /></div></header>
      <main className="main-content"><Outlet /></main>
      <footer className="app-footer"><span>BismarAI <span className="footer-dot">·</span> Business Intelligence & Sales Forecasting</span><span>Internal analytics workspace</span></footer>
    </div>
  </div>
}
