import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'
import { createServer } from '../frontend/node_modules/vite/dist/node/index.js'

const dir = '.superpowers/sdd/2026-12-30-ouki-fanfiction-reader'
const stamp = { revision_id: 'rev', state_version: 0, source_epoch: 1, chapter_revision_id: 'chapter', instruction_ids: [] }
const accepted = { ...stamp, state_version: 1, chapter_revision_id: 'written' }
const first = { seq: 2, kind: 'unverified', text: '灯灭了🌙，她站住。', evidence_ids: [] }
const prose = [
  '船到城下时，最后一盏海灯也灭了。',
  '她从半梦中坐起来。船篷外有人在低低地说话，声音很近，像隔着一张纸。等她掀起帘子，岸边只剩一排淋湿的木桩。',
  '“方才是谁在这里？”',
  '船夫没答。他弯腰收起缆绳，在掌心慢慢盘了三圈，才把绳头递给她。上面打了个双套结。',
  '从前哥哥教她系这个结，总要在末尾多留两寸。说是万一夜里风大，冻僵了手，也好摸黑解开。',
  '她拿拇指量了一下。正好两寸。',
  '岸上的铜铃响了。有人提着一盏没点亮的灯，从石阶尽头一步步走下来。',
]
const events = prose.map((text, i) => ({ kind: 'segment', seq: i + 1, text, evidence_ids: ['e'] }))
const chapters = ['第1章 开篇引子', '第2章 冲突升级'].map((title, i) => ({
  id: 'c' + (i + 1), title, project_id: 'p', order_index: i + 1, status: 'draft', word_count: 0, updated_at: '2026-12-30',
}))
const project = { id: 'p', title: '海灯纪', type: 'fanfiction', source_work: '海灯纪', chapters,
  premise: '守塔人幸存，先查熄灯人再重逢。', project_characters: [], genres: [], tropes: [], state_version: 0 }
const edition = 'a'.repeat(26)

