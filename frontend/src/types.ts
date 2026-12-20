export type Meta = {
  dataset_id: string
  reference_date: string
  synthetic: boolean
  schema_version: string
}
export type Metrics = {
  currency: string
  unique_skus: number
  active: number
  closed: number
  stranded_acquisition_value: string | null
  indicators: Record<string, string[]>
} & Record<
  | 'awaiting_resolution'
  | 'awaiting_receipt'
  | 'stranded'
  | 'sellable'
  | 'unsellable'
  | 'reserved'
  | 'units_sold'
  | 'requested_units',
  number | null
>
export type Item = {
  product: {
    sku: string
    name: string
    category: string
    season: string
    acquisition_cost: string
    listing_status: string
    proposed_end: string
  }
  metrics: Metrics
  costs: {
    storage: string
    storage_period: string
    liquidation: string
    processing: string
    removal: string
  } | null
}
export const levels = ['low', 'base', 'high'] as const
export type Level = (typeof levels)[number]
type Bands<T> = Record<Level, T>
type Curve = { expected: number; daily: number[]; cumulative: number[]; tail: number } | null
type Evidence = { source: string; quality: string; units: number; events: number }
export type Forecast = {
  sku: string | null
  dates: string[]
  pending: number
  observed_requested: number
  status: string
  method: string
  assumptions: string[]
  evidence: Record<string, { requests: Evidence; receipts: Evidence }>
  scenarios: Bands<{ requests: Curve; total_receipts: Curve; new_receipts: Curve }>
  cohorts: {
    cohort_id: string
    deadline: string
    observed_requested: number
    eligible: number
    requests: Bands<Curve>
  }[]
}
export type Listing = {
  sku: string
  name: string
  status: string
  recommended_date: string | null
  base_net_gain: string | null
  warnings: string[]
  explanation: string
}
export type Portfolio = {
  metadata: Meta
  inventory: Metrics
  forecast: Forecast
  optimization: {
    optimized: number
    listings: Listing[]
    totals: Bands<{
      immediate_net: string
      recommended_net: string
      delayed_net: string
      net_gain: string
      late_units: string
    }> | null
  }
}
export type Breakdown = {
  exit_date: string
  net_recovery: string
  cash_cost: string
  holding_cost: string
  storage_cost: string
  extra_holding_cost: string | null
  processing_cost: string
  closure_cost: string
  removal_cost: string
  disposal_cost: string | null
  resale_recovery: string
  liquidation_recovery: string
  late_units: string
  late_acquisition_exposure: string
  existing_acquisition_exposure: string
  pending_after: string
  new_after: string
}
export type Decision = {
  sku: string
  currency: string
  reference_date: string
  recommended_date: string | null
  resale_per_unit: string | null
  resale_source: string | null
  explanation: string
  warnings: string[]
  policy: string[]
  comparisons: Bands<{
    immediate: Breakdown
    recommended: Breakdown
    delayed: Breakdown
    gain_vs_immediate: string
    scenario_best_date: string
  }> | null
  closed_exposure: Bands<Breakdown> | null
}
type Outcome = {
  breakdown: Breakdown
  net_change: string
  expense_change: string
  late_units_change: string
}
export type Simulation = {
  sku: string
  explanation: string
  warnings: string[]
  recommended_date: string | null
  impacts: { input: string; reason: string; shift_days: number; net_change: string }[]
  scenarios: Bands<{
    baseline: Breakdown
    immediate: Outcome
    recommended: Outcome
    selected: Outcome
  }> | null
}
export type Point = { day: string; net: string }
export type Preview = { decision: Decision; curve: Point[] }
export type ImportResult = {
  metadata: Meta
  status: 'created' | 'unchanged'
  counts: Record<string, number>
}
export type Inputs = {
  exit_date: string
  changes: {
    exposure_multiplier: number
    recovery_rate: string
    extra_holding?: string
    liquidation?: string
  }
}
export type Signal = {
  sku: string
  currency: string
  risk: string
  stranded: number | null
  pending: number | null
  arrivals: string | null
  holding: string | null
  storage: string | null
  period: string | null
  exit: string | null
  status: string
}
export type Change = Exclude<keyof Signal, 'sku' | 'currency'> | 'initial'
export type MonitorReport = {
  dataset_id: string
  reference_date: string
  synthetic: boolean
  baseline: string | null
  baseline_date: string | null
  created: string
  signals: Signal[]
  alerts: { sku: string; before: Signal | null; current: Signal; changes: Change[] }[]
}
export type MonitorHistory = { reports: MonitorReport[]; scheduled: boolean; refreshed: string | null }
