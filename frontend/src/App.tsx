import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'

const api = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export default function App() {
  const [attempt, setAttempt] = useState(0)
  const [status, setStatus] = useState<'Checking' | 'Connected' | 'Unavailable'>('Checking')

  useEffect(() => {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 6000)
    let active = true
    async function check() {
      try {
        const response = await fetch(api + '/health', {
          signal: controller.signal, cache: 'no-store',
        })
        const healthy = response.ok && (await response.json()).status === 'ok'
        if (active) setStatus(healthy ? 'Connected' : 'Unavailable')
      } catch {
        if (active) setStatus('Unavailable')
      } finally {
        clearTimeout(timeout)
      }
    }
    void check()
    return () => {
      active = false
      clearTimeout(timeout)
      controller.abort()
    }
  }, [attempt])

  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col px-6 sm:px-12">
      <header className="flex items-center gap-3 border-b border-border py-6 text-lg font-bold tracking-[.14em]">
        <img src="/mark.svg" alt="" width="36" height="36" /> EXITORA
      </header>
      <main className="my-auto grid items-center gap-12 py-16 lg:grid-cols-[1.35fr_1fr]">
        <section>
          <p className="mb-5 text-sm font-medium text-muted-foreground">
            Predictive Seasonal Inventory Exit Intelligence
          </p>
          <h1 className="text-[clamp(2.2rem,5vw,4rem)] leading-[1.08] font-semibold tracking-[-.055em]">
            End the season.<br /><span className="text-ring">Preserve the value.</span>
          </h1>
        </section>
        <section className="rounded-2xl border border-border bg-white p-6 shadow-xs sm:p-8">
          <h2 className="text-xl font-semibold tracking-tight">API connection</h2>
          <div role="status" className="my-6 flex items-center gap-3 border-y border-border py-5">
            <span className={'size-2.5 rounded-full ' + (status === 'Connected'
              ? 'bg-emerald-600' : status === 'Checking' ? 'bg-slate-400' : 'bg-amber-600')} />
            {status}
          </div>
          {status === 'Unavailable' && <p className="mb-5 text-sm text-muted-foreground">
            Check that the API is running and the configured address is correct.
          </p>}
          <Button disabled={status === 'Checking'} onClick={() => {
            setStatus('Checking')
            setAttempt(value => value + 1)
          }}>Check again</Button>
        </section>
      </main>
      <footer className="border-t border-border py-6 text-sm text-muted-foreground">AWS Winter Hacks 2026</footer>
    </div>
  )
}
