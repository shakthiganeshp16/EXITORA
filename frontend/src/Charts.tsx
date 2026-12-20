import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
} from 'recharts'
import { useId } from 'react'
import { date, fmt, cash, Notice } from './ui'
import type { Point, Forecast } from './types'
const green = '#059669',
  indigo = '#6366f1'
const axis = { axisLine: false, tickLine: false, fontSize: 11, stroke: '#64748b', tickMargin: 8 }
export function Timeline({
  rows,
  series,
  mark,
  currency,
}: {
  rows: Record<string, string | number | undefined>[]
  series: [string, string][]
  mark?: string | null
  currency?: string
}) {
  const id = useId()
  return (
    <div className="plot">
      <ResponsiveContainer width="100%" height={220} minWidth={1}>
        <AreaChart data={rows} margin={{ right: 18, top: 12, bottom: 4 }}>
          <defs>
            {series.map(([key, color], i) => (
              <linearGradient key={key} id={id + i} x1="0" y1="0" x2="0" y2="1">
                <stop stopColor={color} stopOpacity=".2" />
                <stop offset="100%" stopColor={color} stopOpacity=".01" />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid vertical={false} stroke="#e2e8f0" strokeDasharray="4 4" />
          <XAxis {...axis} dataKey="day" minTickGap={28} tickFormatter={(v) => date(v, true)} />
          <YAxis
            {...axis}
            width={52}
            tickFormatter={(v) => Intl.NumberFormat('en', { notation: 'compact' }).format(v)}
          />
          <Tooltip
            labelFormatter={(v) => date(String(v))}
            formatter={(v) => (currency ? cash(String(v), currency) : fmt(Number(v)))}
          />
          {series.map(([key, color], i) => (
            <Area
              key={key}
              dataKey={key}
              type="monotone"
              strokeWidth={2.5}
              stroke={color}
              fill={'url(#' + id + i + ')'}
              isAnimationActive={false}
            />
          ))}
          {mark && (
            <ReferenceLine
              x={mark}
              stroke={indigo}
              strokeDasharray="4 3"
              label={{
                value: date(mark, true),
                position: 'insideBottomRight',
                fill: '#4338ca',
                fontSize: 12,
              }}
            />
          )}
        </AreaChart>
      </ResponsiveContainer>
      <div className="row text-xs text-slate-600">
        {[...series, ...(mark ? [['Recommended', indigo]] : [])].map(([name, c]) => (
          <span className="row" key={name}>
            <i style={{ background: c, width: 10, height: 10, borderRadius: 3 }} />
            {name}
          </span>
        ))}
      </div>
    </div>
  )
}
export function Recovery({
  curve,
  mark,
  currency,
}: {
  curve: Point[]
  mark: string | null
  currency: string
}) {
  return (
    <Timeline
      rows={curve.map((p) => ({ day: p.day, 'Net recovery': Number(p.net) }))}
      series={[['Net recovery', green]]}
      mark={mark}
      currency={currency}
    />
  )
}
export function Exposure({ forecast: f }: { forecast: Forecast }) {
  const s = f.scenarios.base
  return s.total_receipts && s.requests ? (
    <Timeline
      rows={f.dates.map((day, i) => ({
        day,
        Arrivals: s.total_receipts?.cumulative[i],
        Requests: s.requests?.cumulative[i],
      }))}
      series={[
        ['Arrivals', green],
        ['Requests', indigo],
      ]}
    />
  ) : (
    <Notice>Insufficient evidence for a combined forecast.</Notice>
  )
}
export function Bars({ rows, currency }: { rows: [string, string][]; currency: string }) {
  return (
    <ResponsiveContainer height={220} width="100%" minWidth={1}>
      <BarChart
        data={rows.map(([name, value], i) => ({
          name,
          net: Number(value),
          fill: i === 1 ? green : indigo,
        }))}
        margin={{ top: 15, right: 12 }}
      >
        <CartesianGrid vertical={false} stroke="#e2e8f0" />
        <XAxis {...axis} dataKey="name" interval={0} />
        <YAxis
          {...axis}
          width={49}
          tickFormatter={(v) => Intl.NumberFormat('en', { notation: 'compact' }).format(v)}
        />
        <Tooltip formatter={(v) => cash(String(v), currency)} />
        <Bar maxBarSize={58} radius={[5, 5, 0, 0]} dataKey="net" isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}
