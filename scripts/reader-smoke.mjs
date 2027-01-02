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
  let finishCancel, sendLate, sendReview, sendFirst, cancelCount = 0
  const firstParagraph = new Promise(resolve => { sendFirst = resolve })
  const pendingCancel = new Promise(resolve => { finishCancel = resolve })
  const lateSegment = new Promise(resolve => { sendLate = resolve })
  const review = new Promise(resolve => { sendReview = resolve })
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
      if (path.includes('/r1/')) await firstParagraph
      const batch = path.includes('/r1/') ? [first, first, { kind: 'done', seq: 3 }] : []
      if (path.includes('/r2/')) {
        await lateSegment
        batch.push({ kind: 'segment', seq: events.length + 1, text: '不应追加的尾段', evidence_ids: [] })
      }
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
      cancelCount++
      if (cancelCount === 1) return send({}, 503)
      await pendingCancel
      cancelled = true
      return send({ status: 'cancelled' })
    }
    if (path === '/reading/runs/r1/review') {
      assert.deepEqual(req.postDataJSON(), { visible_seq: 2, draft_version: 0 })
      await review
      return send({ suggestions: ['旧版本建议'] })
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
  await page.getByText('正在准备第一段…').waitFor()
  assert.equal(await button('采纳正文').count(), 0)
  assert.ok(await button('取消生成').isEnabled())
  sendFirst()
  await page.getByText(first.text, { exact: true }).waitFor()
  assert.equal(starts[0].divergence_at, 3)
  assert.equal(starts[0].canon_cutoff, 3)
  assert.equal(starts[0].revision_id, undefined)
  await page.getByText(/继续读会保存/).first().waitFor()
  assert.equal(calls.some(c => c.endsWith('/review')), false)
  await button('深度检查（调用一次模型）').click()
  await page.getByText('正在检查，仍可继续阅读或手改。').waitFor()
  await button('手改').click()
  assert.equal(await label('手写草稿').inputValue(), first.text)
  await label('手写草稿').fill('灯灭了🌙，她停下。')
  sendReview()
  await page.waitForResponse(res => res.url().endsWith('/draft'))
  assert.equal(await page.getByText('旧版本建议').count(), 0)
  assert.equal(calls.filter(c => c.endsWith('/review')).length, 1)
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
  await page.getByText(/操作未完成/).waitFor()
  await button('取消生成').click()
  await page.getByText('正在停止，已显示的段落会保留。').waitFor()
  sendLate()
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  assert.equal(await page.getByText('不应追加的尾段').count(), 0)
  finishCancel()
  await page.getByText(/已取消生成/).waitFor()
  assert.equal(await page.getByText('不应追加的尾段').count(), 0)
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

async function test_switch_account_and_start_another_story(page, origin) {
  const base = '0'.repeat(26), selectedRevision = '1'.repeat(26)
  const button = name => page.getByRole('button', { name, exact: true })
  const label = name => page.getByLabel(name, { exact: true })
  const writes = [], errors = [], switches = [], imports = []
  const versions = [{ revision_id: base, status: 'empty' }]
  const ref = { id: 'source', name: '守塔人', location: '海灯纪·初版', paragraph: 3, source_version: '2',
    source_kind: 'paste', field: 'fate', value: '失踪', quote: '守塔人失踪。', valid_from: 3 }
  const paragraph = '风浪过去，守塔人失踪。妹妹收起了灯。'
  const evidence = page.getByText(paragraph, { exact: true })
  const old = { ...project, id: 'legacy', state_version: null, world_setting: { title: '旧世界' },
    chapters: [{ ...chapters[0], plain_text: '保留我的旧正文' }], project_characters: [] }
  const before = structuredClone(old)
  let current = base, version = 0, candidate, storyB, revoked = false, lookups = 0, reads = 0
  let slow = false, resolveDelayed, started
  const delay = new Promise(resolve => { resolveDelayed = resolve })
  const requested = new Promise(resolve => { started = resolve })
  page.setDefaultTimeout(8000)
  page.setDefaultNavigationTimeout(60000)
  page.on('pageerror', e => errors.push(e.message))
  await page.addInitScript(() => {
    if (!localStorage.getItem('sw_token')) localStorage.setItem('sw_token', 'one')
  })
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const path = url.pathname.slice(4)
    const send = (json, status = 200) => route.fulfill({ json, status })
    const other = req.headers().authorization === 'Bearer two'
    if (path === '/auth/login') return send({ access_token: 'two' })
    if (path === '/auth/me') return send({ id: other ? 'two' : 'one', email: 'reader@example.test', is_active: true })
    if (req.method() !== 'GET') writes.push(path)
    if (path === '/reading/capabilities') return send({ enabled: true })
    if (path === '/projects/' || path === '/characters/') return send([])
    if (path === '/ai/runtime-settings') return send({ api_key_masked: '****' })
    if (other) return send({}, 404)
    if (path === '/projects/legacy') return send(old)
    if (path === '/projects/p') return send({ ...project, state_version: version })
    if (path === '/projects/b') return send({ ...project, id: 'b', premise: storyB.wish })
    if (path.endsWith('/resume')) return send(null)
    if (path === '/canon/stories/p') {
      if (slow) { started(); await delay }
      return send({ title: '海灯纪', edition: '小说版', revision_id: current, library_id: 'lib', state_version: version,
        source_epoch: 1, lookup_job_id: 'offline', versions, candidate_revision_ids: candidate ? [candidate] : [],
        project_references: version ? [{ ...ref, id: 'private-ref', location: '本篇手记' }] : [],
        references: current === base ? [] : [ref] })
    }
    if (path === '/canon/libraries') return send(versions.map(v => ({ ...v, library_id: 'lib', title: '海灯纪', edition: '小说版' })))
    if (path.startsWith('/canon/jobs/')) return send({ id: 'offline', status: 'done', result: { code: 'disconnected' } })
    if (path === '/canon/libraries/lib/refresh') { lookups++; return send({ job_id: 'manual' }) }
    if (path === '/canon/imports') {
      const body = req.postDataJSON()
      imports.push(body)
      const library = body.scope === 'library'
      if (library) candidate = selectedRevision
      return send({ import_id: library ? 'shared' : 'private', scope: body.scope, revision_id: base,
        candidate_revision_id: candidate, source_kind: 'paste', state_version: version,
        evidence: [ref], conflicts: body.text.includes('冲突') ? ['同名冲突，请核对'] : [],
        proposed_rules: library ? [] : [{ field: 'fate', value: '失踪', subject_id: '守塔人', valid_from: 3 }], unverified: [] })
    }
    if (path === '/canon/imports/private/apply') { version++; return send({}) }
    if (path.endsWith('/diff')) {
      if (url.searchParams.get('project_id') !== 'p') errors.push('unscoped diff')
      const id = path.split('/')[3]
      return send({ revision_id: id, parent_id: id === base ? null : base,
        status: id === candidate ? 'candidate' : id === base ? 'empty' : 'confirmed',
        added: id === base ? [] : [ref], removed: id === base ? [ref] : [], conflicts: [],
        affected_characters: ['守塔人'], affected_chapter_ids: ['c1'] })
    }
    if (path === '/canon/evidence/source') {
      reads++
      if (url.searchParams.get('project_id') !== 'p') errors.push('unscoped evidence')
      if (revoked) return send({}, 404)
      return send({ ...ref, title: '海灯纪', edition: '小说版', paragraph_text: paragraph, status: 'candidate', revision_id: selectedRevision })
    }
    if (path === '/canon/revisions/' + selectedRevision + '/confirm') {
      candidate = null
      versions.push({ revision_id: selectedRevision, status: 'confirmed' })
      return send(versions.at(-1))
    }
    if (path === '/canon/stories/p/switch') {
      const body = req.postDataJSON()
      switches.push(body)
      if (body.expected_version !== version) return send({ error: { details: { code: 'stale_context' } } }, 409)
      current = body.revision_id
      return send({ project_id: 'p', chapter_id: 'c1', revision_id: current, state_version: ++version })
    }
    if (path === '/canon/stories') {
      storyB = req.postDataJSON()
      return send({ project_id: 'b', chapter_id: 'c1', revision_id: storyB.revision_id, state_version: 0 })
    }
    if (path === '/reading/runs') return send({ run_id: 'rb' })
    return send({})
  })
  await page.goto(origin + '/projects/p/read')
  await button('资料与版本').click()
  await page.getByText(/来源服务未接通/).waitFor()
  await Promise.all([page.waitForResponse(r => r.url().includes('/jobs/manual')), button('检查更新').click()])
  assert.equal(lookups, 1)
  await button('导入资料').click()
  await label('资料内容').fill('同名冲突')
  await button('预览资料').click()
  await page.getByText('同名冲突，请核对').waitFor()
  assert.ok(await button('应用到本篇').isDisabled())
  await label('资料内容').fill('第3节 守塔人失踪。')
  await button('预览资料').click()
  await button('应用到本篇').click()
  await page.getByText(/已应用到本篇/).waitFor()
  await button('预览资料').click()
  await page.getByText(/已导入过/).waitFor()
  await page.getByText(/本篇手记/).waitFor()
  assert.equal(writes.filter(path => path.endsWith('/apply')).length, 1)
  assert.ok(imports.every(item => item.scope === 'project'))
  await button('更正原作资料').click()
  await button('预览资料').click()
  await button('核对修订').click()
  assert.equal(await page.getByText(/本篇手记/).count(), 0)
  await page.getByText(/可能影响.*第1章 开篇引子/).waitFor()
  assert.equal(imports.at(-1).scope, 'library')
  await button('查看原段').first().click()
  await evidence.waitFor()
  await page.getByText(/海灯纪·初版.*第 3 段/).last().waitFor()
  await button('关闭依据').click()
  await page.setViewportSize({ width: 390, height: 844 })
  const dialog = page.getByRole('dialog')
  assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth && el.clientHeight <= innerHeight))
  await page.screenshot({ path: dir + '/reader-versions.png' })
  await page.setViewportSize({ width: 1440, height: 960 })
  await button('确认原作版本').click()
  await button('从下次续写起使用').waitFor()
  assert.equal(current, base)
  await button('从下次续写起使用').click()
  assert.equal(switches.length, 0)
  await button('确认切换').click()
  await page.getByText(/已切换，已有正文保持不变/).waitFor()
  assert.equal(current, selectedRevision)
  await label('核对版本').selectOption(base)
  await button('从下次续写起使用').click()
  await button('确认切换').click()
  await page.getByText(/已切换，已有正文保持不变/).waitFor()
  assert.equal(current, base)
  assert.deepEqual(switches.map(x => x.expected_version), [1, 2])
  await label('核对版本').selectOption(selectedRevision)
  revoked = true
  await button('查看原段').first().click()
  await page.getByText(/依据已失效或无法访问/).waitFor()
  assert.equal(await evidence.count(), 0)
  assert.equal(reads, 2)
  await button('关闭依据').click()
  await button('新故事').click()
  await page.waitForURL('**/workspace')
  assert.equal(await label('你的愿望').inputValue(), '')
  assert.equal(await label('从第几节改写').inputValue(), '')
  await label('你的愿望').fill('灯塔一直亮着。')
  await button('开始试读').click()
  await page.waitForURL('**/projects/b/read*')
  assert.equal(storyB.revision_id, selectedRevision)
  assert.deepEqual(Object.keys(storyB).sort(), ['edition', 'request_id', 'revision_id', 'title', 'wish'])
  assert.equal(storyB.wish, '灯塔一直亮着。')
  const count = writes.length
  await page.goto(origin + '/projects/legacy')
  for (const mode of ['选择原作版本', '仅本篇', '暂不迁移']) {
    await button('迁移预览').click()
    await button(mode).click()
    if (mode === '选择原作版本') await label('拟使用版本').selectOption(selectedRevision)
    await page.getByText(/不会修改/).first().waitFor()
    await button('取消预览').click()
  }
  assert.equal(writes.length, count)
  assert.deepEqual(old, before)
  await page.goto(origin + '/projects/p')
  slow = true
  await button('导入资料').click()
  await Promise.race([requested, page.waitForTimeout(5000).then(() => { throw new Error('missing delayed lookup') })])
  await page.keyboard.press('Escape')
  await page.evaluate(() => sessionStorage.setItem('storyweave.editor-ai-preview', 'private-sentinel'))
  await page.getByTitle('退出登录').click()
  await page.locator('input[type=email]').fill('another@example.com')
  await page.locator('input[type=password]').fill('fixture2')
  await button('登录').click()
  await page.waitForURL('**/workspace')
  resolveDelayed()
  assert.equal(await page.evaluate(() => sessionStorage.getItem('storyweave.editor-ai-preview')), null)
  await page.goBack()
  await page.getByText(/无法|失败|未找到|不存在/).first().waitFor()
  assert.equal(await evidence.count(), 0)
  assert.equal(await page.getByText(/海灯纪/).count(), 0)
  assert.deepEqual(errors, [])
}

