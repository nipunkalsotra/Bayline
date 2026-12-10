import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
import { formatDuration, type CaseDetail, type Run, type Session, type Turn } from '../src/workspace'

const booking = JSON.parse(readFileSync(new URL('./threads/booking.json', import.meta.url), 'utf8')) as {
  thread_id: string
  dealership: string
  now: string
  messages: Turn[]
}
const inbox = (page: Page) => page.getByRole('region', { name: 'Inbox', exact: true })
const rows = (page: Page) => inbox(page).getByRole('list', { name: 'Conversations' }).getByRole('listitem')
const side = (page: Page) => page.getByRole('complementary', { name: 'Ticket details' })
const dialog = (page: Page) => page.getByRole('dialog', { name: 'Import customer conversation' })
const input = (page: Page) => page.getByLabel('Conversation JSON file')
const newCase = 'Conversation processed. Your case is ready.'

function fixture(id: string, text?: string, phone = booking.messages[0].phone): typeof booking {
  return { ...booking, thread_id: id, messages: text ? [{
    ...booking.messages[0], id: `${id}-message`, sender: 'customer', phone, text,
  }] : booking.messages }
}

async function open(page: Page) {
  await page.goto('/app')
  await expect(inbox(page).getByText('Ready', { exact: true })).toBeVisible()
}

async function headers(page: Page) {
  const session: Session = await page.evaluate(() => JSON.parse(sessionStorage.getItem('bayline.workspace')!))
  return { Authorization: `Bearer ${session.token}` }
}

async function attach(page: Page, thread: typeof booking, drop = false) {
  await inbox(page).getByRole('button', { name: 'Import chat', exact: true }).click()
  const text = JSON.stringify(thread)
  if (drop) {
    const transfer = await page.evaluateHandle(data => {
      const drag = new DataTransfer()
      drag.items.add(new File([data], 'conversation.json', { type: 'application/json' }))
      return drag
    }, text)
    await dialog(page).getByText('Drag a conversation file here').dispatchEvent('drop', { dataTransfer: transfer })
    await transfer.dispose()
  } else {
    await input(page).setInputFiles({ name: 'conversation.json', mimeType: 'application/json', buffer: Buffer.from(text) })
  }
  await expect(dialog(page).getByText('conversation.json', { exact: true })).toBeVisible()
}

async function submit(page: Page) {
  const response = page.waitForResponse(res => res.url().endsWith('/api/threads') && res.request().method() === 'POST')
  await dialog(page).getByRole('button', { name: /^Import conversation|Retry import$/ }).click()
  const http = await response
  expect(http.ok()).toBe(true)
  return { http, run: await http.json() as Run }
}

async function current(page: Page, id: string, recover = false) {
  if (recover) {
    await expect.poll(() => page.evaluate(() => sessionStorage.getItem('bayline.active-run'))).toBe(id)
    await expect(page.getByRole('status').filter({ hasText: /Waiting to start|Checking customer details|Checking appointment availability|Saving service ticket/ })).toBeVisible()
    const statusCheck = page.waitForRequest(request => request.url().endsWith(`/api/runs/${id}`))
    await page.reload()
    await statusCheck
  }
  await expect(page.getByText(newCase)).toBeVisible()
  const auth = await headers(page)
  const run: Run = await (await page.request.get(`/api/runs/${id}`, { headers: auth })).json()
  const { ticket_id } = run
  const detail: CaseDetail = await (await page.request.get(`/api/tickets/${ticket_id}`, { headers: auth })).json()
  await expect(page.locator(`[data-ticket="${detail.id}"]`)).toHaveAttribute('aria-current', 'true')
  return detail
}

async function mockTickets(page: Page) {
  const base = process.env.BAYLINE_MOCK_URL
  if (!base) return null
  expect(new URL(base).hostname).toBe('127.0.0.1')
  const response = await page.request.get(new URL('/admin/tickets', base).href)
  expect(response.ok()).toBe(true)
  const result: { tickets: { thread_id: string; ticket_id: string; slot_id: string | null; escalate: boolean }[] } =
    await response.json()
  return result.tickets
}

