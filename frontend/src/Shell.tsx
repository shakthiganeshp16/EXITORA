import { hosted, publicDemo, signIn, signOut } from './auth'
import { useState, type ReactNode } from 'react'
import {
  LayoutDashboard,
  Package,
  Undo2,
  CalendarCheck,
  SlidersHorizontal,
  BellRing,
  Database,
  Menu,
  X,
  ChevronRight,
} from 'lucide-react'
import { Button, DatasetLabel, Logo, href } from './ui'
import type { Meta } from './types'
export const pages = {
  overview: [
    'Portfolio Overview',
    LayoutDashboard,
    'Review seasonal exposure and compare closure strategies.',
  ],
  inventory: ['Inventory Management', Package, 'Inspect stock positions and pending returns.'],
  returns: ['Return Intelligence', Undo2, 'Separate new requests from physical arrivals.'],
  optimizer: ['Exit Optimizer', CalendarCheck, 'Compare closure dates over the next 90 days.'],
  simulator: ['What-if Simulator', SlidersHorizontal, 'Test assumptions without changing your dataset.'],
  monitoring: ['Monitoring Center', BellRing, 'Review signals from the current inventory snapshot.'],
  data: ['Data Management', Database, 'Manage datasets and validate CSV imports.'],
} as const
export type Page = keyof typeof pages
export function Shell({
  page,
  meta,
  list,
  sku,
  children,
}: {
  page: Page
  meta?: Meta
  list: Meta[]
  sku?: string
  children: ReactNode
}) {
  const [open, set] = useState(false)
  const [title, , subtitle] = pages[page]
  return (
    <div className="workspace">
      <aside className={'side ' + (open ? 'open' : '')} id="sidebar">
        <Logo />
        <nav aria-label="Workspace">
          {Object.entries(pages).map(([key, [name, Icon]]) => (
            <div key={key}>
              {key === 'overview' ? <p>Workspace</p> : key === 'monitoring' ? <p>Operations</p> : null}
              <a
                className="row"
                aria-current={page === key ? 'page' : undefined}
                href={href(key, meta?.dataset_id, sku)}
                onClick={() => set(false)}
              >
                <Icon size={18} />
                {name}
              </a>
            </div>
          ))}
          {hosted && (
            <Button variant="outline" className="mt-3" onClick={publicDemo ? signIn : signOut}>
              {publicDemo ? 'Seller sign in' : 'Sign out'}
            </Button>
          )}
        </nav>
      </aside>
      <div>
        <header className="top between">
          <Button
            variant="ghost"
            className="mobile"
            aria-label="Toggle navigation"
            aria-expanded={open}
            aria-controls="sidebar"
            onClick={() => {
              set(!open)
              window.scrollTo(0, 0)
            }}
          >
            {open ? <X /> : <Menu />} Menu
          </Button>
          <div className="row breadcrumb">
            Workspace <ChevronRight size={14} />
            <strong>{title}</strong>
          </div>
          {meta && (
            <select
              aria-label="Active dataset"
              value={meta.dataset_id}
              onChange={(e) => (location.hash = href(page, e.target.value))}
            >
              {list.map((m) => (
                <option key={m.dataset_id}>{m.dataset_id}</option>
              ))}
            </select>
          )}
        </header>
        <main className="stack">
          <div className="between">
            <div>
              <h1>{title}</h1>
              <p className="mt-1">{subtitle}</p>
            </div>
            {meta && <DatasetLabel meta={meta} />}
          </div>
          {children}
        </main>
      </div>
    </div>
  )
}
