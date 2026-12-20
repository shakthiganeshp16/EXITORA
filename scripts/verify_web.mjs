// Optional local verification only. Use a disposable synthetic API instance.
import { createRequire } from 'node:module'
const { chromium } = createRequire(new URL('../.tmp/browser.cjs', import.meta.url))('playwright-core')
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'

const url = 'http://127.0.0.1:5173/'
const api = 'http://127.0.0.1:8000/api/v1/datasets'
const output = '.tmp/screens'
await mkdir(output, { recursive: true })
const b = await chromium.launch({ channel: 'chrome', headless: true })
try {
  const p = await b.newPage({ viewport: { width: 1440, height: 960 } })
  const errors = []
  let expectedFailure = false
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('console', (m) => {
    if (
      ['error', 'warning'].includes(m.type()) &&
      !(expectedFailure && m.text().startsWith('Failed to load resource:'))
    )
      errors.push(m.text().slice(0, 160))
  })
  const wait = (t) => p.getByText(t, { exact: false }).first().waitFor({ timeout: 25000 })
  const click = (t) => p.getByText(t, { exact: true }).first().click()
  const body = () => p.locator('main').innerText()
  const contains = async (text) => assert.ok((await body()).includes(text), 'missing ' + text)
  const get = async (path) => {
    const response = await fetch(api + path)
    assert.equal(response.status, 200)
    return response.json()
  }
  const money = (v) =>
    Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Number(v))
  assert.ok(
    (await get('')).every((m) => m.synthetic && m.dataset_id === 'synthetic-v1-2026-2027-01-05'),
    'Use an empty local registry or the default demo only',
  )
  const files = await get('/demo/files')
  const upload = async (map) =>
    p.locator('input[type=file]').setInputFiles(
      Object.entries(map).map(([name, text]) => ({
        name,
        mimeType: 'text/csv',
        buffer: Buffer.from(text),
      })),
    )
  await p.goto(url)
  await wait('Gain vs.')
  await p.locator('.plot svg').first().waitFor()
  await click('Explore demo')
  await wait('Browse files')
  await upload({ 'products.csv': 'invalid' })
  await wait('Select all six')
  await upload({ ...files, 'costs.csv': 'wrong,columns' })
  expectedFailure = true
  await click('Validate & import')
  await wait('expected columns')
  expectedFailure = false
  await upload(files)
  await click('Validate & import')
  await wait('Open dashboard')
  await click('Load synthetic demo')
  await wait('Already imported')
  await click('Open dashboard')
  await wait('Portfolio return exposure')
  const id = new URLSearchParams(new URL(p.url()).hash.split('?')[1]).get('dataset')
  assert.ok(id.startsWith('synthetic-v1-'))
  const root = '/' + id
  const snapshot = await get(root + '/dashboard')
  await contains(money(snapshot.optimization.totals.base.recommended_net))
  console.log(
    'CSV, preview, portfolio OK',
    id,
    snapshot.inventory.unique_skus,
    money(snapshot.optimization.totals.base.recommended_net),
  )
  await click('All inventory →')
  await wait('Product inventory')
  await click('Next')
  await wait('11–20')
  await click('Previous')
  const search = p.getByRole('searchbox')
  await search.fill('SYN-006')
  await wait('1 of 50 SKUs')
  await search.fill('')
  await p.getByLabel('Category').selectOption('winter_apparel')
  await wait('10 of 50 SKUs')
  await p.getByLabel('Category').selectOption('All categories')
  await p.getByLabel('Risk signal').selectOption('Stranded')
  await wait('1 of 50 SKUs')
  await p.getByLabel('Risk signal').selectOption('All signals')
  await p.getByLabel('Sort by').selectOption('Most stranded')
  assert.match(await p.locator('tbody tr').first().innerText(), /SYN-006/)
  await p.locator('tbody tr a').first().click()
  await wait('SYN-006')
  await click('Return forecast')
  await wait('Sales cohort analysis')
  await p.goBack()
  await wait('Product inventory')
  await p.goForward()
  await wait('Sales cohort analysis')
  await p.getByRole('combobox', { name: 'Product', exact: true }).selectOption('SYN-001')
  await wait('Sales cohort analysis')
  await p.locator('.plot svg.recharts-surface').first().waitFor()
  await click('high')
  const product = root + '/products/SYN-001'
  const forecast = await get(product + '/forecast')
  await contains(
    forecast.scenarios.high.total_receipts.expected.toLocaleString('en-US', {
      maximumFractionDigits: 2,
    }),
  )
  await click('Optimize exit')
  await wait('Financial recovery vs.')
  const decision = await get(product + '/optimization')
  await contains(money(decision.comparisons.base.recommended.net_recovery))
  await click('Test assumptions')
  await wait('Run simulation')
  const fill = async (k, v) => p.locator('input[name=' + k + ']').fill(v)
  await fill('exposure', '11')
  assert.equal(await p.locator('form').evaluate((el) => el.checkValidity()), false)
  async function simulate() {
    for (const [k, v] of Object.entries({
      exposure: '1.25',
      holding: '0.05',
      retention: '0.80',
      liquidation: '2',
      date: '2027-01-19',
    }))
      await fill(k, v)
    const response = p.waitForResponse(
      (r) => r.url().endsWith('/simulate') && r.request().method() === 'POST',
    )
    await click('Run simulation')
    const res = await (await response).json()
    await wait('Low, base & high outcomes')
    for (const scenario of Object.values(res.scenarios))
      await contains(money(scenario.selected.breakdown.net_recovery))
    return res
  }
  const simulation = await simulate()
  console.log(
    'inventory, history, forecasts, exit and simulation OK',
    decision.recommended_date,
    money(decision.comparisons.base.recommended.net_recovery),
    money(simulation.scenarios.base.selected.breakdown.net_recovery),
  )
  await click('Reset')
  assert.equal(await p.locator('[name=exposure]').inputValue(), '1')
  assert.equal(await p.getByText('Selected net').count(), 0)
  assert.deepEqual(await get(product + '/optimization'), decision)
  await click('Monitoring Center')
  await wait('Refresh risk')
  await click('Refresh risk')
  await wait('affected SKUs')
  const original = await get(root + '/monitor')
  assert.equal(original.reports[0].signals.length, 50)
  assert.ok(original.reports[0].alerts.length > 0)
  const refreshed = p.waitForResponse(
    (r) => r.url().endsWith('/monitor') && r.request().method() === 'POST',
  )
  await click('Refresh risk')
  assert.deepEqual((await (await refreshed).json()).reports, original.reports)
  console.log('persisted alerts', original.reports[0].alerts.length)
  await click('Analyze →')
  await wait('Sales cohort analysis')
  assert.ok(p.url().includes('SYN-006'))
  assert.deepEqual(errors, [])
  console.log('reset, immutability, monitoring OK')
  for (let i = 1; i <= 7; i++) {
    const sku = 'SYN-00' + i
    await p.goto(url + '#optimizer?dataset=' + id + '&sku=' + sku)
    const d = await get(root + '/products/' + sku + '/optimization')
    await wait(d.explanation)
    if (d.comparisons) await contains(money(d.comparisons.base.recommended.net_recovery))
    else await contains('No new exit recommendation')
  }
  console.log('All seven demonstration decisions matched')
  const screens = {
    home: 'Gain vs.',
    overview: 'Portfolio return exposure',
    inventory: 'Product inventory',
    returns: 'Sales cohort analysis',
    optimizer: 'Financial recovery vs.',
    simulator: 'Run simulation',
    monitoring: 'affected SKUs',
    data: 'Active dataset',
  }
  for (const width of [1440, 1024, 768, 375, 320]) {
    await p.setViewportSize({ width, height: width < 700 ? 812 : 960 })
    for (const [page, ready] of Object.entries(screens)) {
      await p.goto(url + '#' + page + (page === 'home' ? '' : '?dataset=' + id))
      await wait(ready)
      if (page === 'simulator') await simulate()
      if (page === 'home' || page === 'optimizer' || page === 'returns')
        await p.locator('.plot svg').first().waitFor()
      await p.evaluate(() => document.fonts.ready)
      await p.waitForTimeout(220)
      const overflow = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      assert.equal(overflow, 0, page + ' ' + width + ' overflow ' + overflow)
      if (width === 1440 || width === 375)
        await p.screenshot({ path: output + '/' + page + '-' + width + '.png', fullPage: true })
    }
    if (width < 900) {
      await p.getByLabel('Toggle navigation').click()
      await p.getByRole('link', { name: 'Inventory Management' }).click()
      await wait('Product inventory')
    }
    console.log(width, 'all routes OK')
  }
  assert.deepEqual(errors, [])
  expectedFailure = true
  await p.route(api, (route) => route.fulfill({ status: 401, json: {} }))
  await p.goto(url)
  await wait('Gain vs.')
  await click('Launch dashboard')
  await wait('Access denied')
  await p.unroute(api)
  await click('Retry')
  await wait('Portfolio return exposure')
  await p.route('**/health', (route) => route.abort())
  await p.goto(url)
  await wait('Unavailable')
  await p.unroute('**/health')
  await click('Check again')
  await wait('Gain vs.')
  console.log('authorization and offline recovery OK')
  console.log(errors.slice(0, 6))
  assert.equal(errors.length, 0)
} finally {
  await b.close()
}
