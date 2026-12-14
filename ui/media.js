const mediaCache = new Map(),
  mediaPending = new Map()
let mediaEpoch = 0
function invalidateMedia() {
  ++mediaEpoch
  mediaCache.clear()
  mediaPending.clear()
}
function personAvatar(c) {
  if (!me?.prefs.avatars || !c.avatar || me.prefs.streamer) return avatar(c.title, c.id)
  const initial = avatar(c.title, c.id)
  return initial.replace(
    '</span>',
    `<img alt="" class="portrait" data-load="avatar" data-chat="${c.id}" data-photo="${e(c.avatar)}"></span>`,
  )
}
async function fetchMedia(request) {
  const account = me.active,
    epoch = mediaEpoch
  let chunk = await call('asset', request)
  if (!chunk) return null
  const mime = chunk.mime,
    parts = [chunk.data]
  while (chunk.next) {
    if (me?.active !== account || epoch !== mediaEpoch) return null
    chunk = await call('chunk', { key: chunk.key, offset: chunk.next })
    parts.push(chunk.data)
  }
  return me?.active === account && epoch === mediaEpoch
    ? { mime, src: 'data:' + mime + ';base64,' + parts.join('') }
    : null
}
function cachedMedia(req) {
  const key = JSON.stringify(req),
    epoch = mediaEpoch
  if (mediaCache.has(key)) return Promise.resolve(mediaCache.get(key))
  if (mediaPending.has(key)) return mediaPending.get(key)
  const result = fetchMedia(req)
    .then((data) => {
      if (epoch === mediaEpoch && data && data.src.length < 900000) {
        mediaCache.set(key, data)
        if (mediaCache.size > 100) mediaCache.delete(mediaCache.keys().next().value)
      }
      return data
    })
    .finally(() => mediaPending.delete(key))
  mediaPending.set(key, result)
  return result
}
function animateSticker(node, media) {
  const target = document.createElement('div')
  target.className = 'thumb ready tgs'
  node.replaceWith(target)
  const json = new TextDecoder().decode(
    Uint8Array.from(atob(media.src.split(',')[1]), (ch) => ch.charCodeAt(0)),
  )
  const data = JSON.parse(json)
  const player = lottie.loadAnimation({
    container: target,
    renderer: 'canvas',
    animationData: data,
    autoplay: !!me?.prefs.motion && !matchMedia('(prefers-reduced-motion: reduce)').matches,
    loop: true,
  })
  target.cleanup = () => player.destroy()
}
const previews = new IntersectionObserver(
  (entries) => {
    for (const { target: node, isIntersecting } of entries) {
      if (!isIntersecting || !node.isConnected) continue
      previews.unobserve(node)
      const d = node.dataset
      const req = {
        type: d.load,
        chat: Number(d.chat || 0),
        id: d.mid || '0',
        key: d.photo || '',
        preview: true,
      }
      cachedMedia(req)
        .then((media) => {
          if (!media || !node.isConnected) return
          if (media.mime === 'application/x-tgsticker') {
            animateSticker(node, media)
          } else if (media.mime.startsWith('image/')) {
            node.src = media.src
            node.classList.add('ready')
          } else if (media.mime === 'video/webm') {
            const video = document.createElement('video')
            video.muted = true
            video.loop = true
            video.autoplay = me.prefs.motion
            video.playsInline = true
            video.src = media.src
            video.className = 'thumb ready'
            node.replaceWith(video)
          }
        })
        .catch(() => {})
    }
  },
  { rootMargin: '80px' },
)
new MutationObserver((records) => {
  for (const record of records)
    for (const node of record.removedNodes) {
      if (node.nodeType !== 1 || node.isConnected) continue
      previews.unobserve(node)
      node.cleanup?.()
      for (const child of node.querySelectorAll('[data-load],.tgs')) {
        previews.unobserve(child)
        child.cleanup?.()
      }
    }
  for (const record of records)
    for (const node of record.addedNodes) {
      if (node.nodeType !== 1) continue
      if (node.matches('[data-load]')) previews.observe(node)
      for (const img of node.querySelectorAll('[data-load]')) previews.observe(img)
    }
}).observe(document.body, { childList: true, subtree: true })
function formatText(m) {
  const text = m.text || ''
  if (!m.formats?.length) return e(text)
  const points = new Set([0, text.length])
  const spans = m.formats.filter((x) => x.start >= 0 && x.start < x.end && x.end <= text.length)
  spans.forEach((x) => {
    points.add(x.start)
    points.add(x.end)
  })
  const indices = [...points].sort((a, b) => a - b)
  return indices
    .slice(0, -1)
    .map((start, i) => {
      let html = e(text.slice(start, indices[i + 1]))
      for (const x of spans) {
        if (x.start > start || x.end <= start) continue
        const cls = {
          Bold: 'bold',
          Italic: 'italic',
          Underline: 'underline',
          Strike: 'strike',
          Code: 'mono',
          Pre: 'mono',
          Blockquote: 'quoted',
          Mention: 'mention',
          Hashtag: 'mention',
        }[x.tag]
        if (cls) html = `<span class="${cls}">${html}</span>`
        if (x.tag === 'Spoiler') html = `<span class="spoiler" data-a="reveal">${html}</span>`
        if (['Url', 'TextUrl'].includes(x.tag)) html = urlLink(x.url || text.slice(x.start, x.end), html)
      }
      return html
    })
    .join('')
}
function urlLink(url, label) {
  if (!/^https?:\/\//i.test(url)) return label
  return `<span class="mention" role="link" tabindex="0" data-a="openUrl" data-id="${e(url)}">${label}</span>`
}
function bytesLabel(n) {
  return n >= 1048576 ? (n / 1048576).toFixed(1) + ' МБ' : Math.ceil(n / 1024) + ' КБ'
}
const filesSupported = ['photo', 'video', 'voice', 'round', 'audio', 'document', 'sticker', 'gif']
function playable(m) {
  return filesSupported.includes(m.kind) && !m.ephemeral
}
function mediaHTML(m) {
  if (!m.media) return ''
  if (m.ephemeral) return `<div class="media">${ico('timer')}Одноразовое вложение · откройте в Telegram</div>`
  if (m.kind === 'poll' && m.answers)
    return `<div class="poll"><b>${e(m.question)}</b><span class="sub">${m.quiz ? 'Викторина' : m.multiple ? 'Несколько вариантов' : 'Опрос'}</span>
 ${m.answers.map((a, i) => `<button type="button" data-a="choice" data-id="${m.id},${i}" class="answer ${a.chosen ? 'chosen' : ''}" ${m.closed ? 'disabled' : ''}><span class="grow">${e(a.text)}</span>${a.chosen ? ico('check', 16) : ''}<b>${e(a.votes)}</b></button>`).join('')}
 ${m.multiple && !m.closed ? btn('vote', 'check', 'Проголосовать', 'flat', m.id) : ''}
 <span class="sub">${m.closed ? 'Завершён · ' : ''}Голосов · ${m.votes}</span></div>`
  const isFile = playable(m),
    canPreview =
      ['photo', 'round', 'gif', 'video', 'sticker'].includes(m.kind) && me.prefs.autoMedia && !m.spoiler
  const icon =
    {
      photo: 'image',
      sticker: 'sticker',
      round: 'circle-play',
      gif: 'film',
      video: 'circle-play',
      audio: 'headphones',
      voice: 'circle-play',
      contact: 'contact',
      geo: 'map-pin',
      venue: 'map-pin',
      webpage: 'link-2',
    }[m.kind] || 'file-text'
  const label = [
    m.spoiler ? 'Спойлер' : null,
    m.emoji,
    m.filename && m.kind === 'document' ? m.filename : m.media,
    m.duration,
    m.size && m.kind !== 'sticker' ? bytesLabel(m.size) : null,
  ]
    .filter(Boolean)
    .map(e)
    .join(' · ')
  return `<div class="attachment ${e(m.kind)}" ${isFile ? `data-a="${m.kind === 'document' ? 'fileMenu' : 'viewMedia'}" data-id="${m.id}"` : ''}>
 ${canPreview ? `<img class="thumb" alt="" data-load="message" data-chat="${m.chat}" data-mid="${m.id}">` : ''}
 <div class="mediaTitle">${ico(icon, 18)}<span>${m.url ? urlLink(m.url, label) : label}</span></div>
 ${m.detail ? `<div class="body">${e(m.detail)}</div>` : ''}</div>`
}
function mediaActions(m) {
  return (
    (playable(m) && m.kind !== 'document' ? btn('viewMedia', 'circle-play', 'Открыть', 'flat', m.id) : '') +
    (me.kind === 'user' && playable(m) && !m.restricted
      ? btn('saveFile', 'download', 'Сохранить файл', 'flat', m.id)
      : '') +
    (m.hasPack && me.kind === 'user' ? btn('packFrom', 'sticker', 'Открыть стикерпак', 'flat', m.id) : '') +
    (me.kind === 'user'
      ? btn(
          'pinMsg',
          m.pinned ? 'pin-off' : 'pin',
          m.pinned ? 'Открепить сообщение' : 'Закрепить сообщение',
          'flat',
          m.id,
        )
      : '')
  )
}
async function showPack(params) {
  const c = chat
  const pack = await call('pack', params)
  if (c !== chat) return
  popup(
    pack.title,
    `<div class="stickerGrid">${pack.items.map((s) => `<button data-a="sendSticker" data-id="${s.id}" title="${e(s.emoji || 'Отправить стикер')}" aria-label="Отправить стикер ${e(s.emoji)}"><span>${e(s.emoji || '…')}</span><img alt="" class="thumb" data-load="sticker" data-mid="${s.id}"></button>`).join('')}</div>` +
      btn(
        pack.installed ? 'removePack' : 'addPack',
        pack.installed ? 'x' : 'plus',
        pack.installed ? 'Убрать набор' : 'Добавить набор',
        'flat',
        pack.id,
      ) +
      btn('packs', 'arrow-left', 'К наборам', 'flat'),
  )
}
function rowById(id) {
  const row = msgs.find((m) => String(m.id) === String(id))
  if (!row) throw Error('Обновите переписку.')
  return row
}
async function refreshAfterMedia() {
  modal.close()
  await loadMessages()
  await refreshDialogs()
}
async function vote(mid, choices) {
  const m = rowById(mid)
  if (!choices.length) throw Error('Отметьте варианты ответа.')
  const selected = choices.map((i) => m.answers[i].text).join(', ')
  confirmAction('Проголосовать?', selected, 'Отправить голос', async () => {
    await call('vote', { chat: chat.id, id: mid, choices })
    await loadMessages()
  })
}
Object.assign(features, {
  reveal() {},
  openUrl(url) {
    const target = new URL(url)
    if (!['https:', 'http:'].includes(target.protocol)) throw Error('Ссылка не поддерживается.')
    confirmAction('Открыть в браузере?', target.href, 'Открыть', () => call('openUrl', { url: target.href }))
  },
  fileMenu(id) {
    return chatAction('message', id)
  },
  async viewMedia(id) {
    const m = rowById(id),
      c = chat
    const album = isAlbumItem(m) ? messageBatches(msgs).find((batch) => batch.includes(m)) : null
    const index = album?.indexOf(m)
    const navigation =
      album?.length > 1
        ? `<div class="row albumNav">${index > 0 ? btn('viewMedia', 'chevron-left', 'Предыдущее', 'icon', album[index - 1].id) : '<span></span>'}${index + 1} из ${album.length}${index + 1 < album.length ? btn('viewMedia', 'chevron-right', 'Следующее', 'icon', album[index + 1].id) : '<span></span>'}</div>` +
          btn('fileMenu', 'ellipsis-vertical', 'Действия с сообщением', 'flat', m.id)
        : ''
    popup(
      m.media,
      '<div id="player"><div class="spinner"></div></div>' +
        navigation +
        mediaActions(m).replace(/<button[^>]+data-a="viewMedia".*?<\/button>/s, ''),
    )
    const node = $('#player')
    const result = await fetchMedia({ chat: c.id, id }).catch((err) => {
      node.replaceChildren()
      throw err
    })
    if (!node.isConnected || chat !== c) return
    if (!result) {
      node.textContent = 'Нет встроенного проигрывателя для этого файла.'
      return
    }
    if (result.mime === 'application/x-tgsticker') {
      const target = document.createElement('div')
      node.replaceChildren(target)
      animateSticker(target, result)
      return
    }
    const tag = result.mime.startsWith('audio/')
      ? 'audio'
      : result.mime.startsWith('video/')
        ? 'video'
        : 'img'
    const el = document.createElement(tag)
    el.src = result.src
    el.alt = m.media
    if (tag !== 'img') {
      el.controls = true
      el.autoplay = true
      el.playsInline = true
    }
    if (m.kind === 'photo' || tag === 'video') modal.classList.add('viewer')
    el.onerror = () => {
      node.textContent = 'Системный проигрыватель не поддерживает этот формат.'
    }
    node.replaceChildren(el)
  },
  async saveFile(id) {
    const done = await call('saveFile', { chat: chat.id, id })
    if (done) {
      modal.close()
      if (!window.HexNative) toast('Файл сохранён')
    }
  },
  async pinMsg(id) {
    const m = rowById(id)
    confirmAction(
      m.pinned ? 'Открепить сообщение?' : 'Закрепить сообщение?',
      m.text || m.media,
      'Подтвердить',
      async () => {
        await call(m.pinned ? 'unpinMessage' : 'pinMessage', { chat: chat.id, id })
        await loadMessages()
      },
    )
  },
  async choice(key) {
    const [mid, i] = key.split(',').map(Number)
    const row = rowById(mid)
    if (row.multiple) {
      document.querySelector('[data-a=choice][data-id="' + key + '"]').classList.toggle('chosen')
      return
    }
    return vote(mid, [i])
  },
  vote(id) {
    const list = Array.from(document.querySelectorAll('[data-a=choice].chosen'))
      .filter((b) => b.dataset.id.startsWith(id + ','))
      .map((b) => Number(b.dataset.id.split(',')[1]))
    return vote(id, list)
  },
  makePoll() {
    popup(
      'Новый опрос',
      `<form id="createPoll">${field('question', 'Вопрос', 'О чём спросить?', 'text', 'maxlength=255 required')}
   <label class="field">Ответы<textarea rows="5" required name="answers" placeholder="Каждый вариант с новой строки"></textarea></label>
   <label class="control"><input name="multiple" type="checkbox">Несколько вариантов</label>
   <button class="primary">Отправить опрос</button></form>`,
    )
  },
  async dice() {
    await call('dice', { chat: chat.id })
    await refreshAfterMedia()
  },
  async packs() {
    const packs = await call('packs')
    popup(
      'Стикеры',
      `<form id="packSearch" class="row"><input name="name" placeholder="Имя или ссылка на стикерпак" required><button class="icon" aria-label="Найти">${ico('search')}</button></form>` +
        packs.map((s) => btn('pack', 'sticker', s.title + ' · ' + s.count, 'flat', s.id)).join('') +
        (packs.length ? '' : '<p>Введите ссылку t.me/addstickers/…</p>'),
    )
  },
  pack(id) {
    return showPack({ set: id })
  },
  packFrom(id) {
    return showPack({ chat: chat.id, id })
  },
  async addPack(id) {
    await call('addPack', { set: id })
    await features.packs()
  },
  removePack(id) {
    confirmAction('Убрать стикерпак?', 'Набор исчезнет из списка ваших стикеров.', 'Убрать', () =>
      call('removePack', { set: id }),
    )
  },
  async sendSticker(id) {
    await call('sticker', { id, chat: chat.id, reply: mode.reply, silent })
    mode = {}
    silent = false
    updateMode()
    await refreshAfterMedia()
  },
})
modal.addEventListener('close', () => modal.classList.remove('viewer'))
let recording = null
async function cancelRecording() {
  if (!recording) return
  const previous = recording
  recording = null
  clearInterval(previous.tick)
  if (previous.profile === me?.active) await call('recordCancel', { chat: previous.id }).catch(() => {})
}
modal.addEventListener('close', () => {
  if (!modal.open) cancelRecording()
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden && recording?.live) {
    modal.close()
    cancelRecording()
  }
})
Object.assign(features, {
  record() {
    if (mode.edit || files || scheduled)
      throw Error('Завершите редактирование, вложение или отложенную отправку.')
    popup(
      'Голосовое сообщение',
      '<p>Микрофон включится после нажатия на кнопку. Максимальная длительность записи — 90 секунд.</p>' +
        btn('startRecord', 'mic', 'Начать запись', 'primary'),
    )
  },
  async startRecord() {
    const target = chat
    await requireMic()
    if (!modal.open || chat !== target) return
    const current = (recording = { profile: me.active, id: target.id, live: true })
    await call('recordStart', { chat: current.id })
    if (recording !== current || !modal.open) return
    const start = Date.now()
    popup(
      'Идёт запись',
      `<code id="elapsed">0:00</code>${btn('stopRecord', 'mic-off', 'Остановить запись', 'primary')}${btn('close', 'trash-2', 'Отменить', 'flat danger')}`,
    )
    current.tick = setInterval(() => {
      if (!$('#elapsed')) {
        cancelRecording()
        return
      }
      const n = Math.floor((Date.now() - start) / 1000)
      $('#elapsed').textContent = Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0')
      if (n >= 90) $('[data-a=stopRecord]')?.click()
    }, 250)
  },
  async stopRecord() {
    const current = recording
    if (!current) return
    clearInterval(current.tick)
    current.live = false
    const seconds = await call('recordStop', { chat: current.id })
    if (recording !== current || !modal.open) return
    popup(
      'Запись готова',
      `<p>${e(chat.title)} · ${seconds} с</p>${btn('sendRecord', 'send-horizontal', 'Отправить', 'primary')}${btn('close', 'trash-2', 'Удалить запись', 'flat danger')}`,
    )
  },
  async sendRecord() {
    if (!recording || recording.id !== chat.id) return
    await call('recordSend', { chat: chat.id, reply: mode.reply, silent })
    recording = null
    mode = {}
    silent = false
    updateMode()
    await refreshAfterMedia()
  },
})
