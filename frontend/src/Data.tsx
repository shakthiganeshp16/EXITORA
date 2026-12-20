import { useState, useRef, useEffect } from 'react'
import { FileSpreadsheet, CloudUpload, Database } from 'lucide-react'
import { publicDemo, signIn } from './auth'
import { api, useLoad } from './api'
import type { Meta, ImportResult } from './types'
import { Panel, Button, Notice, Action, href, Stats, Pending, fmt } from './ui'
const schemas = {
  'metadata.csv': 'seed,reference_date,schema_version',
  'products.csv':
    'sku,asin,name,category,season,currency,acquisition_cost,volume_m3,listing_status,proposed_end',
  'cohorts.csv': 'cohort_id,sku,sale_date,units_sold,deadline,policy_id',
  'returns.csv': 'return_id,sku,cohort_id,quantity,requested,received,status,condition,disposition',
  'snapshots.csv': 'sku,snapshot_date,sellable,unsellable,stranded,reserved,total',
  'costs.csv':
    'sku,currency,storage,storage_period,removal,processing,resale_new,resale_used,resale_damaged,liquidation,closure,reactivation',
}
const limit = 2 * 1024 * 1024
export function validate(files: File[]) {
  if (files.length !== 6 || !Object.keys(schemas).every((name) => files.some((f) => f.name === name)))
    return 'Select all six CSV files with the exact names below.'
  if (files.some((f) => !f.size)) return 'Empty file. Include the required header in each file.'
  if (files.reduce((n, f) => n + f.size, 0) > limit) return 'Upload exceeds 2 MiB.'
  return ''
}
function Summary({ meta }: { meta: Meta }) {
  const result = useLoad(meta.dataset_id, (s) => api.summary(meta.dataset_id, s))
  if (!result.data) return <Pending {...result} />
  const m = result.data.metrics
  return (
    <Panel
      title="Active dataset"
      aside={<Action to={href('overview', meta.dataset_id)}>View portfolio</Action>}
    >
      <strong>{meta.dataset_id}</strong>
      <Stats
        rows={[
          ['Schema', meta.schema_version],
          ['Products', fmt(m.unique_skus)],
          ['Units sold', fmt(m.units_sold)],
          ['Pending units', fmt(m.awaiting_receipt)],
          ['Currency', m.currency],
        ]}
      />
    </Panel>
  )
}
export default function Data({ meta, onImport }: { meta?: Meta; onImport: (m: Meta) => void }) {
  const [files, setFiles] = useState<File[]>([])
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState<ImportResult>()
  const task = useRef<AbortController | null>(null)
  useEffect(() => () => task.current?.abort(), [])
  function select(next: File[]) {
    if (task.current) return
    setFiles(next)
    setError(validate(next))
    setResult(undefined)
  }
  async function load(demo: boolean) {
    if (task.current) return
    const controller = new AbortController()
    task.current = controller
    const signal = controller.signal
    setError('')
    setResult(undefined)
    setProgress(demo ? 'Preparing synthetic files…' : 'Reading CSV files…')
    try {
      const body = demo
        ? await api.files(signal)
        : Object.fromEntries(
            await Promise.all(
              files.map(async (f) => [
                f.name,
                new TextDecoder('utf-8', { fatal: true }).decode(await f.arrayBuffer()),
              ]),
            ),
          )
      signal.throwIfAborted()
      if (new TextEncoder().encode(JSON.stringify(body)).length > limit)
        throw Error('Encoded request exceeds 2 MiB.')
      setProgress('Uploading and validating six files…')
      const response = await api.importFiles(body, signal)
      if (!signal.aborted) {
        setResult(response)
        onImport(response.metadata)
      }
    } catch (e) {
      if (!signal.aborted)
        setError(e instanceof TypeError ? 'Use UTF-8 CSV files.' : (e as Error).message)
    } finally {
      task.current = null
      if (!signal.aborted) setProgress('')
    }
  }
  return (
    <>
      {result && result.metadata.dataset_id === meta?.dataset_id && (
        <div className="panel insight between" role="status">
          <div>
            <strong>
              {result.status === 'created' ? 'Import complete' : 'Already imported'} ·{' '}
              {result.metadata.dataset_id}
            </strong>
            <p>
              {Object.entries(result.counts)
                .map(([key, n]) => fmt(n) + ' ' + key)
                .join(' · ')}
            </p>
          </div>
          <Action to={href('overview', result.metadata.dataset_id)}>Open dashboard</Action>
        </div>
      )}
      <div className="split">
        {publicDemo ? (
          <Panel title="Synthetic demonstration">
            <p>Explore 50 seasonal products. Simulations are temporary and leave this dataset unchanged.</p>
            <Button variant="outline" onClick={signIn}>Sign in to import private CSVs</Button>
          </Panel>
        ) : (
        <Panel title="Import inventory">
          <div
            className="stack items-center text-center border-2 border-dashed border-slate-300 rounded-xl p-5 bg-slate-50"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              select([...e.dataTransfer.files])
            }}
          >
            <CloudUpload color="#047857" size={32} />
            <h3>Drop six CSV files here</h3>
            <p>UTF-8 · Schema 1.0 · Maximum 2 MiB including JSON</p>
            <label className="cursor-pointer rounded-lg border border-slate-300 bg-white p-3 focus-within:ring-2">
              Browse files
              <input
                className="sr-only"
                type="file"
                multiple
                accept=".csv"
                disabled={!!progress}
                onChange={(e) => select([...(e.target.files || [])])}
              />
            </label>
            {files.length > 0 && <small>{files.map((f) => f.name).join(' · ')}</small>}
          </div>
          <small>
            Use synthetic data only in local mode. The local API is shared and resets on restart. Reusing
            an ID with different contents is rejected.
          </small>
          {progress && (
            <div role="status">
              {progress}
              <progress className="w-full" />
            </div>
          )}
          {error && (
            <div role="alert">
              <Notice>{error}</Notice>
            </div>
          )}
          <div className="row">
            <Button disabled={!!progress || !!validate(files)} onClick={() => load(false)}>
              Validate & import
            </Button>
            <Button variant="outline" disabled={!!progress} onClick={() => load(true)}>
              <Database />
              Load synthetic demo
            </Button>
          </div>
        </Panel>
        )}
        {meta ? (
          <Summary meta={meta} />
        ) : (
          <Panel title="No active dataset">
            <p>
              Load the fictional winter season to explore 50 products, or choose a complete CSV bundle.
            </p>
          </Panel>
        )}
      </div>
      <Panel title="Required CSV schemas">
        <p>
          Use these exact headers in order. Match dataset IDs and synthetic flags across files. Dates use
          YYYY-MM-DD. Use true or false for synthetic.
        </p>
        <div className="columns">
          {Object.entries(schemas).map(([key, fields]) => (
            <details key={key} className="border border-slate-200 p-3 rounded-lg">
              <summary>
                <FileSpreadsheet size={16} className="inline mr-2" />
                {key}
              </summary>
              <code className="text-xs">dataset_id,synthetic,{fields}</code>
            </details>
          ))}
        </div>
      </Panel>
    </>
  )
}
