// Telegram results stay separate from the dialog list until a conversation starts.
let discovery, searchDelay
const closedKeyboards = new Map()
const lastHtml = new WeakMap()
function updateHtml(node, html) {
  if (lastHtml.get(node) === html) return
  lastHtml.set(node, html)
  node.innerHTML = html
}
function resetTelegram() {
  clearTimeout(searchDelay)
  discovery = null
  closedKeyboards.clear()
  syncAfter = 0
  retrySync = false
  syncFailures = 0
  syncPaused = false
  lastRead.clear()
}
function searchDialogs() {
  clearTimeout(searchDelay)
  const input = $('#filter')
  const query = input.value.trim()
  discovery = null
  if (me.kind === 'user' && query.replace(/^@/, '').length >= 3 && !dialogKind && folderId === 0) {
    const job = (discovery = { input, query, owner: me.active, label: 'Поиск в Telegram…', rows: [] })
    searchDelay = setTimeout(async () => {
      try {
        job.rows = await call('discover', { query })
        job.label = 'В Telegram больше совпадений нет'
      } catch (err) {
        job.label = err.message
      }
      if (discovery === job && me?.active === job.owner && input === $('#filter')) renderDialogs()
    }, 550)
  }
  renderDialogs()
}
function discoveryHTML() {
  if (
    !discovery ||
    discovery.input !== $('#filter') ||
    discovery.query !== $('#filter').value.trim() ||
    dialogKind ||
    folderId !== 0
  )
    return ''
  const rows = discovery.rows.filter(
    (c) => !chats.some((x) => x.id === c.id && ((x.archived && me.prefs.hideArchive) || visibleInSearch(x))),
  )
  return rows.length
    ? '<div class="remoteTitle">Глобальный поиск</div>' +
        rows
          .map(
            (c) =>
              `<button class="chat remote" data-a="selectPeer" data-id="${c.id}">${chatAvatar(c)}<span class="grow"><strong class="cut">${e(c.title)} ${c.verified ? ico('badge-check', 15) : ''}</strong><span class="sub cut">${e(c.bot ? 'Бот' : kindName(c))}${c.handle ? ' · @' + e(c.handle) : ''}</span></span></button>`,
          )
          .join('')
    : `<div class="remoteTitle">${e(discovery.label)}</div>`
}
function visibleInSearch(c) {
  return (c.title + ' ' + (c.handle ? '@' + c.handle : ''))
    .toLowerCase()
    .includes($('#filter').value.trim().toLowerCase())
}

