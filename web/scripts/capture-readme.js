import { strict as assert } from 'node:assert'
import { spawnSync } from 'node:child_process'
import { cp, mkdir, mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium, expect } from '@playwright/test'

const assets = fileURLToPath(new URL('../../docs/assets/readme/', import.meta.url))
const baseURL = loopback('BAYLINE_WEB_URL', 'http://127.0.0.1:5173')
const mockURL = loopback('BAYLINE_MOCK_URL', 'http://127.0.0.1:8081')
const landingURL = new URL(process.env.BAYLINE_LANDING_URL || baseURL)
assert.ok(landingURL.origin === baseURL || landingURL.origin === 'https://bayline-alpha.vercel.app')
const work = await mkdtemp(join(tmpdir(), 'bayline-media-'))
const output = join(work, 'assets')
const viewport = { width: 1440, height: 900 }

function loopback(key, fallback) {
  const url = new URL(process.env[key] ?? fallback)
  assert.equal(url.hostname, '127.0.0.1', `${key} must use the disposable local stack`)
  assert.equal(url.protocol, 'http:')
  return url.origin
}

function ffmpeg(...args) {
  const result = spawnSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', ...args], { stdio: 'inherit' })
  if (result.error) throw result.error
  assert.equal(result.status, 0, 'ffmpeg failed')
}

function leadingBlankSeconds(path) {
  const result = spawnSync('ffmpeg', ['-hide_banner', '-i', path, '-t', '6', '-an',
    '-vf', 'negate,blackdetect=d=0.1:pix_th=0.03:pic_th=0.97', '-f', 'null', '-'], { encoding: 'utf8' })
  if (result.error) throw result.error
  assert.equal(result.status, 0, 'failed to inspect the recording')
  // Chromium starts its recording on a white page while navigation is in flight.
  return result.stderr.match(/black_start:0 black_end:([\d.]+)/)?.[1] ?? '0'
}

async function captureBanner(browser) {
  const page = await browser.newPage({ viewport: { width: 1120, height: 276 } })
  const wordmark = await readFile(new URL('../public/brand/bayline-horizontal-dark.svg', import.meta.url))
  const geist = await readFile(new URL('../node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2', import.meta.url))
  await page.setContent(`<!doctype html><html lang="en"><meta charset="utf-8"><style>
    @font-face { font-family: Geist; src: url(data:font/woff2;base64,${geist.toString('base64')}); }
    * { box-sizing: border-box; }
    body { margin: 0; background: #101418; color: #f5f1e8; font-family: Geist, sans-serif; }
    main {
      position: relative; isolation: isolate; overflow: hidden; height: 100vh;
      display: grid; place-content: center; justify-items: center; gap: 12px;
      border: 1px solid #2b3237; border-radius: 16px;
      background: radial-gradient(ellipse at 12% 98%, #112a31, transparent 46%),
        radial-gradient(ellipse at 87% 0%, #322819, transparent 41%), #101418;
    }
    main::before {
      content: ''; position: absolute; inset: 0; z-index: -1;
      background: repeating-linear-gradient(108deg, transparent 0 45px, #ffffff0c 46px, transparent 47px 89px);
      mask-image: linear-gradient(90deg, #000, transparent 43% 57%, #000);
    }
    img { width: 372px; }
    p { margin: 0; font-size: 30px; font-weight: 450; letter-spacing: -.025em; color: #e0ded4; }
    .rail { position: absolute; width: 28%; height: 1px; background: linear-gradient(90deg, #76dceb00, #76dceb70); bottom: 36px; left: 0; }
    .rail + .rail { bottom: auto; top: 36px; left: auto; right: 0; transform: scaleX(-1); background: linear-gradient(90deg, #d2ad5400, #d2ad5480); }
    .pulse {
      position: absolute; top: -1px; width: 82px; height: 3px; z-index: 1;
      border-radius: 3px; background: linear-gradient(90deg, transparent, #d6fbff);
      box-shadow: 4px 0 14px #76dceb88; opacity: 0;
    }
    .rail + .rail .pulse { background: linear-gradient(90deg, transparent, #ffe3a0); box-shadow: 4px 0 14px #d2ad5488; }
  </style><main>
    <div class="rail"><div class="pulse"></div></div><div class="rail"><div class="pulse"></div></div>
    <img src="data:image/svg+xml;base64,${wordmark.toString('base64')}" alt="Bayline">
    <p>Every service conversation. Accounted for.</p>
  </main></html>`)
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: join(output, 'banner.png') })
  for (let frame = 0; frame < 70; frame++) {
    await page.locator('.pulse').evaluateAll((pulses, step) => {
      pulses.forEach((pulse, index) => {
        const progress = Math.min(1, Math.max(0, (step - index * 5 - 5) / 34))
        pulse.style.opacity = Math.sin(progress * Math.PI).toFixed(3)
        pulse.style.transform = `translateX(${progress * 314 - 82}px)`
      })
    }, frame)
    await page.screenshot({ path: join(work, `banner-${String(frame).padStart(3, '0')}.png`) })
  }
  await page.close()
  ffmpeg('-framerate', '20', '-i', join(work, 'banner-%03d.png'),
    '-lavfi', 'split[a][b];[a]palettegen=max_colors=192[p];[b][p]paletteuse=dither=bayer:bayer_scale=4',
    '-loop', '2', join(output, 'banner.gif'))
}

