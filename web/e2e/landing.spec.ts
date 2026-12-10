import { expect, test, type Page } from '@playwright/test'

const brands = ['Tata', 'Bajaj', 'Chetak', 'KTM', 'Royal Enfield', 'Ather', 'Nissan', 'Ashok Leyland']
const mainNav = (page: Page) => page.getByRole('navigation', { name: 'Main navigation' })
const marquee = (page: Page) => page.getByRole('region', { name: 'Dealership brands on Trackaroo' })
const outcome = (page: Page) => page.locator('#scenario-outcome')

async function expectAnchor(page: Page, id: string) {
  await expect(page).toHaveURL(new RegExp(`#${id}$`))
  await expect.poll(() => page.locator(`#${id}`).evaluate(node => {
    const offset = document.querySelector('header')!.getBoundingClientRect().bottom
    return Math.abs(node.getBoundingClientRect().top - offset)
  })).toBeLessThan(3)
}

test('renders the approved sections and responsive hero without local asset errors', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('requestfailed', request => { if (request.url().startsWith('http://127.0.0.1')) errors.push(request.url()) })
  page.on('response', response => {
    if (response.url().startsWith('http://127.0.0.1') && response.status() >= 400) errors.push(response.url())
  })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Every service\s+conversation\.\s+Accounted for\./i)

  for (const heading of [
    /One conversation.*One clear next step/i, /Less chasing.*More servicing/i,
    /Different languages.*Same understanding/i, /The right call.*Always yours/i,
    /Powerful intelligence.*Simple to use/i, /Dealership conversations.*that move forward/i,
  ]) await expect(page.getByRole('heading', { name: heading })).toBeVisible()

  const hero = page.getByRole('region', { name: /Every service conversation/i })
  const heroTitle = hero.getByRole('heading', { level: 1 })
  const cta = hero.getByRole('link', { name: 'Open advisor cockpit' })
  const secondCta = hero.getByRole('link', { name: 'See how it works' })
  const car = hero.getByRole('img', { name: /Black sports car in a dark studio/ })

  for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [1280, 720], [768, 1024], [390, 844], [360, 800]]) {
    await page.setViewportSize({ width, height })
    const box = (await heroTitle.boundingBox())!
    const primary = (await cta.boundingBox())!
    const secondary = (await secondCta.boundingBox())!
    const nav = (await mainNav(page).boundingBox())!
    expect(box.y).toBeGreaterThan(nav.y + nav.height)
    expect(box.y + box.height).toBeLessThan(primary.y)
    expect(primary.x + primary.width <= secondary.x || primary.y + primary.height <= secondary.y).toBe(true)
    expect(secondary.x + secondary.width).toBeLessThanOrEqual(width)
    if (width <= 900) expect(primary.y + primary.height).toBeLessThanOrEqual((await car.boundingBox())!.y + 6)
    // No horizontal overflow. A classic (headed) scrollbar narrows the visible area, so compare
    // against clientWidth rather than the window width.
    expect(await page.evaluate(() => {
      const root = document.documentElement
      return root.scrollWidth <= root.clientWidth && root.clientWidth <= innerWidth
    })).toBe(true)
  }
  const floor = page.getByRole('img', { name: /SUV parked beside a lift/ })
  await floor.scrollIntoViewIfNeeded()
  await expect.poll(() => floor.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
  const orbit = page.getByRole('img', { name: /orbital tracks/ })
  await orbit.scrollIntoViewIfNeeded()
  await expect.poll(() => orbit.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
  expect(await floor.evaluate(image => {
    const frame = getComputedStyle(image.parentElement!)
    return [frame.borderTopColor, frame.borderRightColor, frame.borderBottomColor, frame.borderLeftColor]
  })).toEqual(Array(4).fill('rgb(118, 220, 235)'))
  expect(errors).toEqual([])
})

