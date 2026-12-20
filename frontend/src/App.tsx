const Optimizer = lazy(() => import('./Optimizer'))
const Simulator = lazy(() => import('./Simulator'))
import Inventory from './Inventory'
const Returns = lazy(() => import('./Returns'))
import Monitoring from './Monitoring'
import { lazy, Suspense, useState, useEffect, Component, type ReactNode } from 'react'
import { api, useLoad, invalid, productPath } from './api'
import { Shell, pages, type Page } from './Shell'
import { Action, Empty, Pending, href, type Context } from './ui'
import type { Meta } from './types'
import Landing from './Landing'
import Data from './Data'
const Overview = lazy(() => import('./Overview'))

class Boundary extends Component<{ children: ReactNode }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? (
      <Pending error={invalid} retry={() => location.reload()} />
    ) : (
      this.props.children
    )
  }
}
function View({ page, ctx }: { page: Page; ctx: Context }) {
  if (page === 'inventory') return <Inventory {...ctx} />
  if (page === 'returns') return <Returns {...ctx} />
  if (page === 'monitoring') return <Monitoring {...ctx} />
  if (page === 'optimizer') return <Optimizer {...ctx} />
  if (page === 'simulator') return <Simulator {...ctx} />
  return <Overview {...ctx} />
}
function Insights({ page, meta, sku }: { page: Page; meta: Meta; sku: string }) {
  const id = meta.dataset_id
  const result = useLoad(id, (s) => api.inventory(id, s))
  if (!result.data) return <Pending {...result} />
  const items = result.data
  const item = sku ? items.find((i) => i.product.sku === sku) : items[0]
  if (!item)
    return (
      <Empty>
        SKU unavailable.<Action to={href('inventory', id)}>View inventory</Action>
      </Empty>
    )
  const path = productPath(id, item.product.sku)
  return (
    <>
      {['returns', 'optimizer', 'simulator'].includes(page) && (
        <div className="between">
          <label>
            Product
            <select
              value={item.product.sku}
              onChange={(e) => (location.hash = href(page, id, e.target.value))}
            >
              {items.map(({ product: p }) => (
                <option value={p.sku} key={p.sku}>
                  {p.sku} · {p.name}
                </option>
              ))}
            </select>
          </label>
          <small>
            {item.product.season} · {item.metrics.currency} · 90 days
          </small>
        </div>
      )}
      <Suspense
        fallback={
          <div className="skeleton" role="status">
            Loading analysis…
          </div>
        }
      >
        <View
          key={page + (['inventory', 'overview', 'monitoring'].includes(page) ? id : path)}
          page={page}
          ctx={{ meta, items, item, path }}
        />
      </Suspense>
    </>
  )
}
function Workspace({ page, query }: { page: Page; query: URLSearchParams }) {
  const list = useLoad('datasets', api.datasets)
  const [added, set] = useState<Meta[]>([])
  const all = [
    ...added,
    ...(list.data || []).filter((m) => !added.some((a) => a.dataset_id === m.dataset_id)),
  ]
  const id = query.get('dataset')
  const meta = id ? all.find((m) => m.dataset_id === id) : all[0]
  const sku = query.get('sku') || ''
  function imported(m: Meta) {
    set((prev) => [m, ...prev.filter((a) => a.dataset_id !== m.dataset_id)])
    location.hash = href('data', m.dataset_id)
  }
  return (
    <Shell page={page} list={all} meta={meta} sku={sku}>
      {!list.data ? (
        <Pending {...list} />
      ) : page === 'data' ? (
        <Data meta={meta} onImport={imported} />
      ) : !meta ? (
        <Empty>
          <h2>{id ? 'Dataset unavailable' : 'Start with a dataset'}</h2>
          <p>Load the synthetic demo or import six CSV files to explore the workspace.</p>
          <Action to="#data">Data Management</Action>
        </Empty>
      ) : (
        <Insights meta={meta} page={page} sku={sku} />
      )}
    </Shell>
  )
}
export default function App() {
  const [hash, set] = useState(location.hash)
  useEffect(() => {
    function changed() {
      set(location.hash)
    }
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])
  const [key, query] = hash.slice(1).split('?')
  const page = Object.hasOwn(pages, key) ? (key as Page) : null
  useEffect(() => {
    document.title = 'EXITORA | ' + (page ? pages[page][0] : 'Seasonal inventory exit intelligence')
    if (
      page === 'inventory' &&
      new URLSearchParams(query).has('sku') &&
      document.getElementById('detail')
    )
      document.getElementById('detail')?.focus()
    else if (page || key === 'home') window.scrollTo(0, 0)
    else document.getElementById(key)?.scrollIntoView()
  }, [hash])
  return (
    <Boundary key={page ? 'app' : 'landing'}>
      {page ? <Workspace page={page} query={new URLSearchParams(query)} /> : <Landing />}
    </Boundary>
  )
}
