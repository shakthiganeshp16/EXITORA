import type { ReactNode } from 'react'
import { useState } from 'react'
import { TriangleAlert, ChartNoAxesCombined, Database, ArrowRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { levels, type Level, type Meta, type Item } from './types'
export { Button }
export const fmt = (value?: string | number | null) =>
  value == null ? '—' : Number(value).toLocaleString('en-US', { maximumFractionDigits: 2 })
export const cash = (value: string | null | undefined, currency: string, maximumFractionDigits = 2) =>
  value == null
    ? '—'
    : new Intl.NumberFormat('en-US', { style: 'currency', currency, maximumFractionDigits }).format(
        Number(value),
      )
export const date = (value?: string | null, short = false) =>
  value
    ? new Date(value + 'T00:00:00Z').toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        year: short ? undefined : 'numeric',
        timeZone: 'UTC',
      })
    : '—'
export const words = (s: string) => s.replaceAll('_', ' ')
export function href(page: string, id?: string, sku?: string) {
  const q = new URLSearchParams()
  if (id) q.set('dataset', id)
  if (sku) q.set('sku', sku)
  return '#' + page + (q.size ? '?' + q : '')
}
export function Logo() {
  return (
    <a className="logo row" href="#home">
      <span>
        <ChartNoAxesCombined size={19} />
      </span>
      EXITORA
    </a>
  )
}
export function Action({
  to,
  children,
  outline = false,
}: {
  to: string
  children: ReactNode
  outline?: boolean
}) {
  return (
    <Button asChild variant={outline ? 'outline' : 'default'}>
      <a href={to}>
        {children}
        <ArrowRight />
      </a>
    </Button>
  )
}
export function Panel({
  title,
  children,
  aside,
}: {
  title?: string
  children: ReactNode
  aside?: ReactNode
}) {
  return (
    <section className="panel stack">
      {title && (
        <div className="between">
          <h2>{title}</h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  )
}
export function Kpis({ rows }: { rows: [string, ReactNode, ReactNode?][] }) {
  return (
    <div className="kpis">
      {rows.map(([label, value, note]) => (
        <div className="panel metric" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
          {note && <small>{note}</small>}
        </div>
      ))}
    </div>
  )
}
export function Table({ heads, children }: { heads: string[]; children: ReactNode }) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label={heads.join(', ')}>
      <table>
        <thead>
          <tr>
            {heads.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}
export function Stats({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl>
      {rows.map(([label, v]) => (
        <div className="between" key={label}>
          <dt>{label}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  )
}
export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="notice">
      <TriangleAlert size={17} />
      <div>{children}</div>
    </div>
  )
}
export function Pending({ error, retry }: { error?: string; retry: () => void }) {
  return error ? (
    <div className="panel stack" role="alert">
      <Notice>{error}</Notice>
      <div className="row">
        <Button onClick={retry}>Retry</Button>
        <a href="#data">Data Management</a>
      </div>
    </div>
  ) : (
    <div className="panel stack" role="status">
      Loading…
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  )
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="panel stack items-center text-center py-10">
      <Database size={27} color="#047857" />
      {children}
    </div>
  )
}
export function DatasetLabel({ meta }: { meta: Meta }) {
  return (
    <span className="badge">
      {meta.synthetic ? 'Synthetic demo' : 'Imported dataset'} · {date(meta.reference_date)}
    </span>
  )
}
export function Bands({ level, set }: { level: Level; set: (l: Level) => void }) {
  return (
    <div className="tabs">
      {levels.map((l) => (
        <button key={l} aria-pressed={level === l} onClick={() => set(l)}>
          {l}
        </button>
      ))}
    </div>
  )
}
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label>
      {label}
      {children}
    </label>
  )
}
export function Choice({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: string[]
  onChange: (s: string) => void
}) {
  return (
    <Field label={label}>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option value={o} key={o}>
            {words(o)}
          </option>
        ))}
      </select>
    </Field>
  )
}
export function risk({ metrics: m }: Item) {
  if (m.stranded) return 'Stranded'
  if (m.awaiting_receipt) return 'Pending'
  if (Object.keys(m.indicators).length) return 'Review'
  return 'No open signal'
}
export function Risk({ item }: { item: Item }) {
  const name = risk(item)
  return (
    <span className="badge" data-risk={name}>
      {name}
    </span>
  )
}
export type Context = { meta: Meta; items: Item[]; item: Item; path: string }
export function PageRows<T>({ rows, children }: { rows: T[]; children: (a: T[]) => ReactNode }) {
  const [page, set] = useState(0)
  const start = page * 10
  return rows.length ? (
    <>
      {children(rows.slice(start, start + 10))}
      {rows.length > 10 && (
        <div className="between">
          <small>
            {start + 1}–{Math.min(start + 10, rows.length)} of {rows.length}
          </small>
          <div className="row">
            <Button variant="outline" disabled={!page} onClick={() => set(page - 1)}>
              Previous
            </Button>
            <Button variant="outline" disabled={start + 10 >= rows.length} onClick={() => set(page + 1)}>
              Next
            </Button>
          </div>
        </div>
      )}
    </>
  ) : (
    <Empty>No matching products. Adjust your filters.</Empty>
  )
}