async function capture(browser, name, walkthrough) {
  const context = await browser.newContext({
    baseURL, viewport, reducedMotion: name === 'cockpit' ? 'reduce' : 'no-preference',
    recordVideo: { dir: work, size: viewport },
  })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('requestfailed', request => {
    if (request.failure()?.errorText !== 'net::ERR_ABORTED') errors.push(new URL(request.url()).pathname)
  })
  page.on('response', response => { if (response.status() >= 400) errors.push(new URL(response.url()).pathname) })
  // Playwright's video omits the system cursor. A small ring locates browser interactions.
  await page.addInitScript(() => {
    const ring = document.createElement('div')
    ring.setAttribute('aria-hidden', 'true')
    ring.style.cssText = 'display:none;position:fixed;z-index:2147483647;pointer-events:none;' +
      'width:19px;height:19px;border-radius:50%;border:2px solid #d2ad54;' +
      'box-shadow:0 0 0 1px #15181b, inset 0 0 0 1px #15181b;translate:-50% -50%;'
    document.addEventListener('DOMContentLoaded', () => document.body.append(ring), { once: true })
    window.addEventListener('pointermove', event => {
      ring.style.display = 'block'
      ring.style.left = `${event.clientX}px`
      ring.style.top = `${event.clientY}px`
    })
    window.addEventListener('pointerdown', () => {
      ring.animate([{ scale: '1.5' }, { scale: '1' }], { duration: 250 })
    })
  })
  const video = page.video()
  try {
    await walkthrough(page)
    assert.deepEqual(errors, [], `${name}: browser errors`)
  } finally {
    await context.close()
  }
  const raw = await video.path()
  const mp4 = join(output, `${name}.mp4`)
  ffmpeg('-ss', leadingBlankSeconds(raw), '-i', raw, '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', mp4)
  ffmpeg('-f', 'image2', '-loop', '1', '-framerate', '8', '-t', '1.25', '-i', join(output, `${name}.webp`),
    '-i', mp4, '-an', '-c:v', 'libwebp_anim', '-filter_complex',
    '[0:v]scale=1120:-2:flags=lanczos,setsar=1[still];' +
    '[1:v]fps=8,scale=1120:-2:flags=lanczos,setsar=1[video];[still][video]concat=n=2:v=1:a=0',
    '-quality', '69', '-compression_level', '5', '-loop', '0', join(output, `${name}-preview.webp`))
  console.log(`${name}: zero browser errors`)
}

async function still(page, name) {
  const path = join(work, `${name}.png`)
  await page.screenshot({ path })
  ffmpeg('-i', path, '-frames:v', '1', '-c:v', 'libwebp', '-quality', '88', join(output, `${name}.webp`))
}