async function test_continue_after_intervention(page, origin) {
  const calls = [], errors = [], starts = [], drafts = [], decisions = [], edits = []
  let draft, action, latest, enabled = true, owner = 'me', savedText, nextRequests = 0
  let firstRead = true, cancelled = false, ambiguous = false
  const button = (name) => page.getByRole('button', { name, exact: true })
  const label = (name) => page.getByLabel(name, { exact: true })
  const shot = async (file) => {
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
    await page.screenshot({ path: dir + '/reader-' + file + '.png' })
  }
  page.on('pageerror', error => errors.push(error.message))
  page.setDefaultTimeout(6000)
  page.setDefaultNavigationTimeout(60000)
  await page.addInitScript(() => localStorage.setItem('sw_token', 'test-token'))
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const path = url.pathname.slice(4), method = req.method()
    const send = (json, status = 200) => route.fulfill({ json, status })
    const conflict = code => send({ error: { details: { code, changes: ['state_version'] } } }, 409)
    calls.push(method + ' ' + path)
    if (path === '/auth/me') return send({ id: owner, email: 'mock@example.test', is_active: true })
    if (path === '/projects/') return send([])
    if (path === '/ai/runtime-settings') return send({ api_key_masked: '****' })
    if (path === '/projects/p') return owner === 'me' ? send(project) : send({}, 404)
    if (path === '/reading/capabilities') return send({ enabled })
    if (path === '/canon/libraries') return send(ambiguous ? ['小说', '动画'].map((name, i) =>
      ({ library_id: 'lib' + i, title: '海灯纪', edition: name, revision_id: i ? 'b'.repeat(26) : edition, status: 'confirmed' })) : [])
    if (path === '/canon/stories') {
      starts.push(req.postDataJSON())
      return send({ project_id: 'p', chapter_id: 'c1', revision_id: 'rev', state_version: 0, lookup_pending: true })
    }
    if (path === '/canon/evidence/e') return send({ title: '海灯纪', edition: '小说', location: '第 3 节', quote: '守塔时要系双套结。' })
    if (path === '/reading/runs') {
      latest = 'r1'
      return send({ run_id: latest })
    }
    if (path === '/reading/projects/p/resume') {
      if (owner !== 'me') return send({}, 404)
      return send(latest ? { run_id: latest, chapter_id: latest === 'r1' ? 'c1' : 'c2',
        visible_seq: draft?.visible_seq ?? 0, draft_version: draft?.draft_version ?? 0 } : null)
    }
    if (path.startsWith('/reading/') && req.headers().authorization !== 'Bearer test-token') errors.push('missing bearer')
    if (path.endsWith('/events')) {
      const batch = path.includes('/r1/') ? [first, first, { kind: 'done', seq: 3 }] : []
      if (path.includes('/r1/') && url.searchParams.get('after') !== '1') errors.push('wrong offset')
      return route.fulfill({ contentType: 'text/event-stream',
        body: batch.map(e => 'id: ' + e.seq + '\r\nevent: ' + e.kind + '\r\ndata: ' + JSON.stringify(e) + '\r\n\r\n').join('') })
    }
    if (path === '/reading/runs/r1') {
      const initial = firstRead
      firstRead = false
      return send({ run_id: 'r1', project_id: 'p', chapter_id: 'c1', status: initial ? 'running' : 'done', stamp, draft, action,
        last_seq: initial ? 1 : 3, events: [{ seq: 1, kind: 'progress' }, ...initial ? [] : [first, { seq: 3, kind: 'done' }]] })
    }
    if (path.endsWith('/draft') && method === 'PUT') {
      const data = req.postDataJSON()
      drafts.push(data)
      draft = { ...data, draft_id: 'd', draft_version: data.draft_version + 1 }
      return send(draft)
    }
    if (path.endsWith('/actions')) {
      const data = req.postDataJSON()
      decisions.push(data)
      if (data.kind === 'continue') {
        savedText = draft?.text
        nextRequests++
        latest = 'r2'
        project.state_version = 1
        chapters[0].plain_text = savedText
        action = { kind: 'continue', stamp: accepted, next_run_id: 'r2', next_chapter_id: 'c2', revision_id: 'written' }
        return send(action)
      }
      if (data.kind === 'undo') {
        latest = 'r1'
        action = { kind: 'undo', stamp: { ...stamp, state_version: 2 } }
        return send(action)
      }
      return conflict('stale_context')
    }
    if (path === '/reading/runs/r2') return send({ run_id: 'r2', project_id: 'p', chapter_id: 'c2', stamp: accepted,
      status: cancelled ? 'cancelled' : 'running', last_seq: events.length, events })
    if (path === '/reading/runs/r2/cancel') {
      cancelled = true
      return send({ status: 'cancelled' })
    }
    if (path === '/chapters/c1' && method === 'PUT') {
      edits.push(req.postDataJSON())
      if (edits.length > 1) return conflict('stale_context')
      await new Promise(resolve => setTimeout(resolve, 500))
      return send({ ...chapters[0], ...edits[0], state_version: 2 })
    }
    return send({})
  })
  await page.goto(origin + '/workspace')
  await page.getByText('项目列表', { exact: true }).waitFor()
  await label('原作名称').fill('海灯纪')
  await label('你的愿望').fill(project.premise)
  await label('从第几节改写').fill('3')
  await button('开始试读').click()
  await page.waitForURL('**/projects/p/read*')
  await page.getByText(first.text, { exact: true }).waitFor()
  assert.equal(starts[0].divergence_at, 3)
  assert.equal(starts[0].canon_cutoff, 3)
  assert.equal(starts[0].revision_id, undefined)
  await page.getByText(/继续读会保存/).first().waitFor()
  await button('手改').click()
  assert.equal(await label('手写草稿').inputValue(), first.text)
  await label('手写草稿').fill('灯灭了🌙，她停下。')
  await page.waitForResponse(res => res.url().endsWith('/draft'))
  assert.equal(drafts.at(-1).visible_seq, 2)
  await page.reload()
  await label('手写草稿').waitFor()
  assert.equal(await label('手写草稿').inputValue(), '灯灭了🌙，她停下。')
  await button('继续读').click()
  await button('确认采纳未核实内容').waitFor()
  assert.equal(decisions.length, 0)
  await button('确认采纳未核实内容').click()
  const title = page.locator('h1')
  await page.getByRole('heading', { name: '第2章 冲突升级' }).waitFor()
  assert.equal(await title.textContent(), '第2章 冲突升级')
  assert.equal(savedText, '灯灭了🌙，她停下。')
  assert.equal(nextRequests, 1)
  assert.equal(decisions[0].visible_seq, 2)
  assert.equal(decisions[0].draft_version, 1)
  assert.equal(decisions[0].confirm_unverified, true)
  assert.equal(calls.filter(c => c === 'POST /reading/runs').length, 1)
  await shot('desktop')
  await page.setViewportSize({ width: 390, height: 844 })
  await shot('mobile')
  await button('查看依据').click()
  await page.getByText('守塔时要系双套结。').waitFor()
  await page.keyboard.press('Escape')
  await button('取消生成').click()
  await page.getByText(/已取消生成/).waitFor()
  assert.equal(cancelled, true)
  await button('撤销').click()
  await page.getByRole('heading', { name: chapters[0].title }).waitFor()
  assert.equal(decisions.at(-1).kind, 'undo')
  assert.deepEqual(decisions.at(-1).stamp, accepted)
  assert.ok(calls.includes('POST /reading/runs/r1/actions'))
  draft = action = undefined
  await page.reload()
  await page.getByText(first.text, { exact: true }).evaluate(el => {
    const selection = window.getSelection()
    selection.setBaseAndExtent(el.firstChild, 0, el.firstChild, 5)
  })
  await button('到这里改走向').click()
  await label('新的走向').fill('先查熄灯人')
  await shot('selection')
  await button('保留前文并重写').click()
  await button('确认采纳未核实内容').click()
  await page.getByText(/依据已变化/).first().waitFor()
  assert.equal(decisions.at(-1).cut_codepoints, 4)
  assert.equal(decisions.at(-1).confirm_prefix, true)
  assert.equal(decisions.at(-1).instruction, '先查熄灯人')
  assert.equal(await page.locator('mark').textContent(), '灯灭了🌙')
  ambiguous = true
  await page.goto(origin + '/workspace')
  await label('原作名称').fill('海灯纪')
  await label('你的愿望').fill('他幸存了。')
  await button('开始试读').click()
  await label('原作版本').selectOption(edition)
  assert.equal(starts.length, 1)
  await button('开始试读').click()
  await page.waitForURL('**/projects/p/read*')
  assert.equal(starts[1].revision_id, edition)
  owner = 'other'
  await page.reload()
  await page.getByText(/无法打开/).first().waitFor()
  assert.equal(await page.getByText(first.text).count(), 0)
  enabled = false
  owner = 'me'
  await page.setViewportSize({ width: 1400, height: 920 })
  await page.goto(origin + '/projects/p/editor/c1')
  const notes = page.locator('#chapter-notes')
  await notes.fill('初稿')
  await button('手动保存').click()
  await notes.fill('后续输入')
  await page.waitForResponse(r => r.status() === 409)
  assert.equal(await notes.inputValue(), '后续输入')
  assert.deepEqual(edits.map(x => x.expected_version), [1, 2])
  assert.equal(calls.some(c => c.includes('/ai/continuation/')), false)
  assert.deepEqual(errors, [])
}

