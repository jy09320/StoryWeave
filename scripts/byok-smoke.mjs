// Run against a local Vite preview. All API traffic stays in Playwright.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(6000)
  const testKey = 'fixture-value-only'
  let config = { id: 'one', name: 'Personal', provider: 'openai', model_id: 'gpt-4o',
    base_url: null, api_key_masked: 'demo***demo', is_active: true }
  const writes = []
  await page.addInitScript(() => localStorage.setItem('sw_token', 'local-test'))
  await page.route('**/api/**', async route => {
    const req = route.request()
    const path = new URL(req.url()).pathname.slice(4)
    let json = []
    if (path === '/auth/me') json = { id: 'user', email: 'user@example.com', is_active: true }
    if (path === '/ai/runtime-settings/providers') json = { providers: [
      { id: 'openai', base_url: 'https://api.openai.com/v1' },
    ] }
    if (path === '/ai/runtime-settings') json = { ...config, source: 'database' }
    if (path === '/ai/runtime-settings/configs') json = { configs: [config] }
    if (path === '/ai/runtime-settings/configs/one' && req.method() === 'PUT') {
      const data = req.postDataJSON()
      writes.push(data)
      if (data.clear_api_key) config = { ...config, api_key_masked: null }
      json = config
    }
    await route.fulfill({ json })
  })
  await page.goto('http://127.0.0.1:4179/settings')
  const button = name => page.getByRole('button', { name, exact: true })
  await button('新增配置').click()
  const key = page.locator('#config-api-key')
  await key.waitFor()
  assert.ok(await button('刷新模型列表').isDisabled())
  await page.getByText(/明文保存在服务端数据库/).waitFor()
  await page.getByText(/请求将发往 https:\/\/api.openai.com/).waitFor()
  await key.fill(testKey)
  await page.locator('#config-base-url').fill('https://api.x.ai/v1')
  assert.equal(await key.inputValue(), '')
  await button('取消').click()
  await page.getByTitle('编辑', { exact: true }).click()
  await key.fill(testKey)
  await button('保存修改').click()
  await key.waitFor({ state: 'hidden' })
  assert.equal(writes[0].api_key, testKey)
  assert.equal(await page.evaluate(k => JSON.stringify([localStorage, sessionStorage]).includes(k), testKey), false)
  await page.getByTitle('编辑', { exact: true }).click()
  assert.equal(await key.inputValue(), '')
  page.on('dialog', dialog => dialog.accept())
  await button('清除已保存的 Key').click()
  await key.waitFor({ state: 'hidden' })
  assert.deepEqual(writes[1], { clear_api_key: true })
  assert.ok(await button('检测能力').isDisabled())
  console.log('BYOK settings: new, change address, replace, clear and browser storage OK')
} finally {
  await browser.close()
}
