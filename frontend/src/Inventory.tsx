import { useState } from 'react'
import {
  Action,
  Choice,
  Field,
  PageRows,
  Panel,
  Stats,
  Table,
  Risk,
  href,
  cash,
  date,
  fmt,
  words,
  risk,
  type Context,
} from './ui'
export default function Inventory({ items, item, meta }: Context) {
  const [q, search] = useState('')
  const [category, choose] = useState('All categories')
  const [signal, filter] = useState('All signals')
  const [sort, order] = useState('SKU')
  const filtered = items.filter(
    (i) =>
      (i.product.name + ' ' + i.product.sku).toLowerCase().includes(q.trim().toLowerCase()) &&
      (signal === 'All signals' || risk(i) === signal) &&
      (category === 'All categories' || i.product.category === category),
  )
  const field =
    sort === 'Most pending' ? 'awaiting_receipt' : sort === 'Most stranded' ? 'stranded' : 'sellable'
  filtered.sort((a, b) =>
    sort === 'SKU'
      ? a.product.sku.localeCompare(b.product.sku)
      : sort === 'Name'
        ? a.product.name.localeCompare(b.product.name)
        : (b.metrics[field] ?? -1) - (a.metrics[field] ?? -1),
  )
  const id = meta.dataset_id,
    { product: p, metrics: m, costs: c } = item
  const money = (n?: string | null) => cash(n, m.currency, 6)
  return (
    <>
      <Panel
        title="Product inventory"
        aside={
          <small>
            {filtered.length} of {items.length} SKUs
          </small>
        }
      >
        <div className="thirds">
          <Field label="Search">
            <input
              type="search"
              value={q}
              placeholder="Product or SKU"
              onChange={(e) => search(e.target.value)}
            />
          </Field>
          <Choice
            label="Category"
            value={category}
            options={['All categories', ...new Set(items.map((i) => i.product.category))]}
            onChange={choose}
          />
          <Choice
            label="Risk signal"
            value={signal}
            options={['All signals', ...new Set(items.map(risk))]}
            onChange={filter}
          />
          <Choice
            label="Sort by"
            value={sort}
            options={['SKU', 'Name', 'Most sellable', 'Most pending', 'Most stranded']}
            onChange={order}
          />
        </div>
        <PageRows rows={filtered} key={JSON.stringify([q, category, signal, sort])}>
          {(rows) => (
            <Table
              heads={[
                'Product',
                'Signal',
                'Sellable',
                'Unsellable',
                'Reserved',
                'Stranded',
                'Pending',
                'Listing',
                'Analysis',
              ]}
            >
              {rows.map((i) => (
                <tr className={i === item ? 'bg-emerald-50' : ''} key={i.product.sku}>
                  <td>
                    <a href={href('inventory', id, i.product.sku)}>{i.product.name}</a>
                    <br />
                    <small>{i.product.sku}</small>
                  </td>
                  <td>
                    <Risk item={i} />
                  </td>
                  {(['sellable', 'unsellable', 'reserved', 'stranded', 'awaiting_receipt'] as const).map(
                    (k) => (
                      <td key={k}>{fmt(i.metrics[k])}</td>
                    ),
                  )}
                  <td>{i.product.listing_status}</td>
                  <td>
                    <a href={href('returns', id, i.product.sku)}>Forecast →</a>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </PageRows>
        <small>
          Select a product name to inspect its details below. Quantities are units. A dash indicates
          unavailable data.
        </small>
      </Panel>
      <div id="detail" tabIndex={-1}>
        <Panel title={p.name + ' · ' + p.sku} aside={<Risk item={item} />}>
          <p>
            {words(p.category)} · {p.season} · {p.listing_status} · Planned end {date(p.proposed_end)}
          </p>
          <div className="columns">
            <div>
              <h3>Inventory breakdown</h3>
              <Stats
                rows={[
                  ['Sellable', fmt(m.sellable)],
                  ['Unsellable', fmt(m.unsellable)],
                  ['Reserved', fmt(m.reserved)],
                  ['Stranded', fmt(m.stranded)],
                  ['Pending returns', fmt(m.awaiting_receipt)],
                ]}
              />
            </div>
            <div>
              <h3>Financial breakdown · {m.currency}</h3>
              <Stats
                rows={[
                  ['Acquisition / unit', money(p.acquisition_cost)],
                  ['Storage / unit / ' + (c?.storage_period || 'period'), money(c?.storage)],
                  ['Processing / unit', money(c?.processing)],
                  ['Liquidation / unit', money(c?.liquidation)],
                  ['Stranded acquisition value', cash(m.stranded_acquisition_value, m.currency)],
                ]}
              />
            </div>
          </div>
          <div className="row">
            <Action to={href('optimizer', id, p.sku)}>Optimize exit</Action>
            <Action to={href('returns', id, p.sku)} outline>
              Return forecast
            </Action>
          </div>
        </Panel>
      </div>
    </>
  )
}
