import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, fireEvent } from '@testing-library/react'
import { validate } from './Data'
import Inventory from './Inventory'
import { risk, type Context } from './ui'
import { api } from './api'
import App from './App'
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  history.replaceState({}, '', '/')
})
it('rejects missing and duplicate files', () => {
  expect(validate([])).toMatch(/six/)
  expect(validate(Array(6).fill(new File(['a'], 'metadata.csv')))).toMatch(/six/)
})
it('filters inventory without modifying the input', () => {
  const ctx = {
    meta: { dataset_id: 'demo' },
    items: ['A', 'B'].map((sku, i) => ({
      product: { sku, name: sku, category: 'winter' },
      metrics: { currency: 'USD', stranded: i, awaiting_receipt: 1, indicators: {} },
    })),
  } as unknown as Context
  ctx.item = ctx.items[0]
  expect(ctx.items.map(risk)).toEqual(['Pending', 'Stranded'])
  render(<Inventory {...ctx} />)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'b' } })
  expect(screen.getByText('1 of 2 SKUs')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Risk signal'), { target: { value: 'Pending' } })
  expect(screen.getByText(/No matching/)).toBeTruthy()
  expect(ctx.items).toHaveLength(2)
})
it('renders loading, authorization failure and empty recovery', async () => {
  history.replaceState({}, '', '/#overview')
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  vi.spyOn(api, 'datasets').mockRejectedValueOnce(Error('Access denied')).mockResolvedValueOnce([])
  render(<App />)
  expect(screen.getByRole('status')).toBeTruthy()
  await screen.findByText('Access denied')
  fireEvent.click(screen.getByText('Retry'))
  await screen.findByText('Start with a dataset')
})
