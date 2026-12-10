import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(5500)
await p.getByRole('button', { name: 'Cockpit' }).click()
await p.waitForTimeout(3500)
await p.screenshot({ path: '/tmp/s-cockpit.png' })
// look left with a drag
await p.mouse.move(720, 450); await p.mouse.down(); await p.mouse.move(880, 450, { steps: 20 }); await p.mouse.up()
await p.waitForTimeout(1200)
await p.screenshot({ path: '/tmp/s-cockpit-left.png' })
await b.close()