test('anchors preserve history and scenario and language controls never write to the workspace', async ({ page }) => {
  const writes: string[] = []
  page.on('request', request => { if (new URL(request.url()).pathname.startsWith('/api/')) writes.push(request.method()) })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.getByRole('link', { name: 'See how it works' }).click()
  await expectAnchor(page, 'how-it-works')
  await expect(outcome(page)).toContainText('Thursday afternoon')
  const urgent = page.getByRole('button', { name: /Urgent concern/ })
  await urgent.focus()
  await page.keyboard.press('Enter')
  await expect(urgent).toHaveAttribute('aria-pressed', 'true')
  await expect(outcome(page)).toContainText('Needs manager’s attention')
  await page.getByRole('button', { name: /Sales opportunity/ }).click()
  await expect(outcome(page)).toContainText('Vehicle exchange')

  await mainNav(page).getByRole('link', { name: 'Capabilities' }).click()
  await expectAnchor(page, 'capabilities')
  await page.goBack()
  await expectAnchor(page, 'how-it-works')
  await page.goForward()
  await expectAnchor(page, 'capabilities')

  const language = page.locator('#language-example')
  await page.getByRole('button', { name: 'Hindi', exact: true }).click()
  await expect(language.locator('blockquote')).toHaveAttribute('lang', 'hi')
  await expect(language).toContainText('गुरुवार दोपहर की सर्विस बुक कर दीजिए।')
  await page.getByRole('button', { name: 'Hinglish', exact: true }).click()
  await expect(language).toContainText('Thursday dopahar service book kar do.')
  await page.getByRole('button', { name: 'English', exact: true }).click()
  await expect(language).toContainText('Book my service for Thursday afternoon.')
  await expect(page.getByText('Send to manager', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Send to manager' })).toHaveCount(0)
  expect(writes).toEqual([])
  expect(await page.evaluate(() => sessionStorage.getItem('bayline.workspace'))).toBeNull()
})

test('marquee moves left, wraps at one sequence, and can be paused', async ({ page }) => {
  await page.goto('/')
  const region = marquee(page)
  await region.scrollIntoViewIfNeeded()
  await expect(region.getByRole('img')).toHaveCount(8)
  expect(await region.getByRole('img').evaluateAll(images => images.map(img => img.getAttribute('alt')))).toEqual(brands)

  const track = region.locator('ul').first().locator('..')
  const readX = () => track.evaluate(el => new DOMMatrixReadOnly(getComputedStyle(el).transform).m41)
  await expect.poll(readX).toBeLessThan(-2)
  const start = await readX()
  await expect.poll(readX).toBeLessThan(start - 12)

  const boundary = await track.evaluate(el => {
    const animation = el.getAnimations()[0]
    const first = el.children[0]
    const duplicate = el.children[1]
    animation.pause()
    const duration = animation.effect!.getComputedTiming().duration as number
    animation.currentTime = duration - 20
    const before = duplicate.getBoundingClientRect().left
    animation.currentTime = duration + 20
    const after = first.getBoundingClientRect().left
    animation.play()
    return { movement: after - before, speed: first.getBoundingClientRect().width / (duration / 1000) }
  })
  expect(boundary.movement).toBeCloseTo(-1.84, 1)
  expect(boundary.speed).toBeCloseTo(46, 2)

  const pause = region.getByRole('button', { name: 'Pause motion' })
  await pause.click()
  await expect(pause).toHaveAttribute('aria-pressed', 'true')
  await expect(track).toHaveCSS('animation-play-state', 'paused')
  await pause.click()
  await page.mouse.move(0, 0)
  await expect(track).toHaveCSS('animation-play-state', 'running')
  await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' }))
  await expect(track).toHaveCSS('animation-play-state', 'paused')
})

test('scenario cycles in view and a manual choice holds', async ({ page }) => {
  await page.goto('/#how-it-works')
  await expect(outcome(page)).toContainText('Thursday afternoon')
  await expect(outcome(page)).toContainText('Needs manager’s attention', { timeout: 7500 })
  await page.getByRole('button', { name: /Service request/ }).click()
  await page.waitForTimeout(5100)
  await expect(outcome(page)).toContainText('Thursday afternoon')
})

test('scene entrances wait for their content and respect live motion changes', async ({ page }) => {
  await page.goto('/')
  const workflowHeading = page.getByRole('heading', { name: /One conversation.*One clear next step/i })
  const preview = page.locator('[data-reveal]').filter({ has: page.getByRole('heading', { name: 'Ticket details' }) })
  const progress = mainNav(page).locator('..').locator('span[aria-hidden="true"]').last()
  const readProgress = () => progress.evaluate(element => new DOMMatrixReadOnly(getComputedStyle(element).transform).a)

  await expect(workflowHeading.locator('..')).not.toHaveAttribute('data-revealed', '')
  await expect(preview).not.toHaveAttribute('data-revealed', '')
  await mainNav(page).getByRole('link', { name: 'How it works' }).click()
  await expectAnchor(page, 'how-it-works')
  await expect(workflowHeading.locator('..')).toHaveAttribute('data-revealed', '')
  await expect(workflowHeading).not.toHaveCSS('animation-name', 'none')
  await expect.poll(readProgress).toBeGreaterThan(.1)

  await preview.scrollIntoViewIfNeeded()
  await expect(preview).toHaveAttribute('data-revealed', '')
  await expect(preview).not.toHaveCSS('animation-name', 'none')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(preview).toHaveCSS('animation-name', 'none')
  await expect(workflowHeading).toHaveCSS('animation-name', 'none')
  await expect.poll(readProgress).toBe(0)
  await expect(preview.getByRole('heading', { name: 'Ticket details' })).toBeVisible()
})

test('reduced motion keeps the marquee static and mobile navigation is keyboard accessible', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  const track = marquee(page).locator('ul').first().locator('..')
  await expect(track).toHaveCSS('animation-name', 'none')
  await expect(marquee(page).getByRole('img')).toHaveCount(8)
  await expect(marquee(page).getByRole('button', { name: 'Pause motion' })).toBeHidden()
  await expect(page.locator('html')).toHaveCSS('scroll-behavior', 'auto')
  const menu = mainNav(page).getByRole('button', { name: 'Section navigation' })
  await expect(mainNav(page).getByRole('link', { name: 'Explore cockpit' })).toBeVisible()
  await menu.focus()
  await page.keyboard.press('Enter')
  await expect(menu).toHaveAttribute('aria-expanded', 'true')
  await expect(mainNav(page).getByRole('link', { name: 'How it works' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(menu).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  await expectAnchor(page, 'capabilities')
  await expect(menu).toHaveAttribute('aria-expanded', 'false')

  await mainNav(page).getByRole('link', { name: 'Explore cockpit' }).click()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByText('No conversations yet')).toBeVisible()
  await page.reload()
  await expect(page.getByText('No conversations yet')).toBeVisible()
  await page.goBack()
  await expectAnchor(page, 'capabilities')
  await page.goForward()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByText('No conversations yet')).toBeVisible()
})
