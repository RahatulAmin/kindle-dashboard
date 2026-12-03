import { useState, type ReactNode } from 'react'
import { Icon } from './Icon'

export const pages = {
  overview: 'Overview',
  tasks: 'Tasks',
  deadlines: 'Deadlines',
  pomodoro: 'Pomodoro',
  photos: 'Photo Library',
  display: 'Kindle Display',
  'prayer-times': 'Prayer Times',
  briefing: 'Muse Briefing',
  audit: 'API Activity',
  settings: 'Settings',
  widgets: 'Widgets',
} as const
export type Page = keyof typeof pages

const groups: { title: string; items: Page[] }[] = [
  { title: 'Workspace', items: ['overview', 'tasks', 'deadlines', 'briefing'] },
  { title: 'Personalize', items: ['display', 'widgets', 'prayer-times'] },
  { title: 'System', items: ['settings', 'audit'] },
  { title: 'Planned', items: ['pomodoro', 'photos'] },
]

export function AdminShell({ page, children, account }: { page: Page; children: ReactNode; account: ReactNode }) {
  const [expanded, setExpanded] = useState(false)
  return <div className="workspace">
    <a href="#main" className="sr-only focus:not-sr-only" onClick={event => { event.preventDefault(); document.getElementById('main')?.focus() }}>Skip to content</a>
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark"><Icon name="display" width="23" height="23" /></div>
        <div><div className="brand-title">Kindle Dashboard</div><div className="brand-caption">Your personal workspace</div></div>
        <button type="button" className="mobile-menu" aria-expanded={expanded} aria-controls="side-nav" aria-label="Toggle navigation" onClick={() => setExpanded(value => !value)}><Icon name="menu" /></button>
      </div>
      <div id="side-nav" className={'sidebar-content ' + (expanded ? 'is-open' : '')}>
        <nav aria-label="Administration" className="sidebar-nav">
          {groups.map(group => <div className="nav-group" key={group.title}>
            <p className="nav-heading">{group.title}</p>
            {group.items.map(key => <a key={key} href={'#/' + key} onClick={() => setExpanded(false)}
              aria-current={key === page ? 'page' : undefined} className={'nav-link ' + (key === page ? 'selected' : '')}>
              <Icon name={key} /><span>{pages[key]}</span>
            </a>)}
          </div>)}
        </nav>
        <div className="sidebar-account">{account}</div>
      </div>
    </aside>
    <div className="workspace-body">
      <header className="topbar"><span>Workspace <span className="mx-2 text-slate-300">/</span> <strong>{pages[page]}</strong></span><span className="private-label"><span className="private-dot"/>Local administration</span></header>
      <main id="main" tabIndex={-1} className="workspace-main">
        {children}
      </main>
      <footer className="workspace-footer">Kindle Dashboard <span>·</span> Self-hosted workspace</footer>
    </div>
  </div>
}