async function test_preview_assets(page, origin) {
  const button = name => page.getByRole('button', { name, exact: true })
  const writes = [], errors = [], bodies = []
  const imports = [], runs = []
  let saved = false
  page.setDefaultTimeout(8000)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => localStorage.setItem('sw_token', 'one'))
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const path = url.pathname.slice(4)
    const send = (json, status = 200) => route.fulfill({ json, status })
    if (req.method() !== 'GET') writes.push(path)
    if (path === '/auth/me') return send({ id: 'one', email: 'reader@example.test', is_active: true })
    if (path === '/reading/capabilities') return send({ enabled: true })
    if (path === '/projects/' || path === '/characters/') return send([])
    if (path === '/ai/runtime-settings') return send({ api_key_masked: '****' })
    if (path === '/projects/p') return send({ ...project, state_version: saved ? 1 : 0 })
    if (path === '/projects/q') return send({ ...project, id: 'q', state_version: 1 })
    if (path === '/reading/projects/p/resume') return send({ run_id: 'chapter-two', chapter_id: 'c2' })
    if (path === '/reading/runs/chapter-two') return saved
      ? send({ error: { details: { code: 'stale_context', changes: ['source_epoch'] } } }, 409)
      : send({ run_id: 'chapter-two', chapter_id: 'c2', project_id: 'p', status: 'done',
        stamp: { ...stamp, revision_id: 'v' }, last_seq: 3, events: [first] })
    if (path === '/canon/stories/q') return send({ title: '海上', revision_id: null, library_id: null,
      project_only: true, state_version: 1, source_epoch: 1, versions: [], candidate_revision_ids: [],
      openings: [{ id: 'opening', text: '海雾散去。' }] })
    if (path === '/reading/runs') { runs.push(req.postDataJSON()); return send({ run_id: 'card-run' }) }
    if (path === '/reading/runs/card-run') return send({ run_id: 'card-run', chapter_id: 'c1', project_id: 'q',
      status: 'done', stamp: { ...stamp, revision_id: null, state_version: 1 }, last_seq: 3, events: [first],
      draft: { draft_version: 0, visible_seq: 0, text: '海雾散去。' } })
    if (path === '/canon/assets') return send(saved ? [{ id: 'asset', name: '宁舟', entries: [], current: true }] : [])
    if (path === '/canon/assets/asset') { saved = false; return send({ state_version: 2 }) }
    if (path === '/canon/assets/apply') {
      imports.push(req.postData())
      saved = true
      return send({ project_id: imports.length === 1 ? 'p' : 'q', state_version: 1 })
    }
    if (path.endsWith('/resume')) return send(null)
    if (path === '/canon/stories/p') return send({ title: '潮汐记', library_id: 'lib', revision_id: 'v', state_version: saved ? 1 : 0, source_epoch: 1,
      versions: [{ revision_id: 'v', status: 'empty' }], candidate_revision_ids: [], references: [], project_references: [] })
    if (path === '/canon/assets/preview') {
      bodies.push(req.postData())
      if (bodies.length === 3) return send({ error: { message: '文件或本篇版本已变化，请重新预览' } }, 409)
      const item = { original_length: 12, kept_length: 12, kind: 'opening', destination: '可选开篇草稿',
        enabled: true, keys: [], secondary_keys: [], text: '海雾散去。', conflicts: [] }
      return send({ name: '宁舟', source: 'chara', spec: 'chara_card_v2', fallback_reason: '缺少 ccv3 块，已改用 chara',
        project_id: req.postData().includes('name="project_id"') ? 'p' : null, state_version: 0,
        digest: 'a'.repeat(64), scope: 'project', ignored: ['data.system_prompt · 不支持，已忽略'], items: [
          { ...item, path: 'data.description', kind: 'profile', destination: '本篇人物资料', original_length: 9000,
            kept_length: 8000, needs_consent: true, text: '<img src="x">'.padEnd(8000, 'x'), conflicts: ['已有同名锁定设定'] },
          { ...item, path: 'data.first_mes' }, { ...item, path: 'data.alternate_greetings[0]' },
          { ...item, path: 'data.character_book.entries[0]', kind: 'world', destination: '本篇条件资料',
            enabled: false, reason: '不支持正则关键词' },
        ] })
    }
    return send({})
  })
  await page.goto(origin + '/projects/p/read')
  await button('资料与版本').click()
  await button('角色卡与世界书').click()
  const dialog = page.getByRole('dialog')
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'fixture.png', mimeType: 'image/png', buffer: Buffer.from('card-fixture'),
  })
  await button('预览文件').click()
  await page.getByText(/已改用 chara/).waitFor()
  await page.getByText('已有同名锁定设定').waitFor()
  assert.equal(await dialog.locator('img').count(), 0)
  assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1))
  const choices = dialog.getByRole('checkbox')
  assert.ok(await choices.nth(3).isDisabled())
  await choices.nth(0).check()
  await choices.nth(1).check()
  await choices.nth(2).check()
  assert.ok(!await choices.nth(1).isChecked())
  const check = button('核对所选')
  assert.ok(await check.isDisabled())
  await page.getByLabel('我同意裁剪所选内容').check()
  await check.click()
  await page.getByText(/核对通过，未保存/).waitFor()
  assert.match(bodies[1], /card-fixture/)
  assert.match(bodies[1], /"paths":\["data.description","data.alternate_greetings\[0\]"\]/)
  assert.match(bodies[1], /"accept_truncation":true/)
  await choices.nth(2).uncheck()
  await check.click()
  await page.getByText(/请重新预览/).waitFor()
  await button('取消预览').click()
  assert.equal(await dialog.getByText(/已改用 chara/).count(), 0)
  assert.equal(await dialog.locator('input[type=file]').inputValue(), '')
  assert.deepEqual(writes, Array(3).fill('/canon/assets/preview'))
  async function prepare() {
    await page.locator('input[type=file]').setInputFiles({
      name: 'card.json', mimeType: 'application/json', buffer: Buffer.from('card-fixture'),
    })
    await button('预览文件').click()
    await page.getByRole('checkbox', { name: /data.first_mes/ }).check()
    await button('核对所选').click()
    const audience = page.getByLabel('适用范围', { exact: true })
    assert.equal(await audience.inputValue(), 'manual')
    await audience.selectOption('everyone')
  }
  await prepare()
  await button('确认保存到本篇').click()
  await dialog.locator('summary').filter({ hasText: /宁舟/ }).click()
  await page.getByText(/上次试读的依据已失效/).waitFor()
  assert.equal(await page.locator('h1').textContent(), chapters[1].title)
  assert.match(imports[0], /"audience":"everyone"/)
  await button('移除资料').click()
  await button('确认移除').click()
  await page.getByText('已保存的本篇资料').waitFor({ state: 'hidden' })
  await page.goto(origin + '/workspace')
  await button('用角色卡开篇').click()
  await prepare()
  await page.getByLabel('故事标题').fill('海上')
  await page.getByLabel('这一篇想看什么').fill('先去灯塔')
  await button('保存并创建故事').click()
  await page.waitForURL('**/projects/q/read')
  assert.equal(runs.length, 0)
  assert.doesNotMatch(imports[1], /name="project_id"/)
  assert.match(imports[1], /"title":"海上"/)
  await page.getByLabel('海雾散去。').check()
  await button('开始试读').click()
  await page.getByText(first.text, { exact: true }).waitFor()
  await page.getByText('海雾散去。', { exact: true }).waitFor()
  assert.equal(runs[0].opening_id, 'opening')
  assert.ok(writes.every(p => ['/canon/assets/preview', '/canon/assets/apply', '/canon/assets/asset', '/reading/runs'].includes(p)))
  assert.deepEqual(errors, [])
}

