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
    await page.locator('#dialogs .chat[data-id="8"]').click({ button: 'right' })
    await click('pinOrder')
    await click('movePin', 1)
    await page.waitForSelector('#dialogs .chat[data-id="2"]:first-child')
    await click('folderOrder')
    await click('folderDown', 2)
    await page.waitForSelector('#folders .tab[data-id="3"]:nth-child(2)')
    await click('close')
    await page.locator('#dialogs .chat[data-id="4"]').click({ button: 'right' })
    await click('directMute')
    await click('muteFor', '0')
    await page.waitForSelector('dialog', { state: 'hidden' })
    assert.equal(await page.locator('.columns.opened').count(), 0)
    await click('folder', -1)
    assert.equal(await page.locator('#dialogs .chat').count(), 1)
    await click('chat', 7)
    await click('details')
    await click('archive')
    await page.waitForSelector('#dialogs .chat', { state: 'detached' })
    await click('folder', 0)
    await click('folder', 2)
    await page.waitForSelector('#dialogs .chat[data-id="2"]')
    assert.equal(await page.locator('#dialogs .chat').count(), 2)
    await click('folder', 0)
    await click('chat', 9)
    await page.waitForSelector('.poll')
    await shot('poll')
    await click('choice', '2,0')
    await page.locator('#confirm').click()
    await page.waitForSelector('.answer.chosen')
    await click('back')
    await click('chat', 1)
    await click('details')
    await click('pin')
    await page.waitForSelector('dialog', { state: 'hidden' })
    await click('details')
    await click('mute')
    await click('muteFor', '3600')
    await page.waitForSelector('.who .sub:has-text("без звука")')
    await click('back')
    await click('page', 'settings')
    await click('editProfile')
    await page.fill('[name=first]', 'Даниил')
    await page.locator('#editProfile .primary').click()
    await page.waitForSelector('.identity:has-text("Даниил")')
    await click('appearance')
    await click('style', 'glass')
    await page.waitForSelector('#glassSliders input')
    await page.waitForFunction(() => !document.querySelector('#toast.visible'))
    await shot('appearance')
    await page.locator('[data-pref=roundness]').fill('24')
    await page.waitForFunction(() => document.body.style.getPropertyValue('--radius') === '24px')
    await page.locator('[data-pref=customColor]').fill('#348788')
    await page.waitForFunction(() => document.body.style.getPropertyValue('--accent').includes('348788'))
    await page.locator('[data-pref=showTabs]').uncheck()
    await page.waitForSelector('body.no-showTabs')
    await click('style', 'md3')
    await page.waitForSelector('[data-mode="md3"]')
    await click('settingsBack')
    await click('switch')
    await page.waitForSelector('#auth')
    await click('demo')
    await page.waitForSelector('.chat')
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
    await page.evaluate(() => {
      provision = 'windows'
      loginPage()
    })
    await page.waitForSelector('[data-a=setupCode]')
    await click('login', 'qr')
    assert.equal(await page.locator('[name=apiHash]').count(), 0)
    await page.evaluate(() => {
      provision = 'android'
      loginPage()
    })
    await page.waitForSelector('[name=setup]')
    await click('manual')
    await page.waitForSelector('[name=apiHash]')
    await click('demo')
    await click('chat', 1)
    await page.waitForSelector('.bubble')
    // UI fixtures stay offline and don't create a real user session.
    await page.evaluate(() => {
      const url =
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
      fetchMedia = async () => ({ mime: 'image/png', src: url })
      me.kind = 'user'
      chat.avatar = 'fixture'
      renderChat()
      msgs = [
        {
          kind: 'photo',
          id: 34,
          text: 'hello',
          media: 'Фото',
          chat: 1,
          date: 1700000000,
          formats: [{ start: 0, end: 5, tag: 'Bold' }],
        },
      ]
      drawMessages()
    })
    await page.waitForSelector('.attachment .thumb.ready')
    await page.waitForSelector('.who img.ready', { state: 'attached' })
    await page.waitForSelector('.bubble .bold')
    await page.locator('.attachment').click()
    await page.waitForSelector('#player img')
    await click('close')
    await page.evaluate(() => {
      const first = msgs[0]
      first.album = '94445499999999999'
      msgs.push(
        { ...first, id: 35, text: '' },
        { ...first, id: 36, text: '', spoiler: true },
        { ...first, id: 37, album: '94445500000000000' },
      )
      drawMessages()
    })
    assert.equal(await page.locator('.album .attachment').count(), 3)
    assert.equal(await page.locator('.album .thumb').count(), 2)
    await page.locator('.album .attachment').first().click()
    await page.waitForSelector('#player img')
    await page.locator('.albumNav [data-a="viewMedia"][data-id="35"]').click()
    await page.waitForSelector('.albumNav:has-text("2 из 3")')
    await click('close')
    await page
      .locator('#upload')
      .setInputFiles(
        ['a.jpg', 'b.png'].map((name) => ({ name, mimeType: 'image/jpeg', buffer: Buffer.from('offline') })),
      )
    await page.waitForSelector('#mode:has-text("Альбом · 2")')
    await click('reset')
    await page.evaluate(() => {
      call = async (op) => {
        if (op === 'packs') return [{ id: '4242424242424242424', title: 'Test', count: 1 }]
        if (op === 'pack')
          return {
            id: '4242424242424242424',
            title: 'Test',
            items: [{ id: '777777777777777777', emoji: '💬' }],
          }
        if (op === 'poll') return { version: me.version }
        throw Error('Unexpected operation')
      }
    })
    await click('packs')
    await click('pack', '4242424242424242424')
    await page.waitForSelector('.stickerGrid .ready')
    await click('close')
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
