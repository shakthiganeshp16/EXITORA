import { accessToken, hosted, publicDemo } from './auth'
import { useEffect, useState } from 'react'
import type {
  Meta,
  Metrics,
  Portfolio,
  Item,
  Preview,
  Forecast,
  Decision,
  Simulation,
  Inputs,
  Point,
  ImportResult,
  MonitorHistory,
} from './types'

const base = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const root = '/api/v1/datasets'
export const invalid = 'Unexpected API response. Check the API version and retry.'
const enc = encodeURIComponent
export const productPath = (id: string, sku: string) => '/' + enc(id) + '/products/' + enc(sku)

function errorMessage(status: number, body: unknown) {
  if (status === 401 || status === 403)
    return 'Access denied. Sign in with an authorized seller account and retry.'
  if (status >= 500) return 'Service unavailable. Please retry.'
  const detail = (body as { detail?: { file?: string; row?: number; field?: string; message?: string } })
    ?.detail
  if (detail?.message)
    return [detail.file, detail.row && 'Row ' + detail.row, detail.field, detail.message]
      .filter(Boolean)
      .join(' · ')
  return 'Request failed (' + status + '). Check your inputs.'
}

export function createClient(accessToken?: () => Promise<string>, demo = () => false) {
  const samples = new Map<string, unknown>()
  async function request<T>(
    path: string,
    signal: AbortSignal,
    check: (v: T) => unknown,
    payload?: unknown,
  ): Promise<T> {
    const isDemo = demo() && path !== '/health'
    if (isDemo && !payload && samples.has(path)) return samples.get(path) as T
    const controller = new AbortController()
    const cancel = () => controller.abort()
    signal.addEventListener('abort', cancel, { once: true })
    const timer = setTimeout(cancel, path === '/health' ? 6000 : 30000)
    try {
      const headers = new Headers()
      if (payload) headers.set('Content-Type', 'application/json')
      if (accessToken && !isDemo && path !== '/health') {
        if (!base.startsWith('https://')) throw Error('Authentication requires HTTPS.')
        headers.set('Authorization', 'Bearer ' + (await accessToken()))
      }
      signal.throwIfAborted()
      const prefix = isDemo ? '/demo/datasets' : root
      const res = await fetch(base + (path === '/health' ? '' : prefix) + path, {
        headers,
        signal: controller.signal,
        cache: 'no-store',
        redirect: 'error',
        method: payload ? 'POST' : 'GET',
        body: JSON.stringify(payload),
      }).catch(() => {
        throw Error('Cannot reach the API. Check your connection and retry.')
      })
      const value = await res.json().catch(() => null)
      if (!res.ok) throw Error(errorMessage(res.status, value))
      try {
        if (value && check(value)) {
          if (isDemo && !payload) samples.set(path, value)
          return value
        }
      } catch {
        /* invalid response */
      }
      throw Error(invalid)
    } catch (error) {
      if (controller.signal.aborted) throw Error('Request timed out. Retry when connected.')
      throw error
    } finally {
      clearTimeout(timer)
      signal.removeEventListener('abort', cancel)
    }
  }
  const meta = (m: Meta) =>
    typeof m.dataset_id === 'string' && typeof m.synthetic === 'boolean' && !!m.reference_date
  return {
    monitor: (id: string, s: AbortSignal, refresh = false) =>
      request<MonitorHistory>(
        '/' + enc(id) + '/monitor',
        s,
        (v) =>
          typeof v.scheduled === 'boolean' &&
          Array.isArray(v.reports) &&
          v.reports.every(
            (r) => r.dataset_id === id && Array.isArray(r.signals) && Array.isArray(r.alerts),
          ),
        refresh ? {} : undefined,
      ),
    health: (s: AbortSignal) => request<{ status: string }>('/health', s, (v) => v.status === 'ok'),
    datasets: (s: AbortSignal) => request<Meta[]>('', s, (v) => Array.isArray(v) && v.every(meta)),
    preview: (s: AbortSignal) =>
      request<Preview>('/demo/preview', s, (v) => v.decision.sku && v.curve.length),
    files: (s: AbortSignal) =>
      request<Record<string, string>>(
        '/demo/files',
        s,
        (v) => Object.keys(v).length === 6 && Object.values(v).every((t) => typeof t === 'string'),
      ),
    importFiles: (files: Record<string, string>, s: AbortSignal) =>
      request<ImportResult>(
        '/import',
        s,
        (v) => meta(v.metadata) && v.counts && ['created', 'unchanged'].includes(v.status),
        files,
      ),
    summary: (id: string, s: AbortSignal) =>
      request<{ metadata: Meta; metrics: Metrics }>(
        '/' + enc(id) + '/summary',
        s,
        (v) => v.metadata.dataset_id === id && v.metrics.currency,
      ),
    inventory: (id: string, s: AbortSignal) =>
      request<Item[]>(
        '/' + enc(id) + '/inventory',
        s,
        (v) => Array.isArray(v) && v.every((r) => r.product.sku && r.metrics.currency),
      ),
    portfolio: (id: string, s: AbortSignal) =>
      request<Portfolio>(
        '/' + enc(id) + '/dashboard',
        s,
        (v) =>
          v.metadata.dataset_id === id &&
          v.inventory.currency &&
          v.forecast.scenarios.base &&
          Array.isArray(v.optimization.listings),
      ),
    forecast: (path: string, s: AbortSignal) =>
      request<Forecast>(path + '/forecast', s, (v) => v.scenarios.base && v.dates.length && v.cohorts),
    decision: (path: string, s: AbortSignal) =>
      request<Decision>(
        path + '/optimization',
        s,
        (v) => v.sku && v.currency && v.warnings && v.explanation,
      ),
    curve: (path: string, s: AbortSignal) =>
      request<Point[]>(
        path + '/curve',
        s,
        (v) => Array.isArray(v) && v.every((p) => p.day && Number.isFinite(Number(p.net))),
      ),
    simulate: (path: string, input: Inputs, s: AbortSignal) =>
      request<Simulation>(path + '/simulate', s, (v) => v.sku && v.impacts && v.explanation, input),
  }
}
export const api = createClient(hosted ? accessToken : undefined, () => publicDemo)

export function useLoad<T>(key: string, load: (signal: AbortSignal) => Promise<T>) {
  const [attempt, set] = useState(0)
  const [result, update] = useState<{ key: string; data?: T; error?: string }>()
  const version = JSON.stringify([key, attempt])
  useEffect(() => {
    const task = new AbortController()
    load(task.signal).then(
      (data) => {
        if (!task.signal.aborted) update({ key: version, data })
      },
      (e) => {
        if (!task.signal.aborted) update({ key: version, error: e.message })
      },
    )
    return () => task.abort()
  }, [version])
  return {
    data: result?.key === version ? result.data : undefined,
    error: result?.key === version ? result.error : undefined,
    retry: () => set((n) => n + 1),
  }
}
