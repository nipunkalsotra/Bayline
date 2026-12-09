import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'
import { type CaseDetail, type Run, type Session } from '../src/workspace'

const booking = fileURLToPath(new URL('./threads/booking.json', import.meta.url))
const urgent = fileURLToPath(new URL('./threads/urgent.json', import.meta.url))
const ready = (page: Page) => expect(page.getByText('Ready', { exact: true })).toBeVisible()
const file = (page: Page) => page.getByLabel('Thread JSON file')
const queue = (page: Page) => page.getByRole('region', { name: 'Service queue' })
const rows = (page: Page) => queue(page).getByRole('list', { name: 'Conversations' }).getByRole('listitem')

async function auth(page: Page) {
  await page.waitForFunction(() => sessionStorage.getItem('bayline.workspace'))
  const session: Session = await page.evaluate(() => JSON.parse(sessionStorage.getItem('bayline.workspace')!))
  return { Authorization: `Bearer ${session.token}` }
}

async function importCase(page: Page, path: string) {
  const reply = page.waitForResponse(response => response.url().endsWith('/api/threads'))
  await file(page).setInputFiles(path)
  const accepted = await reply
  expect(accepted.status()).toBe(202)
  await expect(page.getByText('Thread processed. Case ready.')).toBeVisible()
}

async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
}

test('landing opens an empty workspace and signed-out direct navigation also works', async ({ page, browser, baseURL }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Every service conversation\. accounted for\./i })).toBeVisible()
  const heroCar = page.getByRole('img', { name: /Black sports car in a dark studio/ })
  await expect(heroCar).toBeVisible()
  expect(await heroCar.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0)
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'How it works' }).click()
  await expect(page).toHaveURL(/#how-it-works$/)
  await expect(page.getByRole('heading', { name: /One conversation\. One clear next step\./i })).toBeVisible()
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Explore cockpit' }).click()
  await expect(page).toHaveURL(/\/app$/)
  await ready(page)
  await expect(queue(page).getByText('No conversations yet')).toBeVisible()
  expect(await page.request.get('/api/tickets').then(reply => reply.status())).toBe(401)

  const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 } })
  const direct = await context.newPage()
  await direct.goto('/')
  await noOverflow(direct)
  await direct.goto('/app')
  await ready(direct)
  await expect(queue(direct).getByText('No conversations yet')).toBeVisible()
  await noOverflow(direct)
  await context.close()
})

