/* Every system in kb.json carries its own display label (`short`); the app must read it from there.
 * Fails when a system lacks one, or when the app re-declares a label table or casts around the type. */
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (rel) => readFileSync(join(root, rel), 'utf8')
const problems = []

const kb = JSON.parse(read('app/src/data/kb.json'))
for (const sys of kb.systems) {
  if (typeof sys.short !== 'string' || !sys.short.trim()) problems.push(`kb.json: system "${sys.id}" has no non-empty "short"`)
}

for (const file of ['app/src/App.tsx', 'app/src/Showroom.tsx', 'app/src/Chat.tsx']) {
  read(file).split('\n').forEach((line, i) => {
    if (/\bconst\s+SHORT\b/.test(line)) problems.push(`${file}:${i + 1}: hardcoded SHORT label table; read system.short from kb.json`)
    if (/as any\)\.short\b/.test(line)) problems.push(`${file}:${i + 1}: \`as any\` cast around .short; kb.json already types it`)
  })
}

if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log(`ok: ${kb.systems.length} systems, all labelled from kb.json`)