async function test_resume_short(page, origin) {
  const button = name => page.getByRole('button', { name, exact: true })
  const actions = [], unexpected = []
  const short = { run_id: 'unfinished', mode: 'short', project_id: 'p', chapter_id: 'c1', stamp, last_seq: 3,
    status: 'blocked', events: [first, { seq: 3, kind: 'blocked', reason: 'incomplete', evidence_ids: [] }] }
  page.setDefaultTimeout(8000)
  await page.addInitScript(() => localStorage.setItem('sw_token', 'one'))
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const path = url.pathname.slice(4)
    const send = json => route.fulfill({ json })
    if (path === '/auth/me') return send({ id: 'one', email: 'reader@example.test', is_active: true })
    if (path === '/reading/capabilities') return send({ enabled: true })
    if (path === '/ai/runtime-settings') return send({ api_key_masked: '****' })
    if (path === '/projects/p') return send({ ...project, chapters: [chapters[0]] })
    if (path === '/canon/stories/p') return send({ ...stamp, mode: 'short', candidate_revision_ids: [] })
    if (path.endsWith('/resume')) return send({ run_id: 'unfinished', chapter_id: 'c1' })
    if (path === '/reading/runs/unfinished') return send(short)
    if (path === '/reading/runs/rewrite') return send({ ...short, run_id: 'rewrite', status: 'done',
      events: [first, { seq: 3, kind: 'done', evidence_ids: [] }] })
    if (path.endsWith('/actions')) {
      actions.push(req.postDataJSON())
      return send({ kind: actions.at(-1).kind, stamp, next_run_id: actions.length === 1 ? 'rewrite' : null })
    }
    if (req.method() !== 'GET') unexpected.push(path)
    return send({})
  })
  await page.goto(origin + '/projects/p/read')
  await page.getByText(/短篇尚未完成/).waitFor()
  assert.equal(await button('继续读').count(), 0)
  assert.equal(await button('下一章要求').count(), 0)
  assert.ok(await button('保存全文').isDisabled())
  await button('重试').click()
  await button('保存全文').click()
  await Promise.all([page.waitForResponse(r => r.url().endsWith('/rewrite/actions')), button('确认采纳未核实内容').click()])
  assert.deepEqual(actions.map(a => a.kind), ['redirect', 'save'])
  assert.equal(actions[1].confirm_unverified, true)
  assert.deepEqual(unexpected, [])
}

const mode = process.argv[2]
assert.ok(['reader-flow', 'byok', 'reader-library', 'reader-assets', 'reader-short'].includes(mode))
await mkdir(dir, { recursive: true })
process.env.VITE_API_BASE_URL = '/api'
const server = await createServer({ root: resolve('frontend'), server: { host: '127.0.0.1', port: 0, open: false } })
let browser
try {
  await server.listen()
  browser = await chromium.launch()
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })
  const scenario = { 'reader-flow': test_continue_after_intervention, byok: test_byok,
    'reader-short': test_resume_short,
    'reader-assets': test_preview_assets,
    'reader-library': test_switch_account_and_start_another_story }[mode]
  await scenario(page, server.resolvedUrls.local[0].replace(/\/$/, ''))
  console.log(mode + ' passed')
} finally {
  await browser?.close()
  await server.close()
}
