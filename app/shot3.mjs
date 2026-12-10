import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(6000)
await p.screenshot({ path: '/tmp/a.png' })
// drag upward to drop the camera to a low, near-ground angle
await p.mouse.move(720, 500); await p.mouse.down()
await p.mouse.move(720, 380, { steps: 24 }); await p.mouse.up()
await p.waitForTimeout(1500)
await p.screenshot({ path: '/tmp/low.png' })
await b.close()
