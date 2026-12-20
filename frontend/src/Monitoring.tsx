import { useState } from 'react'
import Alerts from './Alerts'
import { Panel, Kpis, Table, Choice, PageRows, Risk, href, fmt, words, risk, type Context } from './ui'
export default function Monitoring({ items, meta }: Context) {
  const [signal, set] = useState('All signals')
  const groups = ['Stranded', 'Pending', 'Review']
  const rows = items
    .filter((i) => groups.includes(risk(i)) && (signal === 'All signals' || risk(i) === signal))
    .sort((a, b) => groups.indexOf(risk(a)) - groups.indexOf(risk(b)))
  return (
    <>
      <Alerts key={meta.dataset_id} id={meta.dataset_id} />
      <Kpis
        rows={groups.map((g) => [g, items.filter((i) => risk(i) === g).length, 'SKUs · primary signal'])}
      />
      <Panel
        title="Inventory signals"
        aside={
          <Choice
            label="Filter signals"
            options={['All signals', ...groups]}
            value={signal}
            onChange={set}
          />
        }
      >
        <p>
          Each product appears once, prioritized by stranded stock, then pending returns, then data
          limitations.
        </p>
        <PageRows rows={rows} key={signal}>
          {(page) => (
            <Table heads={['Product', 'Signal', 'Stranded', 'Pending', 'Data limitations', 'Inspect']}>
              {page.map((i) => (
                <tr key={i.product.sku}>
                  <td>
                    <a href={href('inventory', meta.dataset_id, i.product.sku)}>{i.product.name}</a>
                    <br />
                    <small>{i.product.sku}</small>
                  </td>
                  <td>
                    <Risk item={i} />
                  </td>
                  <td>{fmt(i.metrics.stranded)}</td>
                  <td>{fmt(i.metrics.awaiting_receipt)}</td>
                  <td>{Object.keys(i.metrics.indicators).map(words).join(', ') || '—'}</td>
                  <td>
                    <a href={href('returns', meta.dataset_id, i.product.sku)}>Analyze →</a>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </PageRows>
      </Panel>
    </>
  )
}
