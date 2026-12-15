const $ = (s) => document.querySelector(s)
const root = $('#root'),
  modal = $('#dialog')
const e = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )
const ico = (name, size = 20) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${assets.icons[name]}</svg>`
const btn = (a, icon, label, cls = 'icon', id = '') =>
  `<button type="button" class="${cls}" data-a="${a}" data-id="${e(id)}" aria-label="${e(label)}" title="${e(label)}">${icon ? ico(icon) : ''}${cls.includes('icon') ? '' : e(label)}</button>`
const field = (key, title, placeholder, type = 'text', extra = '') =>
  `<label class="field"><span>${title}</span><div class="entry"><input autocomplete="off" name="${key}" type="${type}" placeholder="${e(placeholder)}" ${extra}>${type === 'password' ? btn('show', 'eye', 'Показать или скрыть') : ''}</div></label>`
const brand = `<div class="brand">${assets.mark}Hexagram</div>`
const tab = (id, icon, label, active, a) =>
  btn(a, icon, label, 'tab' + (active === id ? ' selected' : ''), id)
const avatar = (name, id) =>
  `<span class="avatar a${Math.abs(id) % 7}">${e(
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((p) => Array.from(p)[0])
      .join('')
      .toUpperCase(),
  )}</span>`
const empty = (icon, title, desc = '') =>
  `<div class="empty">${ico(icon, 34)}<h3>${e(title)}</h3><span>${e(desc)}</span></div>`
let toastTimer,
  me,
  profiles = [],
  provision = '',
  manualKeys = false,
  page = 'chats',
  chat = null,
  chats = [],
  msgs = [],
  qrTimer,
  login = 'phone',
  step = '',
  light = false,
  pending = false,
  reqId = 0
let unreadOnly = false,
  dialogKind = '',
  offset = 0,
  query = '',
  more = false,
  focusVersion = 0,
  mode = {},
  files = null,
  scheduled = null,
  silent = false,
  drafts = {},
  lookupResults = [],
  external = false,
  lastHandle = ''
const queue = new Map()
window.receive = (n, json) => {
  queue.get(n)?.(json)
  queue.delete(n)
}
async function call(op, data = {}) {
  const raw = JSON.stringify([op, { ...data, _profile: me?.active }])
  const result = window.HexNative
    ? await new Promise((resolve) => {
        queue.set(++reqId, resolve)
        HexNative.post(reqId, raw)
      })
    : await window.pywebview.api.request(raw)
  const response = JSON.parse(result)
  if (response.error) {
    if (response.retryAfter && me) syncAfter = Math.max(syncAfter, Date.now() + response.retryAfter * 1000)
    throw Object.assign(Error(response.error), { retryAfter: response.retryAfter })
  }
  return response.data
}
function toast(text) {
  clearTimeout(toastTimer)
  $('#toast').textContent = text
  $('#toast').className = 'visible'
  toastTimer = setTimeout(() => ($('#toast').className = ''), 4000)
}
function popup(title, body) {
  $('#toast').className = ''
  modal.innerHTML = `<div class="pophead"><h3>${e(title)}</h3>${btn('close', 'x', 'Закрыть')}</div>${body}<div class="error" role="alert"></div>`
  if (!modal.open) modal.showModal()
}
function confirmAction(title, text, label, fn) {
  popup(title, `<p>${e(text)}</p><button class="primary warn" id="confirm">${e(label)}</button>`)
  $('#confirm').onclick = async (ev) => {
    ev.target.disabled = true
    try {
      await fn()
      modal.close()
    } catch (err) {
      modal.close()
      toast(err.message)
    }
  }
}
function displayTheme() {
  document.body.className =
    (me?.prefs.theme === 'light' ||
    (me?.prefs.theme === 'system' && matchMedia('(prefers-color-scheme: light)').matches) ||
    (!me && light)
      ? 'light '
      : '') +
    (me?.prefs.compact ? 'compact ' : '') +
    (me?.prefs.glass ? 'glass ' : '') +
    (me?.prefs.accent || 'rose')
  applyAppearance(me?.prefs)
}
function loginKeys() {
  if (provision && !manualKeys) {
    if (provision === 'bundled') return btn('manual', '', 'Использовать свои ключи API', 'link')
    const setup =
      provision === 'android'
        ? field(
            'setup',
            'Код настройки с Windows',
            '16 цифр',
            'password',
            'inputmode=numeric maxlength=19 required',
          )
        : '<p class="stored">Ключи Telegram подключены на этом компьютере</p>' +
          btn('setupCode', 'smartphone', 'Код для Android', 'link')
    return setup + btn('manual', '', 'Ввести ключи вручную', 'link')
  }
  return `<div class="keys">${field('apiId', 'API ID', '12345678', 'text', 'required inputmode=numeric maxlength=10')}${field('apiHash', 'API Hash', '32 символа', 'password', 'required maxlength=32')}</div>
    <button type="button" data-a="keys" class="link">${ico('key-round', 16)} Получить ключи на my.telegram.org ${ico('arrow-up-right', 15)}</button>
    ${provision ? btn('manual', '', provision === 'bundled' ? 'Войти через Hexagram' : 'Использовать сохранённые ключи', 'link') : ''}`
}
function loginPage(kind = 'phone') {
  clearInterval(qrTimer)
  step = ''
  me = null
  login = kind
  displayTheme()
  root.innerHTML = `<section class="auth">
 <header>${brand}<div class="row">${btn('theme', light ? 'moon' : 'sun', 'Сменить тему')}${btn('demo', 'play', 'Деморежим', 'soft')}</div></header>
 <div class="loginWrap">
 <div class="art wallpaper">
 <div class="row">${avatar('Алиса Миронова', 1)}<div><strong>Алиса Миронова</strong><span class="sub">Деморежим</span></div></div>
 <div class="message"><div class="bubble">Привет! Как насчёт прогулки в субботу? <time>11:24</time></div></div>
 <div class="message out"><div class="bubble">Давай. На набережной? <time>11:26 ${ico('check', 14)}</time></div></div>
 <div class="message"><div class="bubble">Да, там в эти выходные будет книжная ярмарка. <time>11:28</time></div></div>
 ${btn('demo', 'messages-square', 'Открыть демочат', 'soft')}</div>
 <div class="sheet">
 <h2>${profiles.length ? 'Выберите аккаунт' : 'Вход в Hexagram'}</h2>
 ${profiles.map((p, i) => `<div class="row account">${btn('resume', p.kind === 'bot' ? 'bot' : 'user-round', p.name, 'flat grow', p.key)}${btn('forget', 'x', 'Убрать с устройства', 'icon', p.key)}</div>`).join('')}
 <p>${profiles.length ? 'Добавить аккаунт' : 'Неофициальный клиент Telegram'}</p>
 <div class="tabs">${tab('phone', 'phone', 'Телефон', login, 'login')}${tab('qr', 'qr-code', 'QR-код', login, 'login')}${tab('bot', 'bot', 'Бот', login, 'login')}</div>
 <form id="auth" autocomplete="off">
 ${
   kind === 'bot'
     ? `${field('token', 'Токен бота', 'Токен от BotFather', 'password', 'required maxlength=120')}
 <label class="consent"><input type="checkbox" required><span>Разрешаю Hexagram получать обновления бота. Это может прервать работу другого клиента с getUpdates. Webhook останется без изменений.</span></label>`
     : `${kind === 'phone' ? field('phone', 'Номер телефона', '+7 999 000 00 00', 'tel', 'required maxlength=26') : ''}
 ${loginKeys()}`
 }
 <div class="error" role="alert"></div>
 <button class="primary">${kind === 'phone' ? 'Получить код' : kind === 'qr' ? 'Показать QR-код' : 'Войти как бот'}${ico('arrow-right')}</button>
 </form>
 <div class="footnote">${ico('lock-keyhole', 15)} Сессии шифруются на этом устройстве</div>
 </div></div>
 <footer><span>Hexagram <b>0.5.2</b></span><span>Telegram API</span></footer>
 </section>`
}
async function authResult(data) {
  if (data.active) {
    await enter(data)
    return
  }
  if (data.step === 'waiting') return
  clearInterval(qrTimer)
  step = data.step
  const qr = step === 'qr',
    code = step === 'code'
  $('.sheet').innerHTML = `${btn('backLogin', 'arrow-left', 'Назад', 'flat')}
 <h2>${qr ? 'Вход по QR-коду' : code ? 'Код подтверждения' : 'Облачный пароль'}</h2>
 <p>${qr ? 'Откройте Telegram → Настройки → Устройства → Подключить устройство.' : code ? 'Введите код, полученный от Telegram. Никому его не сообщайте.' : 'Введите пароль двухэтапной аутентификации.'}</p>
 <form id="auth">${qr ? '<canvas id="qr"></canvas>' : field('value', code ? 'Код' : 'Пароль', code ? 'Код входа' : 'Пароль', 'password', code ? 'required inputmode=numeric maxlength=12' : 'required')}
 <div class="error" role="alert"></div>${qr ? '' : `<button class="primary">Продолжить ${ico('arrow-right')}</button>`}</form>`
  if (!qr) {
    $('#auth input').focus()
    return
  }
  drawQR($('#qr'), data.matrix)
  qrTimer = setInterval(async () => {
    if (pending) return
    pending = true
    try {
      const res = await call('finish', { step: 'qr' })
      if (step === 'qr') await authResult(res)
    } catch (err) {
      clearInterval(qrTimer)
      if ($('.error')) $('.error').textContent = err.message
    } finally {
      pending = false
    }
  }, 1200)
}
async function enter(data) {
  clearInterval(qrTimer)
  step = ''
  me = data
  manualKeys = false
  profiles = me.profiles
  chats = []
  msgs = []
  chat = null
  mode = {}
  drafts = {}
  openedChats = []
  showProfile = me.prefs.showPanel
  provision = me.provision || ''
  resetLibrary()
  query = ''
  lastHandle = ''
  lookupResults = []
  external = false
  dialogKind = ''
  more = false
  displayTheme()
  if (me.kind !== 'demo' && me.prefs.notifications) window.HexNative?.notifications()
  renderShell('chats')
  await refreshDialogs()
}
function renderShell(view = page) {
  $('#toast').className = ''
  page = view
  const pages = [
    ['chats', 'messages-square', 'Чаты'],
    ['search', 'search', 'Поиск'],
    ['plugins', 'puzzle', 'Плагины'],
    ['security', 'shield-check', 'Защита'],
    ['settings', 'settings', 'Настройки'],
  ]
  root.innerHTML = `<div class="app">
 <nav><div class="logo">${assets.mark}</div>${pages
   .map(
     ([id, ic, name]) =>
       (id === 'plugins'
         ? me.kind === 'bot'
           ? ''
           : btn('saved', 'bookmark', 'Избранное', 'icon rail') + ghostButton()
         : '') +
       (id === 'settings' ? '<div class="spacer"></div>' : '') +
       tab(id, ic, name, page, 'page'),
   )
   .join('')}
 ${btn('switch', 'plus', 'Аккаунты', 'icon rail')}</nav>
 <section class="work"><div id="voicebar"></div><div id="banner"></div><div id="main"></div></section></div>`
  banner()
  drawCall()
  if (view === 'chats') chatLayout()
  else if (view === 'plugins') pluginsPage()
  else if (view === 'search') searchPage()
  else settingsPage()
}
function drawQR(canvas, matrix) {
  const n = matrix.length
  canvas.width = canvas.height = n * 6
  const c = canvas.getContext('2d')
  c.fillStyle = '#fff'
  c.fillRect(0, 0, n * 6, n * 6)
  c.fillStyle = '#000'
  matrix.forEach((row, i) =>
    row.forEach((x, j) => {
      if (x) c.fillRect(j * 6, i * 6, 6, 6)
    }),
  )
}
function banner() {
  if (!me || !$('#banner')) return
  const until = me.until * 1000 > Date.now()
  $('#banner').innerHTML =
    (me.kind === 'demo' ? `<div class="demo">Деморежим ${btn('switch', '', 'Выйти', 'link')}</div>` : '') +
    (until
      ? `<div class="attention">${ico('bell-off', 16)} Коды входа · пауза до ${clock(me.until)} ${btn('restore', '', 'Вернуть звук', 'link')}</div>`
      : '') +
    (syncPaused
      ? '<div class="attention" role="status">Обновления приостановлены. Продолжим автоматически.</div>'
      : '') +
    (me.status ? `<div class="attention">${e(me.status)}</div>` : '')
}
async function boot() {
  try {
    const data = await call('boot')
    provision = data.provision || ''
    if (data.active) await enter(data)
    else {
      profiles = data.profiles
      loginPage()
    }
  } catch (err) {
    root.innerHTML =
      empty('circle-alert', 'Не удалось открыть хранилище', err.message) +
      btn('retry', 'rotate-ccw', 'Повторить', 'flat')
  }
}
let checking = false,
  syncAfter = 0,
  syncFailures = 0,
  retrySync = false,
  syncPaused = false
setInterval(async () => {
  if (!me || checking || document.hidden) return
  checking = true
  try {
    const key = me.active
    const current = chat
    const p = await call('poll', { chat: current?.id })
    if (!me || key !== me.active) return
    if (current && current === chat && $('.chatHead .who .sub'))
      $('.chatHead .who .sub').textContent = p.typing || chatSubtitle(current)
    if (JSON.stringify(me.call) !== JSON.stringify(p.call)) {
      me.call = p.call
      drawCall()
    }
    const paused = Boolean(p.retryAfter)
    if (paused) retrySync = true
    if (paused) syncAfter = Math.max(syncAfter, Date.now() + p.retryAfter * 1000)
    if (
      paused !== syncPaused ||
      p.until !== me.until ||
      p.status !== me.status ||
      (me.until && me.until * 1000 <= Date.now())
    ) {
      syncPaused = paused
      me.until = p.until
      me.status = p.status
      banner()
    }
    if (page === 'chats' && Date.now() >= syncAfter && (retrySync || p.version !== me.version)) {
      syncAfter = Date.now() + 4500
      await refreshDialogs(false, true)
      if (chat && chat === current && page === 'chats') await loadMessages(false, true)
      retrySync = false
      syncFailures = 0
      if (me?.active === key) me.version = p.version
    }
  } catch (err) {
    const wait = err.retryAfter || Math.min(90, 5 * 2 ** Math.min(syncFailures, 5))
    syncAfter = Math.max(syncAfter, Date.now() + wait * 1000)
    if (++syncFailures === 1 && !err.retryAfter) toast(err.message)
  } finally {
    checking = false
  }
}, 1800)
async function exitAccount(op) {
  const result = await call(op)
  profiles = result.profiles
  chats = []
  msgs = []
  chat = null
  openedChats = []
  resetLibrary()
  drafts = {}
  mode = {}
  files = null
  lookupResults = []
  modal.close()
  modal.innerHTML = ''
  loginPage()
}
window.goBack = () => {
  if (modal.open) modal.close()
  else if (step) {
    clearInterval(qrTimer)
    call('cancel')
    loginPage(login)
  } else if (!me) return false
  else if (page === 'appearance') renderShell('settings')
  else if (page !== 'chats') renderShell('chats')
  else if (chat) {
    chat = null
    chatLayout()
  } else return false
  return true
}
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape') {
    ev.preventDefault()
    goBack()
  }
  if (me && ev.ctrlKey && ev.key.toLowerCase() === 'k') {
    ev.preventDefault()
    renderShell('search')
  }
})
document.addEventListener('submit', async (ev) => {
  ev.preventDefault()
  const form = ev.target,
    data = Object.fromEntries(new FormData(form))
  const button = ev.submitter || form.querySelector('.primary')
  if (button?.disabled) return
  if (button) {
    button.disabled = true
    button.classList.add('loading')
  }
  try {
    if (
      ['editProfile', 'createPoll', 'folderForm', 'packSearch', 'newCommunity', 'joinInvite'].includes(
        form.id,
      )
    )
      await submitExtra(form.id, data)
    else if (form.id === 'auth') {
      pending = true
      const result = await call(step ? 'finish' : 'begin', { ...data, kind: login, step })
      await authResult(result)
    } else if (form.id === 'composer') await send()
    else if (form.id === 'lookup') await search(data)
    else if (form.id === 'find') {
      query = data.q
      await loadMessages()
    } else if (form.id === 'time') {
      scheduled = Math.floor(new Date(data.time).getTime() / 1000)
      modal.close()
      updateMode()
    }
  } catch (err) {
    if (form.querySelector('.error')) form.querySelector('.error').textContent = err.message
    else if (modal.open) modal.querySelector('.error').textContent = err.message
    else toast(err.message)
  } finally {
    pending = false
    if (button) {
      button.disabled = false
      button.classList.remove('loading')
    }
  }
})
document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('[data-a]')
  if (!b || b.disabled) return
  if (b.dataset.a === 'reveal') {
    b.classList.add('revealed')
    return
  }
  const { a, id } = b.dataset
  if (b.tagName === 'BUTTON') b.disabled = true
  try {
    if (a === 'login') {
      if (pending) return
      const keys = ['apiId', 'apiHash'].map((k) => $('#auth').elements[k]?.value || '')
      loginPage(id)
      if (id !== 'bot' && $('#auth').elements.apiId) {
        $('#auth').elements.apiId.value = keys[0]
        $('#auth').elements.apiHash.value = keys[1]
      }
    } else if (a === 'show') {
      const f = b.parentElement.querySelector('input')
      f.type = f.type === 'password' ? 'text' : 'password'
      b.innerHTML = ico(f.type === 'password' ? 'eye' : 'eye-off')
    } else if (a === 'retry') await boot()
    else if (a === 'manual') {
      const phone = $('#auth').elements.phone?.value
      manualKeys = !manualKeys
      loginPage(login)
      if (phone) $('#auth').elements.phone.value = phone
    } else if (a === 'keys') await call('link', { url: 'https://my.telegram.org/apps' })
    else if (a === 'theme') {
      light = !light
      displayTheme()
      b.innerHTML = ico(light ? 'moon' : 'sun')
    } else if (a === 'backLogin') {
      if (!pending) goBack()
    } else if (a === 'resume' && !pending) await enter(await call('resume', { key: id }))
    else if (a === 'forget')
      confirmAction(
        'Убрать с устройства?',
        'Будут удалены локальные настройки и ключи этого профиля. Сессию в Telegram можно завершить в разделе «Устройства».',
        'Убрать',
        async () => {
          profiles = (await call('forget', { key: id })).profiles
          loginPage()
        },
      )
    else if (a === 'demo' && !pending) {
      await call('cancel')
      await enter(await call('begin', { kind: 'demo' }))
    } else if (a === 'page') renderShell(id)
    else if (a === 'close') modal.close()
    else if (a === 'switch') await exitAccount('switch')
    else if (a === 'logout')
      confirmAction('Выйти из аккаунта?', 'Локальные данные этого аккаунта будут удалены.', 'Выйти', () =>
        exitAccount('logout'),
      )
    else if (a === 'restore') {
      await pref('restore')
      banner()
      if (page === 'security') settingsPage()
    } else if (features[a] && Object.hasOwn(features, a)) await features[a](id)
    else if (page === 'chats') await chatAction(a, id)
    else await toolsAction(a, id)
  } catch (err) {
    if (modal.open) modal.querySelector('.error').textContent = err.message
    else toast(err.message)
  } finally {
    b.disabled = false
  }
})
document.addEventListener('change', async (ev) => {
  const el = ev.target
  try {
    if (el.id === 'allowShots') {
      HexNative.allowScreenshots(el.checked)
      return
    }
    if (el.id === 'wallInput' || el.id === 'avatarUpload') {
      await imageInput(el)
      return
    }
    if (el.dataset.pref) {
      const val = el.type === 'checkbox' ? el.checked : el.dataset.num ? Number(el.value) : el.value
      await pref(el.dataset.pref, val)
      if (el.dataset.pref === 'showPanel') showProfile = val
      if (el.dataset.pref === 'glass' && $('#styleModes')) syncLook()
      if (el.dataset.pref === 'accent') syncLook()
      if (el.dataset.pref === 'notifications' && val) window.HexNative?.notifications()
      if (el.dataset.pref === 'guard' || el.dataset.pref === 'history') settingsPage()
    } else if (el.dataset.pid) {
      me = await call('plugin', {
        op: 'setting',
        id: el.dataset.pid,
        key: el.name,
        value: el.type === 'checkbox' ? el.checked : el.value,
      })
    } else if (el.id === 'pluginFile') {
      const file = el.files[0]
      if (!file) return
      if (file.size > 32768) throw Error('Размер плагина превышает 32 КБ.')
      await installPlugin(await file.text())
    } else if (el.id === 'upload') {
      const selected = Array.from(el.files)
      el.value = ''
      await attach(selected)
    }
  } catch (err) {
    toast(err.message)
  }
})
if (window.HexNative || window.pywebview?.api) queueMicrotask(boot)
else window.addEventListener('pywebviewready', boot, { once: true })