test('import dialog is keyboard accessible and validates local files before submitting', async ({ page }) => {
  await open(page)
  const trigger = inbox(page).getByRole('button', { name: 'Import chat', exact: true })
  await trigger.focus()
  await page.keyboard.press('Enter')
  await expect(dialog(page).getByRole('button', { name: 'Choose file' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toBeHidden()
  await expect(trigger).toBeFocused()
  await trigger.click()
  let requests = 0
  page.on('request', request => { if (request.url().endsWith('/api/threads')) requests++ })
  for (const [name, bytes, error] of [
    ['chat.txt', Buffer.from('text'), 'Choose a .json conversation file.'],
    ['chat.json', Buffer.alloc(0), 'This file is empty'],
    ['chat.json', Buffer.alloc(128 * 1024 + 1), 'larger than 128 KiB'],
    ['chat.json', Buffer.from('{'), 'invalid JSON'],
    ['chat.json', Buffer.from('{"messages":[]}'), 'does not match the Trackaroo conversation format'],
  ] as const) {
    await input(page).setInputFiles({ name, mimeType: 'application/json', buffer: bytes })
    await expect(dialog(page).getByRole('alert')).toContainText(error)
    await expect(dialog(page).getByRole('button', { name: 'Import conversation' })).toBeDisabled()
  }
  await dialog(page).getByRole('button', { name: 'Cancel' }).click()
  await expect(trigger).toBeFocused()
  expect(requests).toBe(0)
})

test('real drop, running import recovery, combined booking and sales, handoff and overlapping filters', async ({ page }) => {
  const technicalErrors: string[] = []
  page.on('pageerror', error => technicalErrors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') technicalErrors.push(message.text()) })
  page.on('requestfailed', request => {
    if (!/net::ERR_ABORTED/.test(request.failure()?.errorText ?? '')) technicalErrors.push(new URL(request.url()).pathname)
  })
  await open(page)
  const thread = fixture('PW-PHASE4B-COMBINED')
  thread.now = thread.now.replace('01-19', '01-26')
  thread.messages = thread.messages.map(turn => ({ ...turn, ts: turn.ts.replace('01-19', '01-26') }))
  const before = await mockTickets(page)
  await attach(page, thread, true)
  const { run } = await submit(page)
  const detail = await current(page, run.id, true)
  expect(detail.source).toEqual(thread)
  expect(detail.booking_status).toBe('booked')
  expect(detail.ticket.sales_lead.interest).toBe('exchange')
  expect(detail.evidence.every(span => Number.isInteger(span.start) && Number.isInteger(span.end))).toBe(true)
  const actual = await mockTickets(page)
  if (actual && before) {
    expect(actual).toHaveLength(before.length + 1)
    expect(actual.at(-1)).toMatchObject({ ticket_id: detail.receipt_id, slot_id: detail.ticket.booking.slot_id })
  }
  await expect(page.getByRole('article', { name: /Dealer message via SMS/ })).toContainText('Tuesday morning is available.')
  await expect(page.getByRole('article', { name: /Customer message via WhatsApp/ }).first()).toContainText(thread.messages[0].text)
  await expect(side(page).getByText(/28 Jan,? 2027 · Afternoon/i).first()).toBeVisible()
  await expect(side(page).getByText('Vehicle exchange', { exact: true })).toBeVisible()

  const search = inbox(page).getByRole('searchbox')
  for (const term of [detail.customer_name!, detail.vehicle.model!, detail.vehicle.reg_number!, detail.receipt_id!, detail.id,
    'Service   Booking']) {
    await search.fill(`  ${term.toUpperCase()}  `)
    await expect(rows(page)).toHaveCount(1)
  }
  await search.clear()
  const rail = page.getByRole('navigation', { name: 'Workspace navigation' })
  for (const [railName, filterName] of [['Service bookings', 'Booked'], ['Sales opportunities', 'Sales opportunities']]) {
    await rail.getByRole('button', { name: railName, exact: true }).click()
    await expect(rail.getByRole('button', { name: railName, exact: true })).toHaveAttribute('aria-pressed', 'true')
    await expect(inbox(page).getByRole('button', { name: `${filterName} 1`, exact: true })).toHaveAttribute('aria-pressed', 'true')
    await expect(rows(page)).toHaveCount(1)
  }

  await side(page).getByRole('button', { name: /Show original message:.*Purani/ }).click()
  await expect(page.locator('mark')).toHaveText('Purani gaadi exchange mein kitna milega?')
  await page.getByRole('button', { name: 'Clear highlight' }).click()
  await expect(page.locator('mark')).toHaveCount(0)
  const handoffs = `/api/tickets/${detail.id}/handoffs`
  const response = page.waitForResponse(result => result.url().endsWith(handoffs))
  await side(page).getByRole('button', { name: 'Record sales handoff' }).click()
  const recorded = await response
  expect(recorded.ok()).toBe(true)
  expect(recorded.request().postDataJSON()).toEqual({ destination: 'sales' })
  await expect(side(page).getByRole('tabpanel').getByText('Sales handoff recorded', { exact: true })).toBeVisible()
  await expect(side(page).getByRole('button', { name: 'Record sales handoff' })).toHaveCount(0)
  await side(page).getByRole('tab', { name: 'Details' }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(side(page).getByRole('tab', { name: 'Activity' })).toBeFocused()
  await expect(side(page).getByRole('list', { name: 'Recorded case activity' })).toContainText('Sales handoff recorded')

  const auth = await headers(page)
  const repeat = await page.request.post(handoffs, { headers: auth, data: { destination: 'sales' } })
  expect(repeat.ok()).toBe(true)
  const repeated: CaseDetail = await repeat.json()
  expect(repeated.handoffs).toHaveLength(1)
  expect(repeated.ticket.booking).toEqual(detail.ticket.booking)
  if (actual) expect(await mockTickets(page)).toEqual(actual)
  await page.reload()
  await expect(rows(page)).toHaveCount(1)
  await side(page).getByRole('tab', { name: 'Activity' }).click()
  await expect(side(page).getByRole('tabpanel').getByText('Sales handoff recorded', { exact: true })).toBeVisible()
  expect(technicalErrors).toEqual([])
})

test('real awaiting-customer, safety and sales-only outcomes keep distinct actions and receipts', async ({ page }) => {
  await open(page)
  const awaiting = fixture('PW-PHASE4B-AWAITING', 'Please book my car for routine service on Sunday morning.')
  await attach(page, awaiting)
  const first = await submit(page)
  const waiting = await current(page, first.run.id)
  expect(waiting.booking_status).toBe('awaiting_customer')
  expect(waiting.ticket.booking.slot_id).toBeNull()
  await expect(side(page).getByText('Appointment not confirmed', { exact: true })).toBeVisible()
  // Candidate F: the generic follow-up became one reason-specific step (closed Sunday = unavailable).
  expect(waiting.booking_reason).toBe('slot_unavailable')
  await expect(page.getByRole('complementary').getByText(/requested time is full or not offered/).first()).toBeAttached()
  const awaitingWrites = await mockTickets(page)
  if (awaitingWrites) expect(awaitingWrites.at(-1)).toMatchObject({ ticket_id: waiting.receipt_id, slot_id: null })

  const urgent = fixture('PW-PHASE4B-SAFETY', 'The brakes failed, it is unsafe to drive.', '+919900001117')
  await attach(page, urgent)
  const second = await submit(page)
  const safety = await current(page, second.run.id)
  expect(safety.ticket.escalation).toEqual({ escalate: true, reason: 'safety_risk' })
  expect(safety.booking_status).toBe('not_needed')
  await expect(page.getByRole('main').getByText('Manager review required', { exact: true })).toBeVisible()
  await expect(side(page).getByText('No booking needed', { exact: true })).toBeVisible()
  await side(page).getByRole('button', { name: /Show original message:.*brakes failed/ }).click()
  await expect(page.locator('mark')).toHaveText(urgent.messages[0].text)
  const before = await mockTickets(page)
  if (before) expect(before.at(-1)).toMatchObject({ ticket_id: safety.receipt_id, escalate: true, slot_id: null })

  const handoffs = `/api/tickets/${safety.id}/handoffs`
  const response = page.waitForResponse(result => result.url().endsWith(handoffs))
  await side(page).getByRole('button', { name: 'Record manager handoff' }).click()
  expect((await response).request().postDataJSON()).toEqual({ destination: 'manager' })
  await expect(side(page).getByText('Manager review recorded', { exact: true })).toBeVisible()
  await expect(side(page).getByRole('button', { name: 'Record manager handoff' })).toHaveCount(0)
  const auth = await headers(page)
  const repeated = await page.request.post(handoffs, { headers: auth, data: { destination: 'manager' } })
  expect(repeated.ok()).toBe(true)
  expect((await repeated.json() as CaseDetail).handoffs).toHaveLength(1)
  if (before) expect(await mockTickets(page)).toEqual(before)
  await side(page).getByRole('tab', { name: 'Activity' }).click()
  await expect(side(page).getByText('Manager handoff recorded')).toBeVisible()

  const sale = fixture('PW-PHASE4B-SALES', "I'd like to buy a new car. What models can I order?")
  await attach(page, sale)
  const third = await submit(page)
  const sales = await current(page, third.run.id)
  expect(sales.booking_status).toBe('not_needed')
  expect(sales.ticket.sales_lead.interest).toBe('new_car')
  await expect(side(page).getByText('New vehicle enquiry', { exact: true })).toBeVisible()
  const salesBefore = await mockTickets(page)
  if (salesBefore) expect(salesBefore.at(-1)).toMatchObject({ ticket_id: sales.receipt_id, slot_id: null })
  await side(page).getByRole('button', { name: 'Record sales handoff' }).click()
  await expect(side(page).getByRole('tabpanel').getByText('Sales handoff recorded', { exact: true })).toBeVisible()
  await side(page).getByRole('tab', { name: 'Activity' }).click()
  await expect(side(page).getByRole('tabpanel').getByText('Sales handoff recorded', { exact: true })).toBeVisible()

  await inbox(page).getByRole('button', { name: 'Needs attention 1', exact: true }).click()
  await expect(rows(page)).toHaveCount(1)
  await expect(rows(page).first()).toContainText('Manager review recorded')
  await inbox(page).getByRole('button', { name: 'Awaiting customer 1', exact: true }).click()
  await expect(rows(page)).toHaveCount(1)
  await expect(rows(page).first()).toContainText('Awaiting customer')
  await inbox(page).getByRole('button', { name: 'All conversations 3', exact: true }).click()
  await expect(page.locator(`[data-ticket="${sales.id}"]`)).toHaveAttribute('aria-current', 'true')
})

test('real post-commit receipt replay and exhausted confirmations never duplicate writes', async ({ page }) => {
  test.skip(!process.env.BAYLINE_FAULT_PROXY || !process.env.BAYLINE_MOCK_URL, 'Requires the isolated local fault proxy and mock state endpoint.')
  await open(page)
  for (const [id, text, state, slot] of [
    ['PW-RECOVER-AFTER', 'Please book my car for routine service on 20 January evening.', 'confirmed', 'S0120E'],
    ['PW-RECEIPT-UNKNOWN', 'Please book my car for routine service on 29 January morning.', 'unconfirmed', 'S0129M'],
  ] as const) {
    const thread = fixture(id, text)
    const before = await mockTickets(page)
    await attach(page, thread)
    const { run } = await submit(page)
    const detail = await current(page, run.id)
    expect(detail.receipt_state).toBe(state)
    const actual = await mockTickets(page)
    expect(actual).toHaveLength(before!.length + 1)
    expect(actual?.at(-1)?.slot_id).toBe(slot)
    const attempts = detail.timings.tool_attempts.filter(call => call.name.endsWith('create_ticket'))
    expect(attempts.length).toBeGreaterThan(1)
    expect(attempts.length).toBeLessThanOrEqual(4)
    if (state === 'confirmed') {
      expect(detail.booking_status).toBe('booked')
      expect(attempts.some(call => call.replay)).toBe(true)
      await expect(side(page).getByText('Service booked', { exact: true })).toBeVisible()
    } else {
      expect(detail.confirmed_slot).toBeNull()
      await expect(side(page).getByText('Outcome unconfirmed — review required', { exact: true })).toBeVisible()
      await expect(side(page).getByText('Service booked', { exact: true })).toHaveCount(0)
      // One truthful next step: reconcile the possibly committed write, never chase a new time.
      await expect(side(page).getByText(/Reconcile it in your dealership system before contacting the customer/)).toBeVisible()
      await expect(side(page).getByText('A suitable time or customer confirmation is still needed.')).toHaveCount(0)
      await expect(page.getByText(/Confirm a suitable time with the customer/)).toHaveCount(0)
    }
    await side(page).getByText('Processing details', { exact: true }).click()
    await expect(side(page).getByTestId('processing-time')).toHaveText(formatDuration(detail.timings.total_ms))
    await attach(page, thread)
    const duplicate = await submit(page)
    expect(duplicate.http.status()).toBe(200)
    expect(duplicate.run.id).toBe(run.id)
    await expect(page.getByText('This conversation was already imported.')).toBeVisible()
    expect(await mockTickets(page)).toEqual(actual)
  }
})

test('mocked detail presentation uses exact Unicode spans, rejects bad offsets and keeps the original text', async ({ page }) => {
  await open(page)
  const thread = fixture('PW-PHASE4B-SPAN', 'Please book my car for routine service on Sunday morning.')
  await attach(page, thread)
  const { run } = await submit(page)
  const detail = await current(page, run.id)
  const quote = 'गुरुवार दोपहर'
  const prefix = `${quote}\n🚗𐐀 फिर `
  const original = `${prefix}${quote} ठीक है।`
  let invalid = false
  await page.route(`**/api/tickets/${detail.id}`, async route => {
    const response = await route.fetch()
    const payload = await response.json() as CaseDetail
    payload.source.messages[0].text = original
    payload.evidence = [{
      field: 'requested_slot', message_id: payload.source.messages[0].id, quote, rationale: 'Appointment request',
      start: invalid ? prefix.length - 1 : prefix.length, end: prefix.length + quote.length,
    }]
    payload.ticket.requested_slot ??= { date: '2027-01-21', window: 'afternoon' }
    await route.fulfill({ response, json: payload })
  })

  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await page.getByRole('button', { name: 'Case details', exact: true }).click()
  const drawer = page.getByRole('dialog', { name: 'Ticket details' })
  await drawer.getByRole('button', { name: `Show original message: ${quote}` }).click()
  await expect(drawer).toBeHidden()
  const mark = page.locator('mark')
  await expect(mark).toHaveText(quote)
  await expect(mark).toBeInViewport()
  expect(await mark.evaluate(element => ({
    prefix: element.previousSibling?.textContent, fullText: element.parentElement?.textContent,
    fonts: getComputedStyle(element).fontFamily,
  }))).toEqual({ prefix, fullText: original, fonts: expect.stringContaining('Bayline Devanagari') })
  await expect(page.getByRole('article')).toBeFocused()
  await expect.poll(() => page.evaluate(() => document.fonts.check('14px "Bayline Devanagari"', 'गुरुवार'))).toBe(true)
  invalid = true
  const refresh = page.waitForResponse(response => response.url().endsWith(`/api/tickets/${detail.id}`))
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await refresh
  await expect(mark).toHaveCount(0)
  await page.getByRole('button', { name: 'Case details', exact: true }).click()
  await expect(drawer.getByText('Exact source quotation unavailable.')).toBeVisible()
  await expect(drawer.getByRole('button', { name: /Show original message/ })).toHaveCount(0)
  await expect(mark).toHaveCount(0)
})

test('mocked throttled import honors Retry-After and handles a workspace rejected by the server', async ({ page }) => {
  await open(page)
  const old = await headers(page)
  // Playwright applies the last route first.
  await page.route('**/api/threads', route => route.fulfill({ status: 401, json: { detail: 'session expired' } }), { times: 1 })
  await page.route('**/api/threads', route => route.fulfill({
    status: 429, headers: { 'Retry-After': '2' }, json: { detail: 'busy' },
  }), { times: 1 })
  await attach(page, fixture('PW-PHASE4B-EXPIRY', 'Please book my service.'))
  await dialog(page).getByRole('button', { name: 'Import conversation' }).click()
  await expect(dialog(page).getByRole('alert')).toContainText('The service is busy')
  const retry = dialog(page).getByRole('button', { name: 'Retry import' })
  await expect(retry).toBeDisabled()
  await expect(retry).toBeEnabled()
  await retry.click()
  await expect(dialog(page)).toBeHidden()
  await expect(inbox(page).getByText(/Previous workspace session expired/)).toBeVisible()
  await expect(inbox(page).getByText('Ready', { exact: true })).toBeVisible()
  await expect(inbox(page).getByText('No conversations yet')).toBeVisible()
  expect(await headers(page)).not.toEqual(old)
})

test('the production cockpit has no horizontal overflow at supported sizes', async ({ page }) => {
  await open(page)
  for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [1280, 720], [1024, 768],
    [768, 1024], [390, 844], [360, 800]]) {
    await page.setViewportSize({ width, height })
    await expect(inbox(page).getByRole('button', { name: 'Import chat', exact: true })).toBeInViewport()
    await expect(page.getByRole('main')).toHaveCount(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      document.documentElement.scrollHeight <= innerHeight)).toBe(true)
    if (width > 1100) await expect(side(page)).toBeVisible()
    else await expect(side(page)).toBeHidden()
  }
})

test('mocked readiness, creation and inbox failures expose scoped recovery controls', async ({ page }) => {
  await page.route('**/healthz', route => route.fulfill({
    status: 503, json: { status: 'starting', workspace: true, mock_tools: false },
  }), { times: 1 })
  await page.route('**/api/workspaces', route => route.fulfill({ status: 503, json: { detail: 'storage' } }), { times: 1 })
  await page.route('**/api/tickets', route => route.fulfill({ status: 503, json: { detail: 'storage' } }), { times: 1 })
  await page.goto('/app')
  await expect(inbox(page).getByText('Starting service', { exact: true })).toBeVisible()
  await expect(inbox(page).getByRole('button', { name: 'Import chat' })).toBeDisabled()
  await inbox(page).getByRole('button', { name: 'Check connection' }).click()
  await expect(inbox(page).getByText('Service unavailable', { exact: true })).toBeVisible()
  await inbox(page).getByRole('button', { name: 'Retry workspace' }).click()
  await expect(inbox(page).getByRole('alert')).toContainText('temporarily unavailable')
  await inbox(page).getByRole('button', { name: 'Retry inbox' }).click()
  await expect(inbox(page).getByText('No conversations yet')).toBeVisible()
  await expect(inbox(page).getByText('Ready', { exact: true })).toBeVisible()

  await page.evaluate(() => sessionStorage.setItem('bayline.active-run', 'missing-test-run'))
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('This import could not be found')
  expect(await page.evaluate(() => sessionStorage.getItem('bayline.active-run'))).toBeNull()
  await expect(inbox(page).getByRole('button', { name: 'Import chat' })).toBeEnabled()
})

test('mocked handoff failure can be retried and a rejected session hides its previous case', async ({ page }) => {
  await open(page)
  const thread = fixture('PW-PHASE4B-HANDOFF-EXPIRY', 'The brakes failed, it is unsafe to drive.')
  await attach(page, thread)
  const { run } = await submit(page)
  const saved = await current(page, run.id)
  const endpoint = `**/api/tickets/${saved.id}/handoffs`
  await page.route(endpoint, route => route.fulfill({ status: 401, json: { detail: 'session expired' } }), { times: 1 })
  await page.route(endpoint, route => route.fulfill({ status: 503, json: { detail: 'internal info' } }), { times: 1 })
  const button = side(page).getByRole('button', { name: 'Record manager handoff' })
  await button.click()
  await expect(side(page).getByRole('alert')).toContainText('temporarily unavailable')
  await expect(side(page).getByText('Manager review recorded', { exact: true })).toHaveCount(0)
  await button.click()
  await expect(inbox(page).getByText(/Previous workspace session expired/)).toBeVisible()
  await expect(inbox(page).getByText('No conversations yet')).toBeVisible()
  await expect(page.locator(`[data-ticket="${saved.id}"]`)).toHaveCount(0)
})

test('offline inbox preserves the workspace and blocks imports until it reconnects', async ({ page, context }) => {
  await open(page)
  const old = await headers(page)
  await context.setOffline(true)
  await expect(inbox(page).getByText('Connection interrupted', { exact: true })).toBeVisible()
  await expect(inbox(page).getByRole('button', { name: 'Import chat' })).toBeDisabled()
  await context.setOffline(false)
  await expect(inbox(page).getByText('Ready', { exact: true })).toBeVisible()
  await expect(inbox(page).getByRole('button', { name: 'Import chat' })).toBeEnabled()
  expect(await headers(page)).toEqual(old)
})

test('an ambiguous customer name keeps the requested time and never reserves inventory', async ({ page }) => {
  await open(page)
  const thread = fixture('PW-F-AMBIGUOUS', 'My name is Rahul Fernandes. Please book service on 27 January morning.', '+919000000011')
  const before = await mockTickets(page)
  await attach(page, thread)
  const { run } = await submit(page)
  const detail = await current(page, run.id)
  expect(detail.ticket.customer_id).toBeNull()
  expect(detail.ticket.requested_slot).toEqual({ date: '2027-01-27', window: 'morning' })
  expect(detail.booking_status).toBe('awaiting_customer')
  expect(detail.booking_reason).toBe('identity_unverified')
  expect(detail.confirmed_slot).toBeNull()
  expect(detail.ticket.needs_human).toBe(true)
  await expect(side(page).getByText('Service booked', { exact: true })).toHaveCount(0)
  await expect(side(page).getByText(/could not be matched to a single record, so nothing was reserved/).first()).toBeVisible()
  const after = await mockTickets(page)
  if (before && after) {
    expect(after).toHaveLength(before.length + 1)
    expect(after.at(-1)?.slot_id).toBeNull()
  }
})

test('a repair-status question and a wait-time complaint are not routed to booking', async ({ page }) => {
  await open(page)
  for (const [id, text, intent, title] of [
    ['PW-F-STATUS', 'Is my car ready? Please tell me the current repair status.', 'status_query', 'Service status enquiry'],
    ['PW-F-COMPLAINT', 'The advisor made me wait an hour yesterday. I am disappointed with the service; please look into it.',
      'complaint', 'Complaint'],
  ] as const) {
    await attach(page, fixture(id, text))
    const { run } = await submit(page)
    const detail = await current(page, run.id)
    expect(detail.intent).toBe(intent)
    expect(detail.booking_status).toBe('not_needed')
    expect(detail.ticket.escalation.escalate).toBe(false)
    await expect(page.locator(`[data-ticket="${detail.id}"]`)).toContainText(title)
  }
})

test('Devanagari messages carry Hindi language metadata and Latin messages keep the page language', async ({ page }) => {
  await open(page)
  const hindi = 'मेरी गाड़ी मरम्मत के बाद तैयार है या नहीं?'
  await attach(page, fixture('PW-F-HINDI', hindi))
  const { run } = await submit(page)
  await current(page, run.id)
  const message = page.getByText(hindi, { exact: true })
  await expect(message).toHaveAttribute('lang', 'hi')
  await expect(message).toHaveAttribute('dir', 'auto')
  await attach(page, fixture('PW-F-LATIN', 'Gaadi ready hai kya? Status bata dijiye.'))
  const latin = await submit(page)
  await current(page, latin.run.id)
  await expect(page.getByText('Gaadi ready hai kya? Status bata dijiye.', { exact: true })).not.toHaveAttribute('lang', /.+/)
})

test('conditional, deferred and declined requests store no reservation; anger escalates; a plain request books', async ({ page }) => {
  await open(page)
  const turns = (id: string, texts: string[]): typeof booking => ({
    ...booking, thread_id: id, messages: texts.map((text, index) => ({
      ...booking.messages[0], id: `${id}-m${index}`, sender: 'customer', text,
    })),
  })
  const cases = [
    ['PW-FF-CONDITIONAL', ['Book a service on 28 January afternoon, but only if the insurance covers the repair.'], null, false],
    ['PW-FF-DEFERRED', ['28 January dopahar service book kar do.', 'Abhi hold mat karna jab tak main confirm na karun.'], null, false],
    ['PW-FF-DECLINED', ['Mujhe service nahi karwani, 28 January dopahar.'], null, false],
    ['PW-FF-ANGRY', ['This is bloody ridiculous, the bill is wrong again. I will write about you on every review site.'], null, true],
    ['PW-FF-VERIFIED', ['Please book a service on 28 January afternoon.'], 'S0128A', false],
  ] as const
  for (const [id, texts, slot, escalate] of cases) {
    const before = await mockTickets(page)
    await attach(page, turns(id, [...texts]))
    const { run } = await submit(page)
    const detail = await current(page, run.id)
    expect(detail.ticket.customer_id).toBe('C0001')
    expect(detail.ticket.booking.slot_id).toBe(slot)
    expect(detail.confirmed_slot).toEqual(slot ? { date: '2027-01-28', window: 'afternoon' } : null)
    expect(detail.ticket.escalation.escalate).toBe(escalate)
    const after = await mockTickets(page)
    if (before && after) {
      expect(after).toHaveLength(before.length + 1)
      expect(after.at(-1)?.slot_id ?? null).toBe(slot)
    }
  }
})
