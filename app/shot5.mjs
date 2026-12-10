import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
const errs = []
p.on('pageerror', e => errs.push(e.message))
p.on('console', m => { if (m.type() === 'error') errs.push(m.text()) })
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(6000)
await p.screenshot({ path: '/tmp/s-default.png' })

await p.getByRole('button', { name: 'Hood' }).click()
await p.waitForTimeout(2500)
await p.screenshot({ path: '/tmp/s-hood.png' })

await p.getByRole('button', { name: 'Cockpit' }).click()
await p.waitForTimeout(3000)
await p.screenshot({ path: '/tmp/s-cockpit.png' })
console.log('cockpit btn now:', await p.locator('.tools button[data-on="true"]').allInnerTexts())

await p.keyboard.press('Escape')
await p.waitForTimeout(2500)
await p.mouse.move(625, 545); await p.waitForTimeout(700)
await p.screenshot({ path: '/tmp/s-hover.png' })
console.log('errors:', errs.slice(0, 4).join(' | ') || 'none')
await b.close()
