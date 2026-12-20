import { it, afterEach, expect, vi } from 'vitest'
import { cleanup, render, screen, fireEvent } from '@testing-library/react'
import Alerts from './Alerts'
import { api } from './api'
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})
it('keeps recorded history when a refresh fails', async () => {
  const stub = vi
    .spyOn(api, 'monitor')
    .mockResolvedValueOnce({
      reports: [
        {
          dataset_id: 'demo',
          reference_date: '2027-01-05',
          baseline: null,
          baseline_date: null,
          synthetic: true,
          created: '2027-01-05T00:00:00Z',
          alerts: [],
          signals: [],
        },
      ],
      scheduled: false,
      refreshed: null,
    })
    .mockRejectedValueOnce(Error('Offline'))
  render(<Alerts id="demo" />)
  fireEvent.click(await screen.findByText('Refresh risk'))
  expect(await screen.findByText('Offline')).toBeTruthy()
  expect(screen.getByText(/Initial observations/)).toBeTruthy()
  expect(stub).toHaveBeenLastCalledWith('demo', expect.any(AbortSignal), true)
})
it('labels the schedule only when configured', async () => {
  vi.spyOn(api, 'monitor').mockResolvedValue({ scheduled: true, refreshed: null, reports: [] })
  render(<Alerts id="demo" />)
  expect(await screen.findByText('Daily schedule configured')).toBeTruthy()
  expect(screen.getByText(/No checks/)).toBeTruthy()
})