async function landing(page) {
  const writes = []
  await page.route('**/*', route => {
    const request = route.request()
    if (['GET', 'HEAD'].includes(request.method())) return route.continue()
    writes.push(new URL(request.url()).pathname)
    return route.abort()
  })
  await page.goto(new URL('/', landingURL).href)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Every service\s+conversation\.\s+Accounted for\./i)
  await page.waitForTimeout(2100)
  await still(page, 'landing')
  await page.getByRole('link', { name: 'See how it works', exact: true }).click()
  const outcome = page.locator('#scenario-outcome')
  await expect(outcome).toContainText('Thursday afternoon')
  await page.waitForTimeout(1600)
  await page.getByRole('button', { name: /Urgent concern/ }).click()
  await expect(outcome).toContainText('Needs manager’s attention')
  await page.waitForTimeout(1600)
  await page.getByRole('button', { name: /Sales opportunity/ }).click()
  await expect(outcome).toContainText('Vehicle exchange')
  await page.waitForTimeout(1500)
  await scrollScene(page, '#floor-title')
  await page.waitForTimeout(1500)
  const language = page.getByRole('button', { name: 'Hindi', exact: true })
  await scrollScene(page, '#languages-title')
  await page.waitForTimeout(1100)
  await language.click()
  await expect(page.locator('#language-example blockquote')).toHaveAttribute('lang', 'hi')
  await page.waitForTimeout(1800)
  await page.getByRole('button', { name: 'Hinglish', exact: true }).click()
  await expect(page.locator('#language-example')).toContainText('Thursday dopahar service book kar do.')
  await page.waitForTimeout(1700)
  await scrollScene(page, '#oversight-title')
  await page.waitForTimeout(1500)
  await scrollScene(page, '#cockpit-title')
  await page.waitForTimeout(1900)
  assert.equal(await page.evaluate(() => sessionStorage.getItem('bayline.workspace')), null)
  assert.deepEqual(writes, [])
}

async function scrollScene(page, title) {
  await page.locator(title).evaluate(node => node.closest('section').scrollIntoView({ behavior: 'smooth' }))
}

async function importConversation(page, source, label) {
  const trigger = page.getByRole('region', { name: 'Inbox', exact: true }).getByRole('button', { name: 'Import chat', exact: true })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Import customer conversation' })
  const chooser = page.waitForEvent('filechooser')
  await dialog.getByRole('button', { name: 'Choose file', exact: true }).click()
  await (await chooser).setFiles({ name: label, mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(source)) })
  await page.waitForTimeout(700)
  const response = page.waitForResponse(reply => reply.url().endsWith('/api/threads') && reply.request().method() === 'POST')
  await dialog.getByRole('button', { name: 'Import conversation', exact: true }).click()
  const queued = await response
  assert.equal(queued.status(), 202)
  const { id } = await queued.json()
  await expect(page.getByText('Conversation processed. Your case is ready.')).toBeVisible({ timeout: 25_000 })
  const headers = await sessionHeaders(page)
  const run = await getJSON(page, `/api/runs/${id}`, headers)
  assert.equal(run.state, 'completed')
  const detail = await getJSON(page, `/api/tickets/${run.ticket_id}`, headers)
  assert.equal(detail.thread_id, source.thread_id)
  assert.equal(detail.receipt_state, 'confirmed')
  return detail
}

async function sessionHeaders(page) {
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('bayline.workspace')).token)
  return { Authorization: `Bearer ${token}` }
}

async function getJSON(page, url, headers) {
  const response = await page.request.get(url, { headers })
  assert.ok(response.ok(), `GET ${url}: ${response.status()}`)
  return response.json()
}

async function recordHandoff(page, panel, detail, destination) {
  const path = `/api/tickets/${detail.id}/handoffs`
  const response = page.waitForResponse(reply => reply.url().endsWith(path) && reply.request().method() === 'POST')
  await panel.getByRole('button', { name: `Record ${destination} handoff`, exact: true }).click()
  const saved = await response
  assert.ok(saved.ok())
  assert.deepEqual(saved.request().postDataJSON(), { destination })
  const { handoffs } = await saved.json()
  assert.deepEqual(handoffs.map(event => event.destination), [destination])
  await panel.getByRole('tab', { name: 'Activity', exact: true }).click()
  const activity = panel.getByRole('list', { name: 'Recorded case activity' })
  await expect(activity).toContainText(`${destination === 'manager' ? 'Manager' : 'Sales'} handoff recorded`)
  await page.waitForTimeout(1600)
}

