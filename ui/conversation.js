function clock(time) {
  const options = { hour: '2-digit', minute: '2-digit' }
  if (me.prefs.clockSeconds) options.second = '2-digit'
  return new Date(time * 1000).toLocaleTimeString('ru', options)
}
function day(t) {
  const d = new Date(t * 1000)
  return d.toDateString() === new Date().toDateString()
    ? 'Сегодня'
    : d.toLocaleDateString('ru', { day: 'numeric', month: 'long', year: 'numeric' })
}
function chatLayout() {
  $('#main').innerHTML = `<div class="columns ${chat ? 'opened' : ''}">
 <aside><div class="search">${ico('search', 18)}<input placeholder="Поиск" aria-label="Найти чат" id="filter">${me.kind === 'user' && me.prefs.showStories ? btn('socialHub', 'circle-play', 'Истории и мини-приложения') : ''}${btn('filters', 'list-filter', 'Фильтры', 'icon' + (dialogKind ? ' enabled' : ''))}${btn('new', 'square-pen', 'Новый диалог')}</div>
 <div id="folders"></div><div class="kinds" ${dialogKind ? '' : 'hidden'}>${[
   ['', 'Все'],
   ['unread', 'Новые'],
   ['muted', 'Без звука'],
   ['pinned', 'Закреплённые'],
   ['private', 'Личные'],
   ['secret', 'Секретные'],
   ['group', 'Группы'],
   ['channel', 'Каналы'],
 ]
   .map(([id, name]) => tab(id, '', name, dialogKind, 'kind'))
   .join(
     '',
   )}${me.kind !== 'bot' ? `<span id="archiveShortcut" ${me.prefs.hideArchive ? '' : 'hidden'}>${btn('folder', 'archive', 'Архив', 'icon', -1)}</span>` : ''}${btn('refresh', 'refresh-cw', 'Обновить')}</div>
 <div id="archiveRow"></div><div id="dialogs"></div></aside>
 <article class="wallpaper" id="conversation"></article><section id="profile"></section></div><div id="openTabs"></div>`
  $('#filter').oninput = searchDialogs
  renderFolders()
  renderDialogs()
  renderChat()
}
async function refreshDialogs(add = false, background = false) {
  const key = me.active
  const response = await call('dialogs', { more: add })
  if (key !== me?.active) return
  if (
    background &&
    JSON.stringify(chats) === JSON.stringify(response.items) &&
    JSON.stringify(folders) === JSON.stringify(response.folders) &&
    more === response.more
  )
    return
  chats = response.items
  folders = response.folders || []
  if (response.warning && !background) toast(response.warning)
  renderFolders()
  more = response.more
  openedChats = openedChats.filter((c) => c.kind !== 'secret' || chats.some((d) => d.id === c.id))
  if (chat) {
    const c = chats.find((d) => d.id === chat.id)
    if (!c && chat.kind === 'secret') {
      delete drafts[chat.id]
      chat = null
      msgs = []
      modal.close()
      modal.innerHTML = ''
      if (page === 'chats') chatLayout()
    } else if (c) {
      const changed = c.phase !== chat.phase
      Object.assign(chat, c)
      if (page === 'chats' && changed) renderChat()
      else drawProfile()
    }
  }
  renderDialogs()
  drawTabs()
}
function renderDialogs() {
  if (!$('#dialogs')) return
  const q = $('#filter').value.trim().toLowerCase()
  const items = visibleDialogs(q)
  const remote = discoveryHTML()
  updateHtml(
    $('#dialogs'),
    items
      .map(
        (c) => `<button class="chat ${chat?.id === c.id ? 'current' : ''}" data-a="chat" data-id="${c.id}">
 ${chatAvatar(c)}<span class="grow">
 <span class="row">${['group', 'supergroup', 'channel'].includes(c.kind) ? ico(c.kind === 'channel' ? 'megaphone' : 'users', 14) : ''}<strong class="cut">${e(c.title)}</strong>${me.prefs.showMute && isMuted(c) ? ico('bell-off', 14) : ''}<small>${c.date ? (day(c.date) === 'Сегодня' ? clock(c.date) : new Date(c.date * 1000).toLocaleDateString('ru', { day: '2-digit', month: '2-digit' })) : ''}</small></span>
 <span class="row"><span class="cut preview">${me.prefs.showPreviews ? e(c.preview || 'Нет сообщений') : e(kindName(c))}</span>${me.prefs.showPins && isPinned(c) ? ico('pin', 14) : ''}${c.unread || c.unreadMark ? `<b class="badge ${isMuted(c) ? 'quiet' : ''}">${Number(c.unread) || '•'}</b>` : ''}</span>
 </span></button>`,
      )
      .join('') +
      remote +
      (more ? btn('more', '', 'Загрузить ещё', 'flat center') : '') +
      (!items.length && !remote
        ? empty(
            'messages-square',
            q ? 'Ничего не найдено' : me.kind === 'bot' ? 'Ожидаем сообщения боту' : 'Пока нет чатов',
            me.kind === 'bot' ? 'В списке появятся новые диалоги.' : '',
          )
        : ''),
  )
}
async function openChat(item) {
  if (!item) throw Error('Диалог больше недоступен.')
  if (chat && $('#text') && !mode.edit && chat.kind !== 'secret') drafts[chat.id] = $('#text').value
  if (!openedChats.some((c) => c.id === item.id)) openedChats.push(item)
  chat = item
  query = ''
  msgs = []
  mode = {}
  offset = 0
  files = null
  scheduled = null
  silent = false
  if (page !== 'chats') renderShell('chats')
  else {
    $('.columns').classList.add('opened')
    renderDialogs()
    renderChat()
  }
  await loadMessages()
  if (window.innerWidth >= 760) $('#text')?.focus()
}
function chatSubtitle(c) {
  return (c.status || kindName(c)) + (isMuted(c) ? ' · без звука' : '') + (me.prefs.ghost ? ' · призрак' : '')
}
function renderChat() {
  const c = chat
  drawProfile()
  drawTabs()
  if (!c) {
    $('#conversation').innerHTML =
      `<div class="welcome">${assets.mark}<h2>Hexagram</h2><p>Выберите чат или найдите собеседника</p>${btn('new', 'square-pen', 'Новый диалог', 'soft')}</div>`
    return
  }
  const secret = c.kind === 'secret',
    waiting = secret && c.phase !== 'active'
  const head = `<div class="chatHead">${btn('back', 'arrow-left', 'К списку', 'icon mobile')}
 <button class="who grow" data-a="contact"><span class="mobile">${chatAvatar(c)}</span><span class="grow"><strong class="cut">${e(c.title)}</strong><span class="sub cut">${e(chatSubtitle(c))}</span></span></button>
 ${me.kind === 'user' && me.prefs.showCall && !secret && groupKind(c) ? btn('room', 'radio', 'Групповой звонок') : ''}
 ${me.kind === 'user' && me.prefs.showCall && c.callable ? btn('videoDial', 'video', 'Видеозвонок') : ''}
 ${waiting ? '' : btn('find', 'search', 'Найти в чате')}${c.callable && me.prefs.showCall ? btn('dial', 'phone', 'Позвонить') : ''}
 ${btn('profile', 'panel-right', 'Профиль', 'icon wide')}${secret && !waiting ? btn('secretKey', 'key-round', 'Сверить ключ') : ''}
 ${btn('details', 'ellipsis-vertical', 'Действия чата')}</div>`
  if (waiting) {
    $('#conversation').innerHTML = head + secretWaiting(c)
    return
  }
  $('#conversation').innerHTML =
    head +
    `
 <form hidden id="find"><input name="q" value="${e(query)}" placeholder="Поиск по сообщениям" aria-label="Поиск по сообщениям"><button class="icon" aria-label="Искать">${ico('search')}</button>${btn('endFind', 'x', 'Закрыть поиск')}</form>
 <div id="stream"></div>
 <div class="composerBox"><div id="mode"></div><div id="calculation"></div>
 <form id="composer">
 ${me.kind === 'user' && !secret ? btn('attach', 'paperclip', 'Прикрепить файл') + '<input type="file" id="upload" multiple hidden>' : ''}
 <textarea id="text" ${secret ? 'autocomplete="off" spellcheck="false" autocorrect="off"' : ''} placeholder="Сообщение" aria-label="Сообщение" maxlength="4096" rows="1">${e(drafts[c.id] || '')}</textarea>
 <span id="counter"></span>
 <button type="button" class="icon" data-a="toggleKeys" aria-label="Клавиатура бота" hidden>${ico('keyboard')}</button>
 ${me.kind === 'user' && !secret ? btn('record', 'mic', 'Голосовое сообщение') : ''}
 ${me.kind === 'user' && !secret ? btn('packs', 'sticker', 'Стикеры') : ''}
 ${me.prefs.showEmoji ? btn('emoji', 'smile', 'Эмодзи') : ''}
 ${secret ? '' : btn('options', 'clock-3', 'Параметры отправки')}
 <button class="send" aria-label="Отправить">${ico('send-horizontal', 22)}</button>
 </form><div id="botKeyboard" hidden></div></div>`
  let lastAction = 0
  $('#text').oninput = () => {
    resizeInput()
    if (me.kind === 'user' && !me.prefs.ghost && Date.now() - lastAction > 5000 && !mode.edit) {
      lastAction = Date.now()
      call('typing', { chat: c.id }).catch(() => {})
    }
  }
  $('#text').onkeydown = (ev) => {
    if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing && innerWidth >= 760) {
      ev.preventDefault()
      $('#composer').requestSubmit()
    }
  }
  updateMode()
  resizeInput()
  drawMessages()
}
// Parse only arithmetic. Never run the user's text as JavaScript.
function calculate(input) {
  if (input.length > 140 || !input.startsWith('=') || !/^[\d\s.,+*/()-]+$/.test(input.slice(1))) return
  const tokens =
    input
      .slice(1)
      .replaceAll(',', '.')
      .match(/\d+\.?\d*|\.\d+|[^\s]/g) || []
  let i = 0
  function term() {
    const t = tokens[i++]
    if (t === '-') return -term()
    if (t === '+') return term()
    if (t === '(') {
      const n = sum()
      return tokens[i++] === ')' ? n : NaN
    }
    return Number(t)
  }
  function product() {
    let n = term()
    while (tokens[i] === '*' || tokens[i] === '/') n = tokens[i++] === '*' ? n * term() : n / term()
    return n
  }
  function sum() {
    let n = product()
    while (tokens[i] === '+' || tokens[i] === '-') n = tokens[i++] === '+' ? n + product() : n - product()
    return n
  }
  const result = sum()
  if (i === tokens.length && Number.isFinite(result)) return Number(result.toPrecision(14))
}
function resizeInput() {
  const box = $('#text')
  box.style.height = 'auto'
  box.style.height = Math.min(145, box.scrollHeight) + 'px'
  $('#counter').textContent = box.value.length || ''
  const value = calculate(box.value)
  $('#calculation').innerHTML =
    value === undefined ? '' : btn('calculate', 'check', 'Вставить результат · ' + value, 'flat', value)
  if (!mode.edit && chat.kind !== 'secret') drafts[chat.id] = box.value
}
function updateMode() {
  const bits = [
    mode.edit ? 'Редактирование' : mode.reply ? 'Ответ · ' + mode.preview : '',
    Array.isArray(files) ? `Альбом · ${files.length} · ${files.map((f) => f.name).join(', ')}` : files?.name,
    silent ? 'Без звука' : '',
    scheduled ? new Date(scheduled * 1000).toLocaleString('ru') : '',
  ].filter(Boolean)
  $('#mode').innerHTML = bits.length
    ? `<span class="cut">${e(bits.join(' · '))}</span>${btn('reset', 'x', 'Сбросить')}`
    : ''
}
const lastRead = new Map()
async function loadMessages(older = false, update = false) {
  if (!chat || !$('#stream')) return
  const id = chat.id,
    version = ++focusVersion
  if (!older && !update && !msgs.length) $('#stream').innerHTML = '<div class="spinner"></div>'
  try {
    const result = await call('messages', { chat: id, offset: older ? offset : 0, query })
    if (chat?.id !== id || version !== focusVersion || !$('#stream')) return
    const area = $('#stream'),
      dist = area.scrollHeight - area.scrollTop
    const end = dist <= area.clientHeight + 110
    const previous = update ? JSON.stringify(msgs) : null
    if (update && chat.kind !== 'secret' && msgs.length >= 50 && result.items.length) {
      const first = result.items[0].id
      msgs = [...msgs.filter((m) => m.id < first), ...result.items]
    } else {
      msgs = older ? [...result.items, ...msgs] : result.items
      offset = result.offset
    }
    const redraw =
      !update ||
      area.dataset.seen !== String(chat.seen) ||
      previous !== JSON.stringify(msgs) ||
      !area.querySelector('.message,.event,.empty')
    if (redraw) drawMessages()
    if (redraw && older) area.scrollTop = area.scrollHeight - dist
    else if (redraw && update && !end) area.scrollTop = Math.max(0, area.scrollHeight - dist)
    if (!me.prefs.ghost && !older && !query && msgs.length && !document.hidden && (!update || end)) {
      const latest = msgs.at(-1)
      if (update && lastRead.get(id) === latest.id) return
      try {
        await call('read', { chat: id, id: latest.id })
      } catch {
        return
      }
      lastRead.set(id, latest.id)
      const c = chats.find((c) => c.id === id)
      if (c) {
        c.unread = 0
        c.unreadMark = false
      }
      renderDialogs()
    }
  } catch (err) {
    if (chat?.id !== id || version !== focusVersion) return
    if ($('#stream') && !update && !msgs.length)
      $('#stream').innerHTML =
        empty('circle-alert', err.message) + btn('refresh', '', 'Повторить', 'flat center')
    else throw err
  }
}
setInterval(() => {
  if (chat?.kind === 'secret' && msgs.some((m) => m.expires && m.expires * 1000 <= Date.now())) {
    msgs = msgs.filter((m) => !m.expires || m.expires * 1000 > Date.now())
    if ($('#stream')) drawMessages()
  }
}, 500)
function isAlbumItem(m) {
  return m.album && !m.ephemeral && ['photo', 'video'].includes(m.kind)
}
function messageBatches(rows) {
  const result = []
  for (const m of rows) {
    const batch = result.at(-1)
    const prev = batch?.[0]
    if (
      prev &&
      isAlbumItem(m) &&
      isAlbumItem(prev) &&
      prev.album === m.album &&
      prev.chat === m.chat &&
      prev.out === m.out &&
      prev.sender === m.sender &&
      batch.length < 10
    ) {
      batch.push(m)
    } else result.push([m])
  }
  return result
}
function drawMessages() {
  const stream = $('#stream')
  if (chat?.kind === 'secret') {
    msgs = msgs.filter((m) => !m.expires || m.expires * 1000 > Date.now())
  }
  let date = ''
  stream.dataset.seen = String(chat.seen)
  stream.innerHTML =
    (offset ? btn('older', 'history', 'Ранее', 'soft center') : '') +
    messageBatches(msgs)
      .map((batch, i, batches) => {
        const m = batch[0]
        const album = batch.length > 1
        const label = day(m.date),
          dd = label !== date ? `<div class="date">${label}</div>` : ''
        date = label
        if (m.kind === 'service')
          return (
            dd +
            `<div class="event">${e([m.sender, m.media, m.text].filter(Boolean).join(' · '))}<time>${clock(m.date)}</time></div>`
          )
        const ref =
          m.quote || (m.reply ? msgs.find((x) => x.id === m.reply)?.text || 'Сообщение №' + m.reply : '')
        return (
          dd +
          `<div class="message ${m.out ? 'out' : ''} ${!dd && batches[i - 1]?.[0].out === m.out ? 'joined' : ''}">
   <div class="bubble" ${chat.kind === 'secret' ? '' : `data-a="message" data-id="${e(m.id)}" tabindex="0" role="button" aria-label="Действия сообщения"`}>
    ${!['private', 'secret'].includes(chat.kind) && !m.out ? `<strong>${e(m.sender)}</strong>` : ''}
    ${ref ? `<div class="quote cut">${e(ref)}</div>` : ''}
    ${m.forwarded ? '<small>Переслано</small>' : ''}
    ${album ? `<div class="album">${batch.map(mediaHTML).join('')}</div>` : mediaHTML(m)}
    ${
      album
        ? batch
            .filter((item) => item.text)
            .map(
              (item) =>
                `<span class="body caption" data-a="message" data-id="${item.id}">${formatText(item)}</span>`,
            )
            .join('')
        : `<span class="body">${formatText(m)}</span>`
    }
    <time>${m.pinned ? ico('pin', 12) : ''}${m.views ? ico('eye', 12) + e(m.views) : ''}${m.edited ? 'изм. ' : ''}${clock(m.date)} ${m.out ? ico(chat.seen >= m.id ? 'check-check' : 'check', 15) : ''}</time>
    ${m.reactions?.length ? `<div class="reactions">${e(m.reactions.join('  '))}</div>` : ''}</div>${me.prefs.quickActions && chat.kind !== 'secret' ? `<div class="quick">${btn('fastReply', 'reply', 'Ответить', 'icon', m.id)}${btn('fastReact', 'heart', 'Поставить реакцию', 'icon', m.id)}</div>` : ''}</div>${inlineKeys(m)}`
        )
      })
      .join('') +
    (!msgs.length && chat.bot && !query && me.kind === 'user'
      ? btn('botStart', 'play', 'Запустить бота', 'soft center')
      : !msgs.length
        ? empty('messages-square', query ? 'Ничего не найдено' : 'Нет сообщений', '')
        : '')
  drawKeyboard()
  stream.scrollTop = stream.scrollHeight
  stream.querySelectorAll('.bubble').forEach((el) => {
    el.onkeydown = (ev) => {
      if (ev.target !== el) return
      if (ev.key === 'Enter') el.click()
    }
  })
}
async function attach(selection) {
  if (!selection.length) return
  files = null
  updateMode()
  if (selection.length > 10) throw Error('Выберите до 10 вложений.')
  if (selection.some((f) => !f.size) || selection.reduce((n, f) => n + f.size, 0) > 8 * 1024 ** 2)
    throw Error('Выберите непустые файлы общим размером до 8 МБ.')
  if (selection.length > 1 && selection.some((f) => !/\.(jpe?g|png|mp4)$/i.test(f.name)))
    throw Error('Для альбома выберите фото JPEG, PNG или видео MP4.')
  const target = chat
  const read = (file) =>
    new Promise((ok, fail) => {
      const reader = new FileReader()
      reader.onload = () => ok({ name: file.name, bytes: reader.result.split(',')[1] })
      reader.onerror = () => fail(Error('Не удалось прочитать файл.'))
      reader.readAsDataURL(file)
    })
  const data = await Promise.all(selection.map(read))
  if (chat !== target || mode.edit) return
  files = data.length === 1 ? data[0] : data
  updateMode()
}
async function send() {
  const target = chat
  const text = $('#text').value
  if (!text.trim() && !files) return
  await call('send', {
    chat: target.id,
    text,
    reply: mode.reply,
    quote: mode.quote,
    quoteOffset: mode.quoteOffset,
    edit: mode.edit,
    file: files,
    schedule: scheduled,
    silent,
  })
  if (scheduled) toast('Отправка запланирована')
  drafts[target.id] = ''
  if (chat === target && $('#text')) {
    if ($('#text').value === text) $('#text').value = ''
    mode = {}
    files = null
    silent = false
    scheduled = null
    query = ''
    $('#find').hidden = true
    updateMode()
    resizeInput()
    await loadMessages()
  }
  await refreshDialogs()
}
async function chatAction(a, id) {
  if (a === 'calculate') {
    $('#text').value = id
    resizeInput()
    $('#text').focus()
  }
  if (a === 'new') {
    if (me.kind === 'bot') {
      popup(
        'Написать от бота',
        `<p>Укажите числовой ID чата, где бот может отправлять сообщения.</p><input id="botId" placeholder="ID чата">${btn('botChat', 'arrow-right', 'Открыть', 'primary')}`,
      )
    } else if (me.kind === 'user') newConversation()
    else renderShell('search')
  }
  if (a === 'botChat') {
    const value = $('#botId').value.trim()
    if (!/^-?\d{1,16}$/.test(value) || !Number.isSafeInteger(Number(value))) throw Error('Проверьте ID чата.')
    modal.close()
    await openChat({ id: Number(value), title: value, kind: 'private' })
  }
  if (a === 'refresh') {
    await refreshDialogs()
    if (chat) await loadMessages()
  }
  if (a === 'more') await refreshDialogs(true)
  if (a === 'kind') {
    dialogKind = id
    $('[data-a=filters]').classList.toggle('enabled', !!id)
    if (!id) $('.kinds').hidden = true
    document
      .querySelectorAll('.kinds button')
      .forEach((x) => x.classList.toggle('selected', x.dataset.id === id))
    searchDialogs()
  }
  if (a === 'chat') await openChat(chats.find((c) => c.id === Number(id)))
  if (a === 'back') {
    chat = null
    chatLayout()
  }
  if (a === 'older') await loadMessages(true)
  if (a === 'attach') {
    if (mode.edit) throw Error('Завершите редактирование.')
    popup(
      'Вложение',
      flat('uploadPick', 'paperclip', 'Фото, видео или файл') +
        flat('circle', 'video', 'Записать видеокружок'),
    )
  }
  if (a === 'uploadPick') {
    modal.close()
    $('#upload').click()
  }
  if (a === 'find') {
    $('#find').hidden = false
    $('#find input').focus()
  }
  if (a === 'endFind') {
    $('#find').hidden = true
    query = ''
    await loadMessages()
  }
  if (a === 'reset') {
    if (mode.edit) $('#text').value = drafts[chat.id] || ''
    files = null
    mode = {}
    silent = false
    scheduled = null
    updateMode()
    resizeInput()
  }
  if (a === 'details') {
    if (chat.kind === 'secret') {
      popup(chat.title, secretActions(chat))
      return
    }
    const muted = isMuted(chat)
    popup(
      chat.title,
      btn('mute', muted ? 'bell' : 'bell-off', muted ? 'Включить уведомления' : 'Без звука', 'flat') +
        (me.kind === 'user' && groupKind(chat) ? flat('admin', 'users', 'Управление сообществом') : '') +
        (me.kind === 'user'
          ? flat('peerStories', 'circle-play', 'Истории профиля') +
            (chat.bot
              ? flat('miniForm', 'blocks', 'Мини-приложение', chat.handle ? '@' + chat.handle : '')
              : '')
          : '') +
        (me.kind === 'user' && groupKind(chat) ? flat('room', 'radio', 'Групповой звонок') : '') +
        (chat.callable ? flat('videoDial', 'video', 'Видеозвонок') : '') +
        organizerMenu(chat) +
        (chat.callable ? btn('secretStart', 'lock-keyhole', 'Создать секретный чат', 'flat') : '') +
        (me.prefs.history ? btn('journal', 'history', 'Правки и удаления', 'flat') : '') +
        btn('refreshClose', 'refresh-cw', 'Обновить', 'flat'),
    )
  }
  if (a === 'refreshClose') {
    modal.close()
    await loadMessages()
  }
  if (a === 'mute') {
    if (me.kind !== 'bot' && chat.kind !== 'secret') return muteMenu()
    await pref('muted', chat.id)
    modal.close()
    renderChat()
    renderDialogs()
  }
  if (a === 'journal') {
    const rows = await call('journal', { chat: chat.id })
    popup(
      'История изменений',
      rows.length
        ? rows
            .map(
              (r) =>
                `<div class="log"><small>${day(r.date)} · ${clock(r.date)} · ${r.removed ? 'удалено' : 'изменено'}</small><p>${[...r.previous, r.text].map(e).join('<br>↓<br>')}</p></div>`,
            )
            .join('')
        : empty('history', 'Нет записей'),
    )
  }
  if (a === 'options')
    popup(
      'Отправка',
      (me.kind === 'user' ? flat('socialHub', 'circle-play', 'Истории и мини-приложения') : '') +
        (me.kind !== 'bot' ? btn('makePoll', 'chart-no-axes-column', 'Создать опрос', 'flat') : '') +
        (me.kind === 'user' ? btn('dice', 'dice-5', 'Бросить кубик', 'flat') : '') +
        btn('silent', 'bell-off', silent ? 'Включить звук' : 'Отправить без звука', 'flat') +
        (me.kind === 'user' && !mode.edit
          ? `<form id="time">${field('time', 'Отправить позже', '', 'datetime-local', 'required')}<button class="primary">Запланировать</button></form>`
          : ''),
    )
  if (a === 'silent') {
    silent = !silent
    modal.close()
    updateMode()
  }
  if (a === 'message') {
    const m = msgs.find((x) => x.id === Number(id))
    if (!m) return
    popup(
      'Сообщение',
      `<div class="emoji">${['👍', '❤️', '🔥', '👏', ''].map((x) => btn('reaction', '', x || '×', 'flat', x)).join('')}</div>` +
        mediaActions(m) +
        (me.kind === 'user' && chat.canDelete && !m.out
          ? flat('adminDelete', 'trash-2', 'Удалить для всех', id)
          : '') +
        (me.kind === 'user' && m.text && !m.restricted
          ? flat('quoteReply', 'reply', 'Цитировать фрагмент', id)
          : '') +
        btn('reply', 'reply', 'Ответить', 'flat', id) +
        (m.restricted ? '' : btn('copy', 'copy', 'Копировать', 'flat', id)) +
        (me.kind === 'user' && !m.restricted
          ? btn('forward', 'send-horizontal', 'Переслать', 'flat', id) +
            (m.text ? btn('translate', 'earth', 'Перевести через Telegram', 'flat', id) : '')
          : '') +
        (m.out
          ? btn('edit', 'pen-line', 'Изменить', 'flat', id) +
            btn('delete', 'trash-2', 'Удалить', 'flat danger', id)
          : ''),
    )
    modal.dataset.message = id
  }
  if (a === 'translate')
    popup(
      'Язык перевода',
      [
        ['ru', 'Русский'],
        ['en', 'Английский'],
        ['de', 'Немецкий'],
        ['fr', 'Французский'],
        ['es', 'Испанский'],
        ['zh', 'Китайский'],
      ]
        .map(([code, name]) => btn('language', '', name, 'flat', code))
        .join(''),
    )
  if (a === 'language') {
    const result = await call('translate', {
      chat: chat.id,
      id: Number(modal.dataset.message),
      lang: id,
      rich: true,
    })
    popup('Перевод', `<p class="body">${formatText(result)}</p>`)
  }
  if (a === 'forward') {
    popup(
      'Куда переслать?',
      btn('target', 'bookmark', 'Избранное', 'flat', 'me') +
        chats
          .filter((c) => c.id !== 777000 && c.kind !== 'secret')
          .map((c) => btn('target', 'messages-square', c.title, 'flat', c.id))
          .join(''),
    )
  }
  if (a === 'target') {
    const mid = Number(modal.dataset.message)
    const dest = id === 'me' ? 'Избранное' : chats.find((c) => c.id === Number(id)).title
    confirmAction('Переслать сообщение?', dest, 'Переслать', async () => {
      await call('forward', { chat: chat.id, id: mid, target: id })
      toast('Переслано')
    })
  }
  if (a === 'photo') {
    const img = await call('photo', { chat: chat.id, id: Number(id) })
    popup('Фото', `<img width="100%" alt="Фото" src="data:image/jpeg;base64,${img}">`)
  }
  if (a === 'reaction') {
    await call('react', { chat: chat.id, id: Number(modal.dataset.message), emoji: id })
    modal.close()
    await loadMessages()
  }
  if (a === 'delete')
    confirmAction(
      'Удалить сообщение?',
      'Это действие нельзя отменить. Сообщение будет удалено для всех.',
      'Удалить',
      async () => {
        await call('delete', { chat: chat.id, id: Number(id) })
        await loadMessages()
        await refreshDialogs()
      },
    )
  if (['reply', 'edit', 'copy'].includes(a)) {
    const m = msgs.find((x) => x.id === Number(id))
    modal.close()
    if (a === 'copy') {
      return copyValue(m.text)
    }
    if (a === 'reply') mode = { reply: m.id, preview: m.text || m.media }
    else {
      mode = { edit: m.id }
      $('#text').value = m.text
      files = null
      scheduled = null
      silent = false
    }
    updateMode()
    resizeInput()
    $('#text').focus()
  }
}