function keyboardRows(m) {
  return m.keyboard.rows
    .map(
      (row) =>
        '<div class="keyRow">' +
        row
          .map(
            (k) =>
              `<button type="button" data-a="telegramButton" data-id="${m.id}:${e(k.key)}" ${k.disabled ? 'disabled' : ''}>${e(k.text)}${k.web || k.link ? ico('arrow-up-right', 14) : ''}</button>`,
          )
          .join('') +
        '</div>',
    )
    .join('')
}
function inlineKeys(m) {
  return m.keyboard?.inline ? `<div class="inlineKeys ${m.out ? 'out' : ''}">${keyboardRows(m)}</div>` : ''
}
function drawKeyboard() {
  const node = $('#botKeyboard'),
    toggle = $('[data-a=toggleKeys]')
  if (!node || !toggle) return
  const source = msgs.findLast((m) => m.keyboard && !m.keyboard.inline)
  const hasKeys = source && !source.keyboard.hide && !query
  toggle.hidden = !hasKeys
  node.hidden = !hasKeys || closedKeyboards.get(chat.id) === source.id
  node.innerHTML = node.hidden ? '' : keyboardRows(source)
}
function insertDraft(value) {
  if (!$('#text')) return
  $('#text').value = value
  resizeInput()
  $('#text').focus()
}
function checkLink(url) {
  const target = new URL(url)
  if (!['https:', 'http:'].includes(target.protocol) || target.username || target.password)
    throw Error('Ссылка недоступна.')
  confirmAction('Открыть ссылку?', target.href, 'Открыть', () => call('openUrl', { url: target.href }))
}
async function copyValue(value) {
  if (navigator.clipboard) await navigator.clipboard.writeText(value)
  else {
    const tmp = document.createElement('textarea')
    tmp.value = value
    document.body.append(tmp)
    tmp.select()
    const ok = document.execCommand('copy')
    tmp.remove()
    if (!ok) throw Error('Копирование недоступно.')
  }
  toast('Скопировано')
}
Object.assign(features, {
  async archiveVisibility() {
    await pref('hideArchive', !me.prefs.hideArchive)
    $('#archiveShortcut').hidden = !me.prefs.hideArchive
    if (me.prefs.hideArchive && folderId === -1) features.folder('0')
    else renderDialogs()
    toast(me.prefs.hideArchive ? 'Архив скрыт. Открыть его можно в фильтрах.' : 'Архив виден в списке')
  },
  async selectPeer(id) {
    const owner = me.active
    const item = chats.find((c) => c.id === Number(id)) || (await call('selectPeer', { chat: id }))
    if (me?.active !== owner) return
    modal.close()
    if ($('#filter')) $('#filter').value = ''
    discovery = null
    clearTimeout(searchDelay)
    await openChat(item)
  },
  toggleKeys() {
    const source = msgs.findLast((m) => m.keyboard && !m.keyboard.inline)
    if (!source) return
    if ($('#botKeyboard').hidden) closedKeyboards.delete(chat.id)
    else closedKeyboards.set(chat.id, source.id)
    drawKeyboard()
  },
  async telegramButton(token) {
    const [id, key] = token.split(':')
    const m = msgs.find((m) => m.id === Number(id))
    const button = m?.keyboard?.rows.flat().find((b) => b.key === key)
    if (!button || button.disabled) return
    const cid = chat.id,
      owner = me.active
    const press = () => call('pressButton', { chat: cid, id, key, confirmed: !!button.web })
    if (button.phone) {
      if (!chat.bot || me.prefs.streamer)
        throw Error('Контакт можно отправить в личном чате бота с выключенным режимом стримера.')
      return confirmAction(
        'Поделиться своим номером?',
        'Бот ' + chat.title + ' получит ваше имя и номер телефона из Telegram.',
        'Отправить контакт',
        async () => {
          if (me?.active !== owner || chat?.id !== cid) return
          await call('pressButton', { chat: cid, id, key, sharePhone: true })
          if (m.keyboard.single) closedKeyboards.set(cid, m.id)
          if (chat?.id === cid) drawKeyboard()
        },
      )
    }
    if (button.web) return confirmAction('Запустить мини-приложение?', button.web, 'Открыть', press)
    const result = await press()
    if (chat?.id !== cid || me?.active !== owner) return
    if (result.poll) return features.makePoll()
    if (result.url) return checkLink(result.url)
    if (result.copy != null) return copyValue(result.copy)
    if (result.peer) return features.selectPeer(result.peer)
    if (result.draft) {
      if (!result.choose) return insertDraft(result.draft)
      popup(
        'Выберите чат',
        chats
          .filter((c) => c.kind !== 'secret' && c.kind !== 'channel')
          .map((c) => btn('inlineDest', 'message-circle', c.title, 'flat', c.id))
          .join(''),
      )
      modal.querySelectorAll('[data-a=inlineDest]').forEach(
        (b) =>
          (b.onclick = async (ev) => {
            ev.stopPropagation()
            modal.close()
            await features.selectPeer(b.dataset.id)
            if (me?.active === owner && chat?.id === Number(b.dataset.id)) insertDraft(result.draft)
          }),
      )
      return
    }
    if (result.message) {
      if (result.alert) popup('Ответ бота', `<p class="body">${e(result.message)}</p>`)
      else toast(result.message)
    }
    if (result.sent) {
      if (m.keyboard.single) closedKeyboards.set(cid, m.id)
      await loadMessages(false, true)
      drawKeyboard()
    }
  },
  async botStart() {
    const c = chat
    if (!c?.bot) return
    await call('send', { chat: c.id, text: '/start' })
    if (chat === c) await loadMessages(false, true)
  },
  botCommand(value) {
    modal.close()
    insertDraft(value + ' ')
  },
})