async function test_byok(page, origin) {
  const button = name => page.getByRole('button', { name, exact: true })
  const label = name => page.getByLabel(name, { exact: true })
  const starts = [], errors = []
  let config, runs = 0, probes = 0, registered = false
  page.setDefaultTimeout(10000)
  page.setDefaultNavigationTimeout(60000)
  page.on('pageerror', error => errors.push(error.message))
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const path = url.pathname.slice(4), method = req.method()
    const send = json => route.fulfill({ json })
    if (path === '/auth/register') {
      registered = true
      return send({ access_token: 'byok-test' })
    }
    if (path === '/auth/me') return send({ id: 'reader', email: 'reader@example.test', is_active: true })
    if (path === '/projects/') return send([])
    if (path === '/projects/p') return send(project)
    if (path === '/reading/capabilities') return send({ enabled: true })
    if (path === '/ai/runtime-settings') return send(config ?? { source: 'unconfigured', provider: 'openai', model_id: 'gpt-4o' })
    if (path === '/ai/runtime-settings/providers') return send({ providers: [] })
    if (path === '/ai/runtime-settings/configs' && method === 'GET') return send({ configs: config ? [config] : [] })
    if (path === '/ai/runtime-settings/configs' || path === '/ai/runtime-settings/configs/config1') {
      const { api_key, ...fields } = req.postDataJSON()
      if (api_key !== (config ? 'fixture-corrected' : 'fixture-rejected')) errors.push('wrong credential submitted')
      config = { ...fields, id: 'config1', is_active: true, api_key_masked: '****', updated_at: new Date().toISOString() }
      return send(config)
    }
    if (path === '/ai/runtime-settings/capabilities/check') {
      if (url.searchParams.get('config_id') !== 'config1') errors.push('unbound probe')
      probes++
      const item = { status: 'available', summary: '可用' }
      return send({ provider: config.provider, model_id: config.model_id, checked_at: new Date().toISOString(),
        text_generation: probes === 1 ? { status: 'failed', summary: '失败', detail: 'API Key 无效或已过期，请重新填写。' } : item,
        structured_output: item, tool_calling: item })
    }
    if (path === '/canon/libraries') return send(['小说', '动画'].map((name, i) =>
      ({ library_id: 'lib' + i, title: '海灯纪', edition: name, revision_id: i ? 'b'.repeat(26) : edition, status: 'confirmed' })))
    if (path === '/canon/stories') {
      starts.push(req.postDataJSON())
      return send({ project_id: 'p', chapter_id: 'c1', revision_id: edition, state_version: 0 })
    }
    if (path === '/reading/runs') { runs++; return send({ run_id: runs === 1 ? 'first' : 'retry' }) }
    if (path.endsWith('/resume')) return send({ run_id: 'first', chapter_id: 'c1' })
    if (path === '/reading/runs/first') return send({ run_id: 'first', project_id: 'p', chapter_id: 'c1', stamp,
      status: 'blocked', last_seq: 1, events: [{ kind: 'blocked', reason: 'quota', seq: 1 }] })
    if (path === '/reading/runs/retry') return send({ run_id: 'retry', project_id: 'p', chapter_id: 'c1', stamp,
      status: 'done', last_seq: 2, events: [events[0], { kind: 'done', seq: 2 }] })
    if (path.startsWith('/ai/continuation/')) errors.push('legacy generation')
    return send({})
  })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(origin + '/register')
  await page.locator('input[type=email]').fill('reader@example.test')
  await page.locator('input[type=password]').fill('fixture-password')
  await button('注册').click()
  await page.waitForURL('**/workspace')
  assert.ok(registered)
  assert.equal(await page.getByRole('dialog').count(), 0)
  await label('原作名称').fill('海灯纪')
  await label('你的愿望').fill(project.premise)
  await label('从第几节改写').fill('3')
  await button('开始试读').click()
  await label('原作版本').selectOption(edition)
  await button('开始试读').click()
  await page.getByRole('heading', { name: '请填入自己的 Key' }).waitFor()
  await page.getByText(/明文保存在服务端数据库/).waitFor()
  await page.screenshot({ path: dir + '/reader-setup.png' })
  assert.ok(await page.getByRole('dialog').evaluate(el => el.scrollWidth <= el.clientWidth && el.clientHeight <= innerHeight))
  await page.locator('#config-base-url').fill('https://api.openai.com/v1')
  await label('默认模型').fill('fixture-model')
  await page.locator('#config-api-key').fill('fixture-rejected')
  await button('创建配置').click()
  await page.getByText(/提供商可能收费/).waitFor()
  assert.equal(probes, 0)
  await button('测试连接').click()
  await page.getByRole('dialog').getByText('API Key 无效或已过期，请重新填写。', { exact: true }).waitFor()
  await button('返回草稿').click()
  assert.equal(await label('你的愿望').inputValue(), project.premise)
  assert.equal(await label('从第几节改写').inputValue(), '3')
  assert.equal(await label('原作版本').inputValue(), edition)
  assert.equal(starts.length + runs, 0)
  await button('配置模型').click()
  await page.getByTitle('编辑', { exact: true }).click()
  await page.locator('#config-api-key').fill('fixture-corrected')
  await button('保存修改').click()
  await button('测试连接').click()
  await page.getByText('连接成功，可以返回草稿继续试读。').waitFor()
  await button('返回草稿').click()
  await button('开始试读').click()
  await page.getByText(/余额或可用额度不足，请检查提供商账户/).waitFor()
  assert.equal(runs, 1)
  await button('重试').click()
  await page.getByText(prose[0], { exact: true }).waitFor()
  assert.equal(starts.length, 1)
  assert.equal(starts[0].revision_id, edition)
  assert.equal(starts[0].wish, project.premise)
  assert.equal(starts[0].divergence_at, 3)
  assert.equal(config.provider, 'openai_compatible')
  assert.equal(config.model_id, 'fixture-model')
  assert.equal(runs, 2)
  assert.equal(probes, 2)
  assert.doesNotMatch(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage])), /fixture-(corrected|rejected)/)
  assert.deepEqual(errors, [])
}

const mode = process.argv[2]
assert.ok(['reader-flow', 'byok'].includes(mode))
await mkdir(dir, { recursive: true })
process.env.VITE_API_BASE_URL = '/api'
const server = await createServer({ root: resolve('frontend'), server: { host: '127.0.0.1', port: 0, open: false } })
let browser
try {
  await server.listen()
  browser = await chromium.launch()
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })
  const scenario = mode === 'byok' ? test_byok : test_continue_after_intervention
  await scenario(page, server.resolvedUrls.local[0].replace(/\/$/, ''))
  console.log(mode + ' passed')
} finally {
  await browser?.close()
  await server.close()
}
