import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from './App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('checks the health endpoint and recovers after retry', async () => {
  const request = vi
    .fn()
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(Response.json({ status: 'ok' }))
  vi.stubGlobal('fetch', request)
  render(<App />)
  await screen.findByText('Unavailable')
  expect(request.mock.calls[0][0]).toMatch(/\/health$/)
  fireEvent.click(screen.getByRole('button'))
  await screen.findByText('Connected')
})

it('rejects an unexpected health payload', async () => {
  vi.stubGlobal('fetch', async () => Response.json({ status: 'error' }))
  render(<App />)
  await screen.findByText('Unavailable')
})
