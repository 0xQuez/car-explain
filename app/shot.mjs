import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
const logs = []
p.on('console', m => logs.push(m.type() + ': ' + m.text()))
p.on('pageerror', e => logs.push('PAGEERROR: ' + e.message))
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(7000)
console.log('car:', JSON.stringify(await p.evaluate(() => window.__car || null)))
console.log('canvas:', await p.evaluate(() => document.querySelectorAll('canvas').length))
console.log('hotspots:', await p.evaluate(() => document.querySelectorAll('.hotspot').length))
console.log('logs:', logs.slice(0, 6).join(' | ') || 'none')
await p.screenshot({ path: '/tmp/shot5.png' })
await b.close()
