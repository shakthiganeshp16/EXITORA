import { hosted, publicDemo, signIn, signOut } from './auth'
import {
  ArrowRight,
  ChartSpline,
  CalendarCheck,
  Coins,
  Boxes,
  Undo2,
  Clock3,
  PlayCircle,
} from 'lucide-react'
import { api, useLoad } from './api'
import { Action, Button, cash, date, Logo, Panel } from './ui'
import { lazy, Suspense } from 'react'
const Recovery = lazy(() => import('./Charts').then((m) => ({ default: m.Recovery })))
import './landing.css'

function Preview() {
  const { data, error } = useLoad('demo', api.preview)
  const d = data?.decision,
    c = d?.comparisons?.base
  return (
    <div className="preview stack">
      <div className="between border-b border-slate-200 pb-3">
        <small className="font-mono">● ● ●　 Exit Optimizer {d && ' / ' + d.sku}</small>
        <span className="badge">Synthetic preview</span>
      </div>
      {data && d && c ? (
        <>
          <div className="previewStats">
            {[
              ['Recommended exit', date(d.recommended_date)],
              ['Net recovery', cash(c.recommended.net_recovery, d.currency)],
              ['Gain vs. immediate', cash(c.gain_vs_immediate, d.currency)],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          <Panel title={'Recovery by exit date · ' + d.currency}>
            <Suspense fallback={<div className="skeleton" />}>
              <Recovery curve={data.curve} mark={d.recommended_date} currency={d.currency} />
            </Suspense>
          </Panel>
        </>
      ) : (
        <div className="skeleton p-4">{error || 'Loading optimizer preview…'}</div>
      )}
    </div>
  )
}
const features = [
  [
    ChartSpline,
    'Predict returns',
    'Use sales cohorts and observed delays to distinguish new requests from physical arrivals.',
  ],
  [
    CalendarCheck,
    'Optimize exit timing',
    'Compare daily closure dates with storage, processing and recovery costs included.',
  ],
  [
    Coins,
    'Test recovery strategies',
    'Adjust liquidation and holding assumptions to see how the recommendation changes.',
  ],
] as const
export default function Landing() {
  const health = useLoad('health', api.health)
  return (
    <main className="landing">
      <header>
        <div className="wrap between">
          <Logo />
          <nav className="row">
            <a href="#problem">The exit problem</a>
            <a href="#capabilities">Capabilities</a>
            <a href="#workflow">Workflow</a>
            <a href="#architecture">Architecture</a>
          </nav>
          <Action to="#overview">Open app</Action>
        </div>
      </header>
      <section className="bg-white">
        <div className="wrap hero">
          <div className="stack items-start">
            <span className="badge">●　End the season. Preserve the value.</span>
            <h1>
              Know when to exit.
              <br />
              Know what you’ll <span className="green">recover.</span>
            </h1>
            <p>
              Choose when to close seasonal FBA listings. Forecast late returns, compare the cost of
              waiting and see how much inventory value you could recover.
            </p>
            <div className="row">
              <Action to="#overview">Launch dashboard</Action>
              <Button variant="outline" asChild>
                <a href={publicDemo ? '#inventory' : '#data'}>
                  <PlayCircle />
                  Explore demo
                </a>
              </Button>
            </div>
          </div>
          {health.data ? (
            <Preview />
          ) : (
            <div className="preview">
              <p>
                {health.error
                  ? 'Start the API and check the configured address to see the synthetic preview.'
                  : 'Loading preview…'}
              </p>
            </div>
          )}
        </div>
      </section>
      <section id="problem">
        <div className="wrap columns items-center">
          <div className="stack">
            <span className="eyebrow">The exit problem</span>
            <h2>The selling season ends before returns do.</h2>
            <p>
              Closing early can strand inventory. Keeping every listing open can cost more than the
              returns are worth.
            </p>
          </div>
          <div className="columns">
            {(
              [
                [Undo2, 'Late arrivals', 'Customers may send items back weeks after the last sale.'],
                [Clock3, 'Holding fees', 'Storage charges continue while you wait for those items.'],
              ] as const
            ).map(([Icon, title, text]) => (
              <Panel key={title}>
                <span className="icon">
                  <Icon size={21} />
                </span>
                <h3>{title}</h3>
                <p>{text}</p>
              </Panel>
            ))}
          </div>
        </div>
      </section>
      <section id="capabilities" className="bg-white">
        <div className="wrap stack">
          <span className="eyebrow">Capabilities</span>
          <h2>From return risk to an exit date</h2>
          <div className="thirds">
            {features.map(([Icon, title, text]) => (
              <Panel key={title}>
                <Icon color="#047857" />
                <h3>{title}</h3>
                <p>{text}</p>
              </Panel>
            ))}
          </div>
        </div>
      </section>
      <section id="workflow">
        <div className="wrap stack">
          <span className="eyebrow">Workflow</span>
          <h2>Plan a seasonal exit</h2>
          <div className="thirds">
            {[
              'Explore 50 synthetic products or sign in to import CSVs',
              'Analyze inventory and return exposure',
              'Optimize the exit date and test alternatives',
            ].map((t, i) => (
              <a key={t} href={['#data', '#inventory', '#optimizer'][i]} className="panel stack">
                0{i + 1} · {t}
                <ArrowRight size={18} />
              </a>
            ))}
          </div>
        </div>
      </section>
      <section id="architecture" className="bg-white">
        <div className="wrap stack">
          <Boxes color="#047857" />
          <h2>Designed for AWS</h2>
          <p>
            The Mumbai deployment uses Amplify Hosting, Cognito and API Gateway to reach FastAPI
            on Lambda. DynamoDB stores inventory, S3 holds source files and CloudWatch collects logs.
            EventBridge runs the daily risk monitor in the AWS configuration. Local mode uses manual
            refresh.
          </p>
          <div className="row">
            {hosted && (
              <Button variant="outline" onClick={publicDemo ? signIn : signOut}>
                {publicDemo ? 'Seller sign in' : 'Sign out'}
              </Button>
            )}
            <strong>API connection</strong>
            <span role="status">
              {health.data ? 'Connected' : health.error ? 'Unavailable' : 'Checking'}
            </span>
            <Button variant="outline" disabled={!health.data && !health.error} onClick={health.retry}>
              Check again
            </Button>
          </div>
          <small>
            AWS Winter Hacks 2026 · Independent project. No Amazon affiliation or seller account
            connection.
          </small>
        </div>
      </section>
    </main>
  )
}
