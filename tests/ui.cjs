const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const fs = require('node:fs'),
  path = require('node:path')
const assert = require('node:assert/strict')
const readline = require('node:readline')
const { pathToFileURL } = require('node:url')
async function test() {
  fs.mkdirSync('.scratch', { recursive: true })
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  const bridge = spawn(process.env.PY311 || '.venv/Scripts/python.exe', ['tests/bridge.py'], {
    stdio: ['pipe', 'pipe', 'inherit'],
  })
  try {
    const resolvers = [],
      errors = []
    readline.createInterface({ input: bridge.stdout }).on('line', (line) => resolvers.shift()(line))
    const page = await browser.newPage({ viewport: { width: 1180, height: 770 }, reducedMotion: 'reduce' })
    page.setDefaultTimeout(7500)
    page.on('pageerror', (err) => {
      errors.push(err.message)
      console.error(err.message)
    })
    await page.exposeFunction(
      'requestCore',
      (raw) =>
        new Promise((resolve) => {
          resolvers.push(resolve)
          bridge.stdin.write(raw + '\n')
        }),
    )
    await page.addInitScript(() => {
      window.pywebview = { api: { request: window.requestCore } }
    })
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href)
    const click = (a, id) =>
      page
        .locator('[data-a="' + a + '"]' + (id === undefined ? '' : '[data-id="' + id + '"]') + ':visible')
        .first()
        .click()
    const shot = (name) => page.screenshot({ path: '.scratch/' + name + '.png' })
    const size = async (width, height) => {
      await page.setViewportSize({ width, height })
      await page.waitForTimeout(100)
    }
    await page.waitForSelector('#auth')
    await shot('desktop')
    await click('login', 'bot')
    await page.waitForSelector('[name=token]')
    await click('login', 'phone')
    await size(375, 780)
    await shot('mobile')
    await click('demo')
    await page.waitForSelector('.chat')
    await shot('mobile-chats')
    await click('page', 'plugins')
    await click('sample', '1')
    await click('toggle', 'signature')
    await page.waitForSelector('.addon .on')
    await shot('plugins')
    await click('page', 'security')
    await click('simulate')
    await page.waitForSelector('.attention')
    await shot('guard')
    await click('restore')
    await page.waitForSelector('.attention', { state: 'detached' })
    await page.locator('[data-pref=history]').check()
    await page.waitForSelector('[data-a=clear]')
    await click('page', 'chats')
    await click('chat', '1')
    await page.waitForSelector('.bubble')
    await page.fill('#text', '=(3+4)*0,5')
    await click('calculate')
    assert.equal(await page.inputValue('#text'), '3.5')
    await page.fill('#text', '')
    await page.mouse.move(2, 2)
    await shot('chat')
    await click('profile')
    await page.waitForSelector('dialog .person')
    await click('secretStart')
    await page.waitForFunction(() =>
      document.querySelector('dialog .error')?.textContent.includes('личный аккаунт'),
    )
    await click('close')
    const send = async (txt) => {
      await page.fill('#text', txt)
      await page.locator('.send').click()
      await page.waitForFunction(() => !document.querySelector('#text').value)
    }
    await send('Текст <b>тест</b>')
    await page.locator('#stream').getByText('Текст <b>тест</b>').first().click()
    await click('edit')
    await send('Изменено')
    await page.locator('#stream').getByText('Изменено').first().click()
    await click('delete')
    await page.locator('#confirm').click()
    await page.waitForSelector('dialog', { state: 'hidden' })
    await click('details')
    await click('journal')
    await page.waitForSelector('.log')
    assert.match(await page.locator('.log').textContent(), /из Hexagram/)
    await click('close')
    await size(1180, 770)
    await page.mouse.move(2, 2)
    await shot('desktop-chats')
    await page.waitForSelector('#profile .person')
    await click('dial')
    await page.waitForSelector('#toast.visible')
    assert.match(await page.locator('#toast').textContent(), /личный аккаунт/)
    await click('profile')
    await page.waitForSelector('#profile', { state: 'hidden' })
    await click('profile')
    await click('emoji')
    await click('insertEmoji', '🔥')
    assert.equal(await page.inputValue('#text'), '🔥')
    await page.fill('#text', '')
    await click('ghost')
    await page.waitForSelector('#ghostOn')
    await shot('ghost')
    await page.locator('#ghostOn').click()
    await page.waitForSelector('[data-a=ghost].enabled')
    await click('chat', '2')
    await page.waitForSelector('.chat.current .badge')
    await click('reopen', '1')
    await click('ghost')
    await page.waitForSelector('[data-a=ghost]:not(.enabled)')
    await click('chat', '4')
    await click('reopen', '1')
    assert.equal(await page.locator('.openTab').count(), 3)
    await click('page', 'settings')
    await page.locator('[data-pref=glass]').check()
    await page.waitForSelector('body.glass')
    await click('page', 'chats')
    await page.mouse.move(2, 2)
    await shot('glass')
    await click('unpinTab', '2')
    assert.equal(await page.locator('.openTab').count(), 2)
    await click('page', 'settings')
    await page.locator('[data-pref=glass]').uncheck()
    await page.waitForSelector('body:not(.glass)')
    // Simulate the native permission callback only. No microphone or call.
    await page.evaluate(async () => {
      window.HexNative = {
        microphone() {
          queueMicrotask(() => window.micResult(false))
          return false
        },
      }
      try {
        await requireMic()
        throw Error('Expected microphone denial')
      } catch (err) {
        if (!err.message.includes('микрофону')) throw err
      } finally {
        delete window.HexNative
      }
    })
    await page.selectOption('[data-pref=theme]', 'light')
    await page.waitForSelector('body.light')
    await size(740, 375)
    await shot('landscape')
    await click('page', 'search')
    await page.fill('[name=name]', '@hexagram')
    await page.locator('#lookup button').click()
    await page.waitForSelector('[data-a=external]')
    await size(375, 800)
    await shot('search')
    await click('page', 'settings')
    await click('switch')
    await page.waitForSelector('#auth')
    assert.deepEqual(errors, [])
    console.log('UI smoke passed')
  } finally {
    bridge.stdin.end()
    await browser.close()
  }
}
test().catch((err) => {
  console.error(err)
  process.exitCode = 1
})
