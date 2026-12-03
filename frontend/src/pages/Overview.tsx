import { useEffect } from 'react'
import { Icon } from '../layouts/Icon'
import { useResource, type Entry, type Weather } from '../services/admin'
import { KindlePreview } from './KindlePreview'

type Briefing = { title: string; lines: string[]; updated_at: string }
export function Overview({ token }: { token: string }) {
  const counts = useResource<{ open_tasks: number; active_deadlines: number }>('overview')
  const deadlines = useResource<Entry[]>('deadlines')
  const briefing = useResource<Briefing | null>('briefing')
  const forecast = useResource<Weather>('weather')
  const health = useResource<{ status: string; database: string }>('health')
  const reloadCounts = counts.reload
  const reloadDeadlines = deadlines.reload
  const reloadBriefing = briefing.reload
  const reloadForecast = forecast.reload
  const reloadHealth = health.reload

  useEffect(() => {
    const interval = window.setInterval(() => {
      if (document.hidden) return
      reloadCounts(); reloadDeadlines(); reloadBriefing(); reloadForecast(); reloadHealth()
    }, 30000)
    return () => window.clearInterval(interval)
  }, [reloadCounts, reloadDeadlines, reloadBriefing, reloadForecast, reloadHealth])

  const upcoming = (deadlines.data ?? []).filter(item => !item.completed && !item.archived).slice(0, 4)
  const weather = forecast.data?.weather
  const briefingTime = briefing.data?.updated_at
  return <>
    <div className="section-head overview-heading">
      <div><div className="eyebrow">Your workspace</div><h1 className="page-title">Dashboard overview</h1><p className="page-subtitle">Manage your day and interact with your e-ink display.</p></div>
      <a className="primary inline-flex items-center gap-2" href="#/tasks?new=1"><Icon name="plus" width="18" height="18"/> New task</a>
    </div>
    <div className="metric-grid">
      <a className="metric-card" href="#/tasks"><div className="metric-icon"><Icon name="tasks"/></div><div className="metric-label">Open tasks</div><div className="metric-value">{counts.error ? '—' : counts.data?.open_tasks ?? '—'}</div><div className="metric-link">Manage tasks <Icon name="arrow" width="15" height="15"/></div></a>
      <a className="metric-card" href="#/deadlines"><div className="metric-icon amber"><Icon name="deadlines"/></div><div className="metric-label">Active deadlines</div><div className="metric-value">{counts.error ? '—' : counts.data?.active_deadlines ?? '—'}</div><div className="metric-link">View deadlines <Icon name="arrow" width="15" height="15"/></div></a>
      <a className="metric-card" href="#/briefing"><div className="metric-icon purple"><Icon name="briefing"/></div><div className="metric-label">Muse priorities</div><div className="metric-value">{briefing.error || briefing.data === undefined ? '—' : briefing.data?.lines.length ?? 0}</div><div className="metric-link">{briefingTime ? 'Briefing available' : 'View briefing'} <Icon name="arrow" width="15" height="15"/></div></a>
    </div>
    {counts.error && <p className="error mb-4" role="alert">{counts.error} <button className="underline" onClick={counts.reload}>Retry</button></p>}
    <div className="overview-grid">
      <KindlePreview token={token} onChange={reloadCounts}/>
      <div className="side-stack">
        <section className="panel compact-panel">
          <div className="section-head"><h2 className="section-title">Quick actions</h2></div>
          <div className="quick-links">
            <a href="#/tasks?new=1"><Icon name="plus"/><span>Add a task</span><Icon name="arrow" width="15" height="15"/></a>
            <a href="#/deadlines?new=1"><Icon name="deadlines"/><span>Add a deadline</span><Icon name="arrow" width="15" height="15"/></a>
            <a href="#/briefing"><Icon name="briefing"/><span>View Muse briefing</span><Icon name="arrow" width="15" height="15"/></a>
            <a href="#/widgets"><Icon name="widgets"/><span>Customize widgets</span><Icon name="arrow" width="15" height="15"/></a>
          </div>
        </section>
        <section className="panel compact-panel">
          <div className="section-head"><h2 className="section-title">Deadlines</h2><a className="text-link" href="#/deadlines">View all</a></div>
          {deadlines.error ? <p className="error text-sm" role="alert">{deadlines.error}</p> : deadlines.data === undefined ? <p className="muted text-sm">Loading deadlines…</p> : !upcoming.length ? <p className="muted text-sm">No active deadlines.</p> : <ul className="deadline-list">
            {upcoming.map(item => <li key={item.id}><div className="date-tile"><span>{item.due_date?.slice(8)}</span><small>{item.due_date && new Date(item.due_date + 'T12:00:00').toLocaleDateString(undefined, { month: 'short' })}</small></div><div className="min-w-0"><div className="font-semibold text-sm wrap-anywhere">{item.title}</div><div className={'text-xs mt-1 ' + ((item.days_until ?? 0) < 0 ? 'text-red-700' : 'muted')}>{item.days_until === 0 ? 'Due today' : (item.days_until ?? 0) < 0 ? Math.abs(item.days_until!) + 'd overdue' : 'In ' + item.days_until + ' days'}</div></div></li>)}
          </ul>}
        </section>
        <section className="panel compact-panel">
          <div className="section-head"><h2 className="section-title">System & weather</h2><button className="icon-button" type="button" aria-label="Check system health" onClick={() => { health.reload(); forecast.reload() }}><Icon name="refresh" width="17" height="17"/></button></div>
          <p className="text-sm" role="status"><span className={'status-dot ' + (health.error ? 'status-warning' : health.loading ? 'status-pending' : '')}/>{health.error ? 'Health check failed' : health.loading ? 'Checking NAS…' : health.data?.status === 'ok' && health.data?.database === 'available' ? 'Backend and database available' : 'Check backend status'}</p>
          <div className="mt-4 pt-3 border-t border-slate-100">
            {forecast.error ? <p className="error text-sm">{forecast.error}</p> : weather?.temperature != null ? <><div className="text-xl font-semibold">{Math.round(weather.temperature)}°C <span className="text-sm font-normal muted">{weather.condition}</span></div><p className="muted text-xs mt-1">{forecast.data?.location}{weather.status === 'stale' ? ' · Cached' : ''}</p></> : <p className="muted text-sm">{forecast.loading ? 'Checking weather…' : 'Weather unavailable'}</p>}
            <a className="text-link mt-2 inline-block" href="https://open-meteo.com/">Weather by Open-Meteo</a>
          </div>
        </section>
      </div>
    </div>
  </>
}
