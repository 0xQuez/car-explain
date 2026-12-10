import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(5500)
// hover the front wheel and read what the raycaster claims
await p.mouse.move(762, 560); await p.waitForTimeout(600)
console.log('hover sys:', await p.evaluate(() => document.querySelector('canvas').dataset.sys ?? 'none'))
await p.screenshot({ path: '/tmp/s-hover.png' })
await p.getByRole('button', { name: 'Cockpit' }).click()
await p.waitForTimeout(3500)
await p.screenshot({ path: '/tmp/s-cockpit.png' })
await b.close()
