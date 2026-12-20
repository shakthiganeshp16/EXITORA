import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, useLoad } from './api'
import { levels, type Level, type Simulation, type Decision } from './types'
import { Costs, Strategies } from './Optimizer'
import { Bars } from './Charts'
import {
  Bands,
  Field,
  Panel,
  Table,
  Button,
  Pending,
  Kpis,
  Notice,
  Stats,
  fmt,
  date,
  cash,
  words,
  type Context,
} from './ui'
export default function Simulator(ctx: Context) {
  const result = useLoad(ctx.path, (s) => api.decision(ctx.path, s))
  return result.data ? <Form ctx={ctx} d={result.data} /> : <Pending {...result} />
}
function Form({ ctx: { item, path }, d }: { ctx: Context; d: Decision }) {
  const [level, set] = useState<Level>('base')
  const [result, show] = useState<Simulation>()
  const [busy, loading] = useState(false)
  const [error, fail] = useState('')
  const job = useRef<AbortController | null>(null)
  useEffect(() => () => job.current?.abort(), [])
  const c = d.currency,
    b = d.comparisons?.base
  if (!b || !d.recommended_date) return <Notice>{d.explanation}</Notice>
  function clear() {
    job.current?.abort()
    job.current = null
    show(undefined)
    loading(false)
    fail('')
    set('base')
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (job.current) return
    const form = new FormData(e.currentTarget)
    const get = (key: string) => String(form.get(key) ?? '')
    const controller = new AbortController()
    job.current = controller
    loading(true)
    fail('')
    try {
      const value = await api.simulate(
        path,
        {
          exit_date: get('date'),
          changes: {
            exposure_multiplier: Number(get('exposure')),
            extra_holding: get('holding') || undefined,
            recovery_rate: get('retention'),
            liquidation: get('liquidation') || undefined,
          },
        },
        controller.signal,
      )
      if (!controller.signal.aborted) show(value)
    } catch (err) {
      if (!controller.signal.aborted) fail((err as Error).message)
    } finally {
      if (job.current === controller) {
        job.current = null
        loading(false)
      }
    }
  }
  const v = result?.scenarios?.[level]
  return (
    <>
      <div className="columns">
        <Panel title="Model parameters">
          <form className="stack" onSubmit={submit} onReset={clear} onChange={clear}>
            <Field label="Selected exit date">
              <input
                type="date"
                name="date"
                min={d.reference_date}
                max={b.delayed.exit_date}
                defaultValue={d.recommended_date}
                required
              />
            </Field>
            <div className="columns">
              <Field label="New request multiplier (0–10)">
                <input
                  type="number"
                  name="exposure"
                  min="0"
                  max="10"
                  step="0.000001"
                  defaultValue="1"
                  required
                />
              </Field>
              <Field label="Recovery retention (0–1)">
                <input
                  type="number"
                  name="retention"
                  min="0"
                  max="1"
                  step="0.000001"
                  defaultValue="1"
                  required
                />
              </Field>
              <Field label={'Extra holding / unit / day · ' + c}>
                <input
                  name="holding"
                  type="number"
                  min="0"
                  max="999999999999"
                  step="0.000001"
                  placeholder="No surcharge"
                />
              </Field>
              <Field label={'Liquidation / unit · ' + c}>
                <input
                  name="liquidation"
                  type="number"
                  min="0"
                  max="999999999999"
                  step="0.000001"
                  placeholder={item.costs?.liquidation}
                />
              </Field>
            </div>
            <small>
              Blank fields keep the baseline. The multiplier affects new requests only. Pending receipts
              stay fixed. Retention scales resale proceeds.
            </small>
            <div className="row">
              <Button disabled={busy}>{busy ? 'Calculating…' : 'Run simulation'}</Button>
              <Button type="reset" variant="outline">
                Reset
              </Button>
            </div>
            {error && (
              <div role="alert">
                <Notice>{error}</Notice>
              </div>
            )}
          </form>
        </Panel>
        <Panel title="Baseline vs. simulation" aside={v && <Bands level={level} set={set} />}>
          {v ? (
            <>
              <Bars
                currency={c}
                rows={[
                  ['Baseline', v.baseline.net_recovery],
                  ['Optimal', v.recommended.breakdown.net_recovery],
                  ['Selected', v.selected.breakdown.net_recovery],
                ]}
              />
              <p>{result?.explanation}</p>
            </>
          ) : (
            <>
              <Stats
                rows={[
                  ['Baseline exit', date(d.recommended_date)],
                  ['Net recovery', cash(b.recommended.net_recovery, c)],
                  ['Holding cost', cash(b.recommended.holding_cost, c)],
                  ['Late units', fmt(b.recommended.late_units)],
                ]}
              />
              <p>
                {result?.explanation ||
                  'Run a simulation to compare your date with the original and adjusted recommendations.'}
              </p>
            </>
          )}
        </Panel>
      </div>
      {v && result?.scenarios && (
        <>
          <Kpis
            rows={[
              ['Adjusted exit', date(result.recommended_date)],
              ['Selected net', cash(v.selected.breakdown.net_recovery, c)],
              ['Net change', cash(v.selected.net_change, c)],
              ['Expense change', cash(v.selected.expense_change, c)],
            ]}
          />
          <Panel title="Low, base & high outcomes">
            <p>
              Estimated net recovery · {c} · Changes relative to the original recommendation in each
              scenario.
            </p>
            <Table heads={['Scenario', 'Baseline', 'Adjusted optimum', 'Selected', 'Selected change']}>
              {levels.map((l) => {
                const r = result.scenarios![l]
                return (
                  <tr key={l}>
                    <td>{l}</td>
                    <td>{cash(r.baseline.net_recovery, c)}</td>
                    <td>{cash(r.recommended.breakdown.net_recovery, c)}</td>
                    <td>{cash(r.selected.breakdown.net_recovery, c)}</td>
                    <td>{cash(r.selected.net_change, c)}</td>
                  </tr>
                )
              })}
            </Table>
          </Panel>
          <Strategies
            currency={c}
            rows={[
              ['Baseline', v.baseline],
              ['Immediate', v.immediate.breakdown],
              ['Adjusted', v.recommended.breakdown],
              ['Selected', v.selected.breakdown],
            ]}
          />
          <Costs currency={c} row={v.selected.breakdown} />
          {result.impacts.length > 0 && (
            <Panel title="Individual effects · base scenario">
              {result.impacts.map((i) => (
                <p key={i.input}>
                  <strong>
                    {words(i.input)} · {i.shift_days} days · {cash(i.net_change, c)}
                  </strong>{' '}
                  — {i.reason}
                </p>
              ))}
            </Panel>
          )}
          {result.warnings.length > 0 && <Notice>{result.warnings.join(' ')}</Notice>}
        </>
      )}
    </>
  )
}
