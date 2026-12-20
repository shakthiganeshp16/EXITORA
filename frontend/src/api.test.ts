import { it, expect, afterEach, vi } from 'vitest'
import { api, createClient, invalid } from './api'
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
it.each([401, 403])('rejects unauthorized datasets %s', async (status) => {
  vi.stubGlobal('fetch', async () => new Response('', { status }))
  await expect(api.datasets(new AbortController().signal)).rejects.toThrow('Access denied')
})
it('rejects malformed datasets', async () => {
  vi.stubGlobal('fetch', async () => Response.json([{}]))
  await expect(api.datasets(new AbortController().signal)).rejects.toThrow(invalid)
})
it('preserves validation location', async () => {
  vi.stubGlobal('fetch', async () =>
    Response.json(
      { detail: { file: 'costs.csv', row: 2, field: 'sku', message: 'invalid' } },
      { status: 422 },
    ),
  )
  await expect(api.importFiles({}, new AbortController().signal)).rejects.toThrow(
    'costs.csv · Row 2 · sku · invalid',
  )
})
it('bounds network waits', async () => {
  vi.useFakeTimers()
  vi.stubGlobal(
    'fetch',
    (_: string, { signal }: RequestInit) =>
      new Promise((_, reject) => signal?.addEventListener('abort', () => reject(Error()))),
  )
  const result = expect(api.datasets(new AbortController().signal)).rejects.toThrow('timed out')
  await vi.advanceTimersByTimeAsync(30000)
  await result
})

it('keeps demo requests anonymous and caches only synthetic reads', async () => {
  const token = vi.fn(async () => 'unused')
  const client = createClient(token, () => true)
  const fetcher = vi.fn(async (_url: string, _request: RequestInit) => Response.json([]))
  vi.stubGlobal('fetch', fetcher)
  const signal = new AbortController().signal
  await client.datasets(signal)
  await client.datasets(signal)
  expect(fetcher).toHaveBeenCalledTimes(1)
  const [url, options] = fetcher.mock.calls[0]
  expect(url).toMatch(/\/demo\/datasets$/)
  expect(new Headers(options.headers).has('Authorization')).toBe(false)
  expect(token).not.toHaveBeenCalled()
})