function formatBirth(b) {
  if (!b) return ''
  const d = new Date(b.year || 2000, b.month - 1, b.day)
  let date = d.toLocaleDateString('ru', { day: 'numeric', month: 'long' })
  if (!b.year) return date
  const now = new Date()
  const years = now.getFullYear() - b.year - Number(new Date(now.getFullYear(), b.month - 1, b.day) > now)
  const unit = { one: 'год', few: 'года', many: 'лет' }[new Intl.PluralRules('ru').select(years)]
  return date + ' ' + b.year + (years >= 0 ? ' (' + years + ' ' + unit + ')' : '')
}
function cardDetails(c, p = {}) {
  if (me.prefs.streamer || c.kind === 'secret') return ''
  function detail(icon, value, caption, extra = '') {
    if (value === undefined || value === null || value === '') return ''
    return `<div class="peerField">${ico(icon, 18)}<span class="grow">${e(value)}<span class="sub">${e(caption)}</span></span>${extra}</div>`
  }
  const linked = p.linked
  const link = linked
    ? `<div class="linkedCaption">${linked.kind === 'group' ? 'Обсуждение' : 'Канал'} ${linked.count != null ? '<small>' + Number(linked.count).toLocaleString('ru') + ' ' + (linked.kind === 'group' ? 'уч.' : 'подп.') + '</small>' : ''}</div>
    <div class="info"><button class="linkedPeer" data-a="selectPeer" data-id="${linked.id}">${chatAvatar(linked)}<span class="grow"><strong class="cut">${e(linked.title)}</strong><span class="sub cut">${e(linked.preview || (linked.handle ? '@' + linked.handle : 'Перейти'))}</span></span>${ico('chevron-right', 16)}</button></div>`
    : ''
  const handles = p.handles || (c.handle ? [c.handle] : [])
  const commands = (p.commands || [])
    .map(
      (x) =>
        `<button class="peerCommand" data-a="botCommand" data-id="${e(x.command)}"><b>${e(x.command)}</b> <span class="sub">${e(x.description)}</span></button>`,
    )
    .join('')
  return (
    link +
    `<div class="info peerFields">${
      detail('info', p.about, c.bot || c.kind !== 'private' ? 'Описание' : 'О себе') +
      (p.description !== p.about ? detail('bot', p.description, 'О боте') : '') +
      detail('phone', p.phone && '+' + p.phone.replace(/^\+/, ''), 'Телефон') +
      handles
        .map((h) =>
          detail(
            'at-sign',
            '@' + h,
            'Имя пользователя',
            p.handles ? btn('peerQr', 'qr-code', 'QR-код', 'icon', h) : '',
          ),
        )
        .join('') +
      detail('calendar-clock', formatBirth(p.birthday), 'День рождения') +
      detail('map-pin', p.address, 'Адрес в профиле') +
      detail('users', p.members, c.kind === 'channel' ? 'Подписчики' : 'Участники') +
      detail('user-round', p.monthly, 'Пользователи в месяц') +
      detail('radio', p.online, 'В сети') +
      detail('shield-check', p.admins, 'Администраторы') +
      detail('hash', c.id, 'Telegram ID') +
      (p.common ? detail('messages-square', p.common, 'Общие группы') : '') +
      (p.gifts ? detail('heart', p.gifts, 'Подарки') : '') +
      (p.policy ? btn('botPolicy', 'external-link', 'Конфиденциальность', 'flat', p.policy) : '')
    }</div>` +
    (commands ? '<h4>Команды бота</h4><div class="info">' + commands + '</div>' : '')
  )
}
async function fillProfile(target, c) {
  if (c.kind === 'secret' || me.prefs.streamer || me.kind === 'bot' || c.saved) return
  const box = target.querySelector('.peerMore'),
    owner = me.active
  if (!box || box.dataset.loaded || (target.id === 'profile' && innerWidth < 1080)) return
  box.dataset.loaded = 'true'
  try {
    const p = await call('contactInfo', { chat: c.id })
    if (owner !== me?.active || me.prefs.streamer || !box.isConnected || chat?.id !== c.id) return
    box.innerHTML = cardDetails(c, p)
    const badges = target.querySelector('.peerBadges')
    badges.innerHTML =
      (p.verified ? ico('badge-check', 16) : '') +
      (p.premium ? ico('sparkle', 15) : '') +
      (p.rating != null
        ? `<span title="Рейтинг Telegram">${ico('shield-check', 14)} ${e(p.rating)}</span>`
        : '')
    if (p.music)
      target.querySelector('.peerSong').innerHTML = btn(
        'peerMusic',
        'music',
        p.music.label,
        'songChip',
        p.music.id,
      )
  } catch (err) {
    if (box.isConnected)
      box.insertAdjacentHTML('beforeend', btn('retryProfile', 'refresh-cw', 'Обновить сведения', 'flat'))
  }
}
function openPeerCard() {
  popup('Профиль', profileBody(chat))
  fillProfile(modal, chat)
}
Object.assign(features, {
  retryProfile() {
    const target = modal.open ? modal : $('#profile')
    const box = target.querySelector('.peerMore')
    delete box.dataset.loaded
    box.innerHTML = cardDetails(chat)
    return fillProfile(target, chat)
  },
  botPolicy(url) {
    checkLink(url)
  },
  async peerQr(handle) {
    const matrix = await call('contactQr', { chat: chat.id, handle })
    popup(
      '@' + handle,
      '<canvas class="contactQr"></canvas>' + btn('contact', 'arrow-left', 'К профилю', 'flat'),
    )
    drawQR($('.contactQr'), matrix)
  },
  async peerMusic(id) {
    const owner = me.active,
      cid = chat.id
    const track = await cachedMedia({ chat: cid, id, type: 'profileMusic' })
    if (!track || me?.active !== owner || me.prefs.streamer || chat?.id !== cid) return
    popup(
      'Музыка профиля',
      '<audio controls autoplay></audio>' + btn('contact', 'arrow-left', 'К профилю', 'flat'),
    )
    modal.querySelector('audio').src = track.src
  },
})
