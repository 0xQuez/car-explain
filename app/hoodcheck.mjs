import { chromium } from 'playwright-core'
const b = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 1280, height: 800 } })
await p.goto('http://localhost:5173/', { waitUntil: 'networkidle', timeout: 60000 })
await p.waitForTimeout(4500)
const meas = () => p.evaluate(() => {
  const piv = window.__hoodPivot
  if (!piv) return null
  const min = [1e9,1e9,1e9], max = [-1e9,-1e9,-1e9]
  piv.updateWorldMatrix(true, true)
  piv.traverse((o) => {
    if (!o.isMesh) return
    const g = o.geometry
    if (!g.boundingBox) g.computeBoundingBox()
    const bb = g.boundingBox.clone().applyMatrix4(o.matrixWorld)
    min[0]=Math.min(min[0],bb.min.x); min[1]=Math.min(min[1],bb.min.y); min[2]=Math.min(min[2],bb.min.z)
    max[0]=Math.max(max[0],bb.max.x); max[1]=Math.max(max[1],bb.max.y); max[2]=Math.max(max[2],bb.max.z)
  })
  return { min: min.map(v=>+v.toFixed(2)), max: max.map(v=>+v.toFixed(2)),
           angle: +(piv.userData.angle ?? 0).toFixed(2),
           axis: (piv.userData.axis||[]).toArray?.() ?? piv.userData.axis }
})
console.log('closed:', JSON.stringify(await meas()))
await p.getByRole('button', { name: 'Hood' }).click()
await p.waitForTimeout(2600)
console.log('open  :', JSON.stringify(await meas()))
await p.screenshot({ path: '/tmp/hood-open2.png' })
await b.close()
