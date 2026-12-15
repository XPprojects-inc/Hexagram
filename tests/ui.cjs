const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const fs = require('node:fs'),
  path = require('node:path')
const assert = require('node:assert/strict')
const readline = require('node:readline')
const { pathToFileURL } = require('node:url')
async function test() {
  fs.mkdirSync('.scratch', { recursive: true })
  const browser = await chromium.launch({
    channel: 'chrome',
    headless: true,
    args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
  })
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
    await click('archiveVisibility')
    await page.waitForSelector('#archiveRow', { state: 'hidden' })
    await page.fill('#filter', 'Мастерская')
    assert.equal(await page.locator('#dialogs .chat').count(), 0)
    await page.fill('#filter', '')
    await click('filters')
    await click('folder', -1)
    await click('archiveVisibility')
    await click('folder', 0)
    await page.waitForSelector('#archiveRow .archive')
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
    const css = (selector, key) =>
      page
        .locator(selector)
        .first()
        .evaluate((el, key) => getComputedStyle(el)[key], key)
    assert.match(await css('.app', 'backgroundImage'), /data:image\/webp/)
    assert.match(await css('nav', 'backdropFilter'), /^blur\(30px\)/)
    const bubble = await css('.sample .out .bubble', 'backgroundColor')
    await page.locator('[data-pref=bubbleOpacity]').fill('88')
    await page.waitForFunction(() => me.prefs.bubbleOpacity === 88)
    assert.notEqual(await css('.sample .out .bubble', 'backgroundColor'), bubble)
    await page.locator('[data-pref=unified]').uncheck()
    await page.waitForSelector('body.glass:not(.unified)')
    assert.equal(await css('.app', 'backgroundImage'), 'none')
    assert.match(await css('.sample', 'backgroundImage'), /data:image\/webp/)
    await page.locator('[data-pref=unified]').check()
    await page.waitForSelector('body.unified')
    await page.locator('[data-pref=showWallpaper]').uncheck()
    await page.waitForSelector('body.no-showWallpaper')
    assert.equal(await css('.app', 'backgroundImage'), 'none')
    await page.locator('[data-pref=showWallpaper]').check()
    await page.waitForSelector('body:not(.no-showWallpaper)')
    await page.locator('#wallInput').setInputFiles('ui/rain.webp')
    await page.waitForSelector('body.customWall')
    assert.match(await css('.app', 'backgroundImage'), /data:image\/jpeg/)
    await page.locator('[data-pref=contrast]').check()
    await page.waitForSelector('body.contrast')
    assert.equal(await css('nav', 'backgroundColor'), 'rgb(24, 22, 28)')
    await page.locator('[data-pref=contrast]').uncheck()
    await page.waitForSelector('body:not(.contrast)')
    await click('clearWall')
    await page.waitForSelector('body:not(.customWall)')
    await page.locator('[data-pref=avatarShape]').selectOption('4')
    await page.waitForSelector('#avatarMask polygon', { state: 'attached' })
    await page.locator('[data-pref=avatarRotate]').check()
    await page.waitForSelector('#avatarMask animateTransform', { state: 'attached' })
    await page.locator('[data-pref=motion]').uncheck()
    await page.waitForSelector('#avatarMask animateTransform', { state: 'detached' })
    await page.locator('[data-pref=motion]').check()
    await page.waitForSelector('body:not(.no-motion)')
    await page.locator('#styleModes').scrollIntoViewIfNeeded()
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
    await click('contact')
    await page.waitForSelector('dialog .person')
    await page.waitForSelector('dialog .linkedPeer')
    await page.waitForSelector('dialog .peerField:has-text("18 мая")')
    await shot('profile-052')
    await click('peerQr')
    await page.waitForSelector('dialog canvas.contactQr')
    await page.locator('dialog [data-a=contact]').click()
    await page.waitForSelector('dialog .linkedPeer')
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
    await page.waitForSelector('#profile .linkedPeer')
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
    await page.waitForSelector('#conversation .message .bubble')
    assert.equal(await css('#conversation', 'backgroundImage'), 'none')
    assert.match(await css('.app', 'backgroundImage'), /data:image\/webp/)
    assert.notEqual(
      await css('#stream .out .bubble', 'backgroundColor'),
      await css('#stream .message:not(.out) .bubble', 'backgroundColor'),
    )
    assert.match(await css('aside', 'backdropFilter'), /^blur\(30px\)/)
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
      provision = 'bundled'
      loginPage()
    })
    const noKeys = async () => {
      assert.equal(
        await page.locator('[name=apiId],[name=apiHash],[name=setup],[data-a=setupCode]').count(),
        0,
      )
    }
    await noKeys()
    await page.fill('[name=phone]', '+10000000000')
    await click('manual')
    await page.waitForSelector('[name=apiId]')
    await click('manual')
    assert.equal(await page.inputValue('[name=phone]'), '+10000000000')
    await noKeys()
    await click('login', 'qr')
    await noKeys()
    assert.equal(await page.locator('#auth input').count(), 0)
    await click('login', 'bot')
    await page.waitForSelector('[name=token]')
    await noKeys()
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
    await click('attach')
    await click('circle')
    await click('startCircle', '')
    await page.waitForSelector('canvas#circle')
    await page.waitForFunction(() => circle?.chunks?.some((p) => p.size > 1024), null, { polling: 100 })
    await page.waitForTimeout(600)
    await click('finishCircle')
    await page.waitForSelector('video#circle')
    await page.waitForFunction(() => document.querySelector('video#circle')?.videoWidth === 384, null, {
      polling: 100,
    })
    const template = await page.evaluate(async () => ({
      size: circle.blob.size,
      type: circle.blob.type,
      header: Array.from(new Uint8Array(await circle.blob.slice(4, 8).arrayBuffer())),
      source: await fileData(circle.blob),
    }))
    assert.deepEqual(template.header, [102, 116, 121, 112])
    assert.ok(template.size > 1024)
    await click('close')
    await click('attach')
    await click('circle')
    await page.locator('#clipFile').setInputFiles({
      name: 'fixture.mp4',
      mimeType: 'video/mp4',
      buffer: Buffer.from(template.source, 'base64'),
    })
    await click('startCircle', 'clip')
    await page.waitForSelector('video#circle')
    await page.waitForFunction(() => circle?.blob?.size > 1024)
    await click('close')
    await page.evaluate(() => {
      me.call = { id: '5', name: 'Тест', stage: 'active', video: true, camera: true }
      drawCall()
      paintFrame(document.querySelector('.videoGrid'), {
        id: '5',
        rotation: '0',
        bytes: btoa(String.fromCharCode(128).repeat(115200)),
      })
      me.call = null
    })
    assert.equal(await page.locator('.videoGrid canvas').count(), 1)
    await page.evaluate(() => drawCall())
    await click('options')
    await click('socialHub')
    await click('miniForm')
    await page.fill('[name=app]', '@examplebot')
    await click('launchMini')
    await page.waitForSelector('#confirm')
    await click('close')
    await page.evaluate(() => {
      const savedCall = call
      call = async (op, params = {}) => {
        if (op === 'stories')
          return { rows: [{ name: 'Мастерская', chat: 7, id: 123, unread: true, date: 1770000000 }] }
        if (op === 'storyRead') return { caption: 'Первая история' }
        if (op === 'admin' && params.task === 'summary')
          return {
            name: 'Мастерская',
            admin: true,
            can: ['ban_users', 'add_admins', 'invite_users', 'change_info'],
            mods: { delete_messages: 'Удалять сообщения' },
            deny: { send_plain: 'Текст' },
            defaults: [],
            slow: 0,
          }
        if (op === 'admin' && params.task === 'members')
          return { rows: [{ id: 21, name: 'Алиса', role: 'Участник' }] }
        if (op === 'admin' && params.task === 'person') return { admin: [], restricted: [] }
        return savedCall(op, params)
      }
    })
    await click('options')
    await click('socialHub')
    await click('stories')
    await click('story', 0)
    await page.waitForSelector('#storyMedia img')
    await page.waitForSelector('#storyFooter:has-text("Первая история")')
    await click('storyList')
    await click('storyCreate')
    await page.waitForSelector('select[name=audience]')
    assert.equal(await page.inputValue('[name=audience]'), 'contacts')
    await click('close')
    await page.evaluate(() => {
      chat.kind = 'group'
      chat.callable = false
      renderChat()
    })
    await click('details')
    await click('admin')
    await click('members')
    await click('member', 0)
    await click('role')
    await page.locator('input[name=delete_messages]').check()
    await click('roleSave')
    await page.waitForSelector('dialog:has-text("Алиса") #confirm')
    await click('close')
    await click('room')
    await click('roomAction', 'joinVideo')
    await page.waitForSelector('dialog:has-text("Камера будет включена") #confirm')
    await click('close')
    await page.evaluate(() => {
      const base = call
      window.searched = []
      call = async (op, d = {}) => {
        if (op === 'discover') {
          window.searched.push(d.query)
          return [{ id: 902, title: 'Бот расписания', bot: true, kind: 'private', handle: 'schedule_demo' }]
        }
        if (op === 'selectPeer')
          return { id: 902, title: 'Бот расписания', bot: true, kind: 'private', handle: 'schedule_demo' }
        if (op === 'messages' && d.chat === 902)
          return {
            items: [
              {
                id: 51,
                date: 1700000000,
                text: 'Что показать?',
                keyboard: {
                  inline: true,
                  rows: [
                    [
                      { key: 'today', text: 'Сегодня' },
                      { key: 'tomorrow', text: 'Завтра' },
                    ],
                  ],
                },
              },
              {
                id: 52,
                date: 1700000001,
                text: 'Доступные разделы',
                keyboard: { rows: [[{ key: 'settings', text: 'Настройки' }]] },
              },
            ],
          }
        if (op === 'pressButton') return { alert: true, message: d.key }
        if (op === 'read' && d.chat === 902) return
        if (op === 'contactInfo' && d.chat === 902)
          return { commands: [{ command: '/today', description: 'Показать расписание' }] }
        return base(op, d)
      }
    })
    await size(1180, 770)
    await page.fill('#filter', 'распи')
    await page.fill('#filter', 'расписание')
    await page.waitForSelector('.remote')
    assert.deepEqual(await page.evaluate(() => window.searched), ['расписание'])
    await click('selectPeer', 902)
    await page.waitForSelector('.inlineKeys button')
    await page.waitForSelector('#botKeyboard button')
    await click('telegramButton', '51:today')
    await page.waitForSelector('dialog:has-text("today")')
    await click('close')
    await click('toggleKeys')
    await page.waitForSelector('#botKeyboard', { state: 'hidden' })
    await click('toggleKeys')
    await click('telegramButton', '52:settings')
    await page.waitForSelector('dialog:has-text("settings")')
    await click('close')
    assert.ok(
      await page.evaluate(async () => {
        const node = document.querySelector('.bubble')
        await loadMessages(false, true)
        return node === document.querySelector('.bubble')
      }),
    )
    await click('contact')
    await page.waitForSelector('dialog .peerCommand')
    await page.locator('dialog .peerCommand').click()
    assert.equal(await page.inputValue('#text'), '/today ')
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
