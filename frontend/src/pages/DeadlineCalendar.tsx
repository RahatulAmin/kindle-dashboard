import { useState } from 'react'
import type { Entry } from '../services/admin'
import { useResource, type Preferences } from '../services/admin'

export function DeadlineCalendar({ entries, onEdit }: { entries: Entry[]; onEdit: (item: Entry) => void }) {
  const prefs = useResource<Preferences>('settings')
  const [offset, setOffset] = useState(0)
  // Interpret the date in the same timezone as the Kindle, regardless of browser timezone.
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: prefs.data?.weather.timezone, year: 'numeric', month: '2-digit', day: '2-digit' })
    .formatToParts(new Date())
  const part = (key: string) => Number(today.find(value => value.type === key)?.value)
  const base = new Date(part('year'), part('month') - 1 + offset, 1, 12)
  const year = base.getFullYear(), month = base.getMonth()
  const leading = (base.getDay() + 6) % 7
  const length = new Date(year, month + 1, 0).getDate()
  const cells = Array.from({ length: Math.ceil((leading + length) / 7) * 7 }, (_, i) => i - leading + 1)
  const active = entries.filter(item => !item.archived && !item.completed)
  const dateKey = (day: number) => [year, String(month + 1).padStart(2, '0'), String(day).padStart(2, '0')].join('-')
  return <section className="panel mt-5" aria-label="Monthly deadlines calendar">
    <div className="section-head items-center"><div><h2 className="section-title">{base.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</h2><p className="muted text-sm">Active deadlines · {prefs.data?.weather.timezone ?? 'Loading timezone'}</p></div>
      <div className="flex gap-2"><button className="action" aria-label="Previous month" onClick={() => setOffset(value => value - 1)}>‹</button><button className="action" onClick={() => setOffset(0)}>Today</button><button className="action" aria-label="Next month" onClick={() => setOffset(value => value + 1)}>›</button></div>
    </div>
    <div className="month-grid mt-4">
      {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(day => <div className="month-day-header" key={day}>{day}</div>)}
      {cells.map((day, i) => {
        const valid = day >= 1 && day <= length
        const isToday = valid && year === part('year') && month === part('month') - 1 && day === part('day')
        const dayEntries = valid ? active.filter(item => item.due_date === dateKey(day)) : []
        return <div key={i} className={'month-day ' + (!valid ? 'outside' : isToday ? 'today' : '')}>
          {valid && <><span className="date-number" aria-current={isToday ? 'date' : undefined}>{day}</span>
          {dayEntries.map(item => <button key={item.id} type="button" className={'calendar-entry priority-' + item.priority} title={item.title} onClick={() => onEdit(item)}>{item.title}</button>)}</>}
        </div>
      })}
    </div>
    <p className="muted text-xs mt-3">Select a deadline to edit its details. The complete list is below.</p>
  </section>
}