test('real import recovers a lost response, retains timings and records a manager handoff', async ({ page, browser, baseURL }) => {
  await page.goto('/app')
  await ready(page)
  let interruptedRun: Run | undefined
  await page.route('**/api/threads', async route => {
    const accepted = await route.fetch()
    expect(accepted.status()).toBe(202)
    interruptedRun = await accepted.json()
    await route.abort()
  }, { times: 1 })

  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('banner').getByRole('button', { name: 'Import thread' }).click()
  await (await chooser).setFiles(booking)
  await expect(page.getByRole('alert')).toContainText('Connection interrupted')
  expect(interruptedRun?.state).toBe('queued')
  const response = page.waitForResponse(res => res.url().endsWith('/api/threads'))
  await page.getByRole('button', { name: 'Retry import' }).click()
  expect((await response).status()).toBe(202)
  await expect(page.getByText(/^(Queued|Processing)$/)).toBeVisible()
  const attachedId = await page.evaluate(() => sessionStorage.getItem('bayline.active-run'))
  expect(attachedId).toBe(interruptedRun?.id)
  await expect(page.getByText('Thread processed. Case ready.')).toBeVisible()
  await expect(rows(page)).toHaveCount(1)

  const details = page.getByRole('complementary', { name: 'Ticket details' })
  await expect(details.getByText(/^Confirmed · T/)).toBeVisible()
  await expect(page.getByText('Voice transcript', { exact: true })).toBeVisible()
  await expect(page.getByText('<b>Forwarded notice</b>', { exact: true })).toBeVisible()
  await details.getByRole('button', { name: /Why this slot\?/ }).click()
  await expect(page.locator('mark')).toHaveText('Thursday dopahar kar do')
  await expect(page.locator('mark')).toBeInViewport()
  await details.getByRole('button', { name: /Sales lead.*Purani/ }).click()
  await expect(page.locator('mark')).toHaveText('Purani gaadi exchange mein kitna milega?')
  await expect(details.getByText('0 model calls')).toBeVisible()
  await expect(details.getByText('Prompt 0 · Completion 0 tokens')).toBeVisible()
  const processing = details.getByTestId('processing-time')
  const measured = await processing.textContent()
  expect(measured).toMatch(/^[\d.]+ (ms|s)$/)
  await details.getByText('Tool timings', { exact: true }).click()
  await expect(details.getByText(/Create ticket · attempt 1/)).toBeVisible()
  await expect(details.getByText('Queue wait', { exact: true })).toBeVisible()

  await details.getByRole('button', { name: 'Hand over', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Manager handoff recorded' })).toBeVisible()
  await expect(details.getByRole('button', { name: 'Manager review recorded' })).toBeDisabled()
  await expect(details.getByRole('list', { name: 'Action history' }).getByText('Manager handoff recorded')).toBeAttached()
  await expect(rows(page).first()).toContainText('Manager review')
  const headers = await auth(page)
  const saved: Run = await (await page.request.get(`/api/runs/${attachedId}`, { headers })).json()
  expect(saved.state).toBe('completed')
  const ticketPath = `/api/tickets/${saved.ticket_id}`
  const original: CaseDetail = await (await page.request.get(ticketPath, { headers })).json()
  expect(original.timings.total_ms).toBeGreaterThan(0)
  expect(original.handoffs).toHaveLength(1)

  await page.reload()
  await ready(page)
  await expect(rows(page)).toHaveCount(1)
  await expect(processing).toHaveText(measured!)
  await queue(page).getByRole('button', { name: 'Sales leads', exact: true }).click()
  await expect(rows(page)).toHaveCount(1)
  const search = queue(page).getByRole('searchbox')
  await search.fill(original.receipt_id!)
  await expect(rows(page)).toHaveCount(1)
  await search.fill('no matching vehicle')
  await expect(queue(page).getByText('No matching cases')).toBeVisible()
  await queue(page).getByRole('button', { name: 'Clear filters' }).click()

  const repeatReply = page.waitForResponse(res => res.url().endsWith('/api/threads'))
  await file(page).setInputFiles(booking)
  const repeat = await repeatReply
  expect(repeat.status()).toBe(200)
  const duplicate: Run = await (await page.request.post('/api/threads', {
    headers,
    data: original.source,
  })).json()
  expect(duplicate.id).toBe(saved.id)
  expect(duplicate.result?.timings).toEqual(original.timings)
  await expect(page.getByText('Thread already imported. Showing the original case.')).toBeVisible()
  await expect(rows(page)).toHaveCount(1)
  await expect(processing).toHaveText(measured!)

  const other = await browser.newContext({ baseURL })
  const signedOut = await other.newPage()
  await signedOut.goto('/app')
  await ready(signedOut)
  await expect(queue(signedOut).getByText('No conversations yet')).toBeVisible()
  const differentAuth = await auth(signedOut)
  for (const path of [ticketPath, `/api/runs/${saved.id}`]) {
    expect(await signedOut.request.get(path, { headers: differentAuth }).then(r => r.status())).toBe(404)
  }
  await other.close()
})

test('390px mobile queue, keyboard navigation, details focus, and exact escalation evidence', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/app')
  await ready(page)
  await file(page).setInputFiles({ name: 'invalid.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  await expect(page.getByRole('alert')).toContainText('starter thread schema')
  await expect(queue(page).getByText('No conversations yet')).toBeVisible()

  await importCase(page, booking)
  await expect(page.getByRole('button', { name: 'Details', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Back to queue' }).click()
  await importCase(page, urgent)
  await expect(page.getByRole('button', { name: 'Details', exact: true })).toBeVisible()
  await noOverflow(page)
  await page.getByRole('button', { name: 'Back to queue' }).click()
  await expect(rows(page)).toHaveCount(2)
  const first = rows(page).first().getByRole('button')
  const second = rows(page).last().getByRole('button')
  await expect(first).toContainText('Escalated')
  await expect(first).toBeFocused()
  await page.keyboard.press('ArrowDown')
  await expect(second).toBeFocused()
  expect(await second.evaluate(node => getComputedStyle(node).outlineStyle)).toBe('solid')
  await page.keyboard.press('ArrowUp')
  await expect(first).toBeFocused()
  await page.keyboard.press('Enter')

  const detailsButton = page.getByRole('button', { name: 'Details', exact: true })
  await expect(detailsButton).toBeVisible()
  await detailsButton.focus()
  await page.keyboard.press('Enter')
  const panel = page.getByRole('dialog', { name: 'Ticket details' })
  await expect(panel).toBeVisible()
  await expect(panel.getByRole('button', { name: 'Send to sales' })).toBeDisabled()
  await noOverflow(page)
  await page.keyboard.press('Escape')
  await expect(panel).toBeHidden()
  await expect(detailsButton).toBeFocused()

  await detailsButton.click()
  await panel.getByRole('button', { name: /Escalation.*brakes failed/ }).click()
  await expect(panel).toBeHidden()
  await expect(page.locator('mark')).toHaveText('The brakes failed, it is unsafe to drive.')
  await expect(page.locator('mark')).toBeInViewport()
  await noOverflow(page)

  await page.setViewportSize({ width: 900, height: 800 })
  await expect(queue(page)).toBeVisible()
  await detailsButton.click()
  await expect(panel).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(detailsButton).toBeFocused()
})

test('an expired browser session opens an empty workspace', async ({ page }) => {
  await page.goto('/app')
  await ready(page)
  const initial = await auth(page)
  await page.evaluate(() => {
    const current = JSON.parse(sessionStorage.getItem('bayline.workspace')!)
    sessionStorage.setItem('bayline.workspace', JSON.stringify({ ...current, expires_at: '2020-01-01T00:00:00Z' }))
  })
  await page.reload()
  await expect(page.getByText('Previous workspace session expired. Your new workspace starts empty.')).toBeVisible()
  await ready(page)
  await expect(queue(page).getByText('No conversations yet')).toBeVisible()
  expect((await auth(page)).Authorization !== initial.Authorization).toBe(true)
})