async function cockpit(page) {
  const health = await getJSON(page, '/healthz')
  assert.deepEqual(health, { status: 'ok', mode: 'rules-only', workspace: true, mock_tools: true })
  const before = await getJSON(page, `${mockURL}/admin/tickets`)
  assert.equal(before.tickets.length, 0, 'Start a fresh disposable mock before recording')
  const booking = JSON.parse(await readFile(new URL('../e2e/threads/booking.json', import.meta.url), 'utf8'))
  const urgent = JSON.parse(await readFile(new URL('../e2e/threads/urgent.json', import.meta.url), 'utf8'))
  booking.thread_id = 'README-BOOKING'
  urgent.thread_id = 'README-SAFETY'
  const awaiting = {
    ...booking, thread_id: 'README-AWAITING',
    messages: [{ ...booking.messages[0], text: 'Please book my car for routine service on Sunday morning.' }],
  }

  await page.goto('/app')
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  await expect(page.getByText('No conversations yet')).toBeVisible()
  await page.waitForTimeout(850)
  const panel = page.getByRole('complementary', { name: 'Ticket details' })
  const booked = await importConversation(page, booking, 'service-and-trade-in.json')
  assert.equal(booked.booking_status, 'booked')
  assert.equal(booked.ticket.sales_lead.interest, 'exchange')
  const bookingSource = panel.getByRole('button', { name: /Show original message:.*Thursday/ })
  await bookingSource.scrollIntoViewIfNeeded()
  await bookingSource.click()
  await expect(page.locator('mark')).toHaveText('Thursday dopahar kar do')
  await expect(page.locator('mark')).toBeInViewport()
  await still(page, 'cockpit')
  await page.waitForTimeout(1800)
  const leadSource = panel.getByRole('button', { name: /Show original message:.*Purani/ })
  await leadSource.scrollIntoViewIfNeeded()
  await leadSource.click()
  await expect(page.locator('mark')).toHaveText('Purani gaadi exchange mein kitna milega?')
  await page.waitForTimeout(1150)
  await recordHandoff(page, panel, booked, 'sales')

  const open = await importConversation(page, awaiting, 'unavailable-window.json')
  assert.equal(open.booking_status, 'awaiting_customer')
  assert.equal(open.booking_reason, 'slot_unavailable')
  const waiting = panel.getByText('Appointment not confirmed', { exact: true })
  await waiting.scrollIntoViewIfNeeded()
  await expect(waiting).toBeInViewport()
  await page.waitForTimeout(1900)

  const escalated = await importConversation(page, urgent, 'brake-safety-report.json')
  assert.deepEqual(escalated.ticket.escalation, { escalate: true, reason: 'safety_risk' })
  await panel.getByRole('button', { name: /Show original message:.*brakes failed/ }).click()
  await expect(page.locator('mark')).toHaveText('The brakes failed, it is unsafe to drive.')
  await expect(page.locator('mark')).toBeInViewport()
  await still(page, 'safety-review')
  await page.waitForTimeout(1650)
  await recordHandoff(page, panel, escalated, 'manager')

  const { tickets } = await getJSON(page, `${mockURL}/admin/tickets`)
  assert.equal(tickets.length, 3)
  assert.equal(new Set(tickets.map(ticket => ticket.ticket_id)).size, 3)
  for (const [detail, escalate] of [[booked, false], [open, false], [escalated, true]]) {
    const ticket = tickets.find(row => row.ticket_id === detail.receipt_id)
    assert.ok(ticket, `${detail.thread_id}: receipt missing from the mock ledger`)
    assert.equal(ticket.slot_id, detail.ticket.booking.slot_id)
    assert.equal(ticket.escalate, escalate)
    assert.equal(detail.ticket.usage.llm_calls, 0)
  }
  assert.ok(booked.ticket.booking.slot_id)
  assert.equal(open.ticket.booking.slot_id, null)
  assert.equal(escalated.ticket.booking.slot_id, null)
  const headers = await sessionHeaders(page)
  await page.reload()
  await panel.getByRole('tab', { name: 'Activity', exact: true }).click()
  await expect(panel.getByRole('list', { name: 'Recorded case activity' })).toContainText('Manager handoff recorded')
  for (const [detail, destination] of [[booked, 'sales'], [escalated, 'manager']]) {
    const persisted = await getJSON(page, `/api/tickets/${detail.id}`, headers)
    assert.deepEqual(persisted.handoffs.map(event => event.destination), [destination])
  }
  await page.waitForTimeout(1350)
  console.log('cockpit: three unique matching receipts, one reservation, two saved handoffs, zero model calls')
}

try {
  await mkdir(output)
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH })
  const selection = process.argv.slice(2)
  try {
    if (!selection.length || selection.includes('banner')) await captureBanner(browser)
    if (!selection.length || selection.includes('landing')) await capture(browser, 'landing', landing)
    if (!selection.length || selection.includes('cockpit')) await capture(browser, 'cockpit', cockpit)
  } finally {
    await browser.close()
  }
  await cp(output, assets, { recursive: true })
} finally {
  await rm(work, { recursive: true, force: true })
}
