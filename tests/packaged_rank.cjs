// Run with Node.js on the engine.js extracted from the offline Studio archive.
const fs = require('node:fs'), path = require('node:path')
const { createHash } = require('node:crypto'), { inflateSync } = require('node:zlib')
const assert = require('node:assert/strict')
const hash = data => createHash('sha256').update(data).digest('hex')
const file = path.join(__dirname, 'preview-rank.b64')
const suite = JSON.parse(inflateSync(Buffer.from(fs.readFileSync(file, 'utf8'), 'base64')))
global.window = global
require(path.resolve(process.argv[2]))
async function main() {
  let passed = 0, histories = 0
  for (const [name, steps] of suite) {
    if (!name.startsWith('rank-projection-')) continue
    histories++
    let image = new Uint8Array()
    for (const [sql, stdout, stderr, status, db, , flags] of steps) {
      assert.equal(flags.length, 0)
      const r = await bloodliteRun(sql, image, { mode: 0, headers: false })
      image = r.image || image
      assert.deepEqual([hash(r.out), hash(r.err), r.code, hash(image)], [stdout, stderr, status, db], name)
      passed++
    }
  }
  assert.deepEqual([histories, passed], [96, 288])
  console.log({histories, passed})
}
main().catch(e => { console.error(e); process.exitCode = 1 })
