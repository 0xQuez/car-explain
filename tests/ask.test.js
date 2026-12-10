/* Contract test for the deployed answer route (api/ask.js).
 * It must honour the `system` the chat sends and return the passage shape Chat.tsx reads.
 * Runs offline: with no NOUS_API_KEY the route answers extractively and never calls the network. */
const test = require('node:test')
const assert = require('node:assert/strict')

delete process.env.NOUS_API_KEY
const handler = require('../api/ask.js')
const kb = require('../app/src/data/kb.json')

async function ask(body) {
  const res = { code: 200, body: null, status(c) { this.code = c; return this }, json(j) { this.body = j } }
  await handler({ method: 'POST', body }, res)
  return res
}

function titlesOf(systemId) {
  const sys = kb.systems.find((s) => s.id === systemId)
  return new Set([`${sys.name} system`, ...sys.parts.map((p) => p.name)])
}

for (const systemId of ['brakes', 'cooling']) {
  test(`a vague question with system=${systemId} leads with that system`, async () => {
    const { body } = await ask({ question: 'What can go wrong?', system: systemId })
    assert.ok(body.passages.length > 0, 'expected passages')
    assert.ok(titlesOf(systemId).has(body.passages[0].title),
      `first passage "${body.passages[0].title}" is not from ${systemId}`)
  })
}

test('brakes and cooling give different answers to the same vague question', async () => {
  const q = 'What can go wrong?'
  const brakes = (await ask({ question: q, system: 'brakes' })).body
  const cooling = (await ask({ question: q, system: 'cooling' })).body
  assert.notDeepEqual(brakes.passages.map((p) => p.title), cooling.passages.map((p) => p.title))
})

test('a question with no word matches still answers from the selected system', async () => {
  const { body } = await ask({ question: 'zzzz', system: 'brakes' })
  assert.equal(body.passages[0].title, 'Brakes system')
})

test('without a system a specific question finds its own part', async () => {
  const { body } = await ask({ question: 'How does the master cylinder work?' })
  assert.ok(body.passages.some((p) => p.title === 'Master cylinder'))
})

test('an unknown system is ignored', async () => {
  const q = 'How does the master cylinder work?'
  const plain = (await ask({ question: q })).body.passages.map((p) => p.title)
  const bogus = (await ask({ question: q, system: 'not-a-system' })).body.passages.map((p) => p.title)
  assert.deepEqual(bogus, plain)
})

test('passages have the shape Chat.tsx reads', async () => {
  const { body } = await ask({ question: 'How does the cooling system work?', system: 'cooling' })
  assert.equal(typeof body.answer, 'string')
  assert.equal(typeof body.mode, 'string')
  assert.equal(typeof body.ms, 'number')
  assert.ok(body.passages.length > 0)
  body.passages.forEach((p, i) => {
    assert.equal(p.n, i + 1)
    for (const key of ['title', 'heading', 'url', 'publisher']) {
      assert.equal(typeof p[key], 'string', `passage.${key} must be a string`)
    }
  })
})

test('an empty question is rejected', async () => {
  assert.equal((await ask({ question: '  ' })).code, 400)
})
