import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { api, ApiError, errorMessage } from '../services/admin'
import { Icon } from '../layouts/Icon'

const tabs = ['todo', 'calendar', 'pomodoro', 'muse'] as const
type Tab = typeof tabs[number]
const labels: Record<Tab, string> = { todo: 'Todo', calendar: 'Calendar', pomodoro: 'Pomodoro', muse: 'Muse' }
type Box = { x: number; y: number; w: number; h: number }
type Region = Box & (
  { action: 'navigate'; page: Tab; number: number } |
  { action: 'complete'; task_id: number; completed: boolean; capability: string; label: string } |
  { action: 'suspend' }
)
type Frame = { width: number; height: number; refresh_rate: number; page: Tab; number: number; png: string; regions: Region[]; filename: string }

export function KindlePreview({ token, revision = 0, onChange, initialPage = 'todo' }: {
  token: string; revision?: number; onChange?: () => void; initialPage?: Tab
}) {
  const [target, setTarget] = useState<{ page: Tab; number: number }>({ page: initialPage, number: 1 })
  const [frame, setFrame] = useState<Frame>()
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [writing, setWriting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [updated, setUpdated] = useState<Date>()
  const writeLock = useRef(false)
  const request = useRef<AbortController | null>(null)
  const interval = frame?.refresh_rate ?? 30

  const refreshNow = useCallback(() => setRefresh(value => value + 1), [])
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden && !writeLock.current) refreshNow()
    }, interval * 1000)
    const onVisible = () => { if (!document.hidden && !writeLock.current) refreshNow() }
    document.addEventListener('visibilitychange', onVisible)
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [interval, refreshNow])

  useEffect(() => {
    if (writing) return
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError('')
    api<Frame>('kindle-preview/frame?' + new URLSearchParams({ page: target.page, number: String(target.number) }), { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return
        setFrame(data)
        setUpdated(new Date())
        // The backend clamps pagination when records disappear.
        if (data.number !== target.number || data.page !== target.page) setTarget({ page: data.page, number: data.number })
      })
      .catch(reason => {
        if (!controller.signal.aborted) {
          setError(errorMessage(reason))
          if (reason instanceof ApiError && reason.status === 404) setFrame(undefined)
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [target, refresh, revision, writing])

  function navigate(page: Tab, number = 1) {
    if (writeLock.current) return
    setNotice('')
    setLoading(true)
    setTarget({ page, number })
  }

  async function activate(region: Region) {
    if (region.action === 'navigate') { navigate(region.page, region.number); return }
    if (region.action !== 'complete' || writeLock.current || loading || error) return
    writeLock.current = true
    request.current?.abort()
    setWriting(true)
    setNotice('')
    try {
      await api('kindle-preview/tasks/' + region.task_id + '/completion', {
        method: 'PUT', token, body: { completed: region.completed, capability: region.capability },
      })
      setNotice(region.completed ? 'Task completed. Your Kindle will pick up the change on its next refresh.' : 'Task reopened. Your Kindle will pick up the change on its next refresh.')
      onChange?.()
    } catch (reason) {
      setNotice(errorMessage(reason) + ' Reloading the preview.')
    } finally {
      writeLock.current = false
      setLoading(true)
      setWriting(false)
    }
  }

  const blocked = loading || writing || !!error
  return <section className="panel preview-card" aria-label="Interactive Kindle preview">
    <div className="section-head">
      <div><div className="eyebrow">Device preview</div><h2 className="section-title">Your Kindle, right here</h2><p className="muted mt-1">Paperwhite 2 · 1024 × 758 · Landscape</p></div>
      <button type="button" className="action inline-flex items-center gap-2" disabled={loading || writing} onClick={refreshNow}><Icon name="refresh" width="16" height="16"/> Refresh</button>
    </div>
    <div className="preview-tabs" aria-label="Preview pages">
      {tabs.map(tab => <button type="button" key={tab} aria-pressed={target.page === tab} disabled={writing} onClick={() => navigate(tab)}>{labels[tab]}</button>)}
    </div>
    {error && <div className="preview-error" role="alert">{error}{frame && " Showing last successful image; interactions are disabled until it refreshes."} <a href="#/settings" className="underline">Display settings</a></div>}
    <div className="kindle-bezel">
      {frame ? <div className="kindle-screen" style={{ aspectRatio: frame.width + ' / ' + frame.height }} aria-busy={loading || writing}>
        <img className="kindle-image" alt={'Kindle ' + labels[frame.page] + ' screen, page ' + frame.number} src={'data:image/png;base64,' + frame.png} width={frame.width} height={frame.height} draggable={false}/>
        {frame.regions.map((region, index) => {
          const style: CSSProperties = { left: 100 * region.x / frame.width + '%', top: 100 * region.y / frame.height + '%', width: 100 * region.w / frame.width + '%', height: 100 * region.h / frame.height + '%' }
          const label = region.action === 'complete' ? region.label : region.action === 'suspend' ? 'Power is controlled on the physical Kindle' : region.page !== frame.page || region.y >= frame.height * .87 ? 'Open ' + labels[region.page] : (region.number > frame.number ? 'Next page' : 'Previous page')
          return <button key={region.action + '-' + index} type="button" className="touch-region" style={style}
            aria-label={label} title={label} disabled={blocked || region.action === 'suspend'} onClick={() => void activate(region)} />
        })}
      </div> : <div className="kindle-screen preview-placeholder" style={{ aspectRatio: '1024 / 758' }} role="status">{loading ? 'Rendering your Kindle screen…' : 'Preview unavailable'}</div>}
      <div className="bezel-label">kindle</div>
    </div>
    {frame && <div className="preview-mobile-actions" aria-label="Accessible preview controls">
      {frame.regions.filter(region => region.action === 'complete').map(region => region.action === 'complete' && <button type="button" key={region.task_id} className="action text-left" disabled={blocked} onClick={() => void activate(region)}>{region.label}</button>)}
      <div className="flex flex-wrap gap-2">{frame.regions.filter(region => region.action === 'navigate' && region.y < frame.height * .87).map(region => region.action === 'navigate' && <button type="button" key={region.number} className="action" disabled={blocked} onClick={() => void activate(region)}>{region.number > frame.number ? 'Next page' : 'Previous page'}</button>)}</div>
    </div>}
    <div className="preview-footer"><span><span className={'status-dot ' + (error ? 'status-warning' : loading || writing ? 'status-pending' : '')}/>{writing ? 'Saving…' : loading ? 'Refreshing…' : error ? 'Preview unavailable' : updated ? 'Rendered ' + updated.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' }) : 'Waiting for frame'}</span><span>Auto-refresh every {interval}s</span></div>
    {notice && <p className="preview-notice" role="status">{notice}</p>}
    <p className="muted text-xs mt-3">Tap the on-screen checkboxes, tabs or page arrows. This uses the same image and data as the Kindle, not a remote screen stream. Power remains device-only.</p>
  </section>
}
