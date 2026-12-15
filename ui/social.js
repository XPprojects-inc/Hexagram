let storyFeed = [],
  storyIndex = 0,
  storyScope = 'all',
  storyMore = false
function safeStoryTarget(row) {
  return { chat: row.chat, id: row.id }
}
async function showFeed(scope = 'all', more = false) {
  checkUser()
  const acc = me.active
  const request = { scope, more, offset: more ? storyFeed.at(-1)?.id : 0 }
  if (scope === 'peer') request.chat = chat.id
  const result = await call('stories', request)
  if (acc !== me?.active) return
  storyFeed = more ? storyFeed.concat(result.rows) : result.rows
  storyScope = scope
  storyMore = result.more
  drawFeed()
}
function drawFeed() {
  const feeds = [
    ['all', 'Лента'],
    ['mine', 'Мои'],
    ['archive', 'Архив'],
    ['hidden', 'Скрытые'],
  ]
  const list = storyFeed
    .map(
      (x, i) =>
        `<button class="flat storyRow" data-a="story" data-id="${i}"><span class="storyRing ${x.unread ? 'newStory' : ''}">${avatar(x.name, x.chat)}</span><span class="grow cut">${e(x.name)}<small class="sub">${day(x.date)} · ${clock(x.date)}</small></span>${ico('chevron-right')}</button>`,
    )
    .join('')
  popup(
    'Истории',
    `<div class="storyTabs">${feeds.map(([k, l]) => tab(k, '', l, storyScope, 'storyScope')).join('')}</div>` +
      flat('storyCreate', 'circle-plus', 'Опубликовать историю') +
      (list || '<p>В этом разделе историй нет.</p>') +
      (storyMore ? flat('moreStories', 'arrow-down', 'Загрузить ещё') : '') +
      '<p>При открытии истории Telegram получит отметку о просмотре.</p>',
  )
}
function fileData(file) {
  return new Promise((ok, fail) => {
    const r = new FileReader()
    r.onload = () => ok(r.result.split(',')[1])
    r.onerror = () => fail(Error('Не удалось прочитать медиа.'))
    r.readAsDataURL(file)
  })
}
async function storyAttachment() {
  const file = $('#storyFile').files[0]
  if (!file || file.size > 16 * 1024 ** 2) throw Error('Выберите фото или MP4 до 16 МБ.')
  const info = { bytes: await fileData(file) }
  if (file.type === 'video/mp4' || /\.mp4$/i.test(file.name)) {
    const player = $('#storyPreview video')
    if (!player || !player.videoWidth || !player.duration || player.duration > 60)
      throw Error('Проверьте видео. Максимум 60 секунд.')
    Object.assign(info, { width: player.videoWidth, height: player.videoHeight, seconds: player.duration })
  }
  return info
}
let previewURL
function revokePreview() {
  if (previewURL) {
    URL.revokeObjectURL(previewURL)
    previewURL = null
  }
}
modal.addEventListener('close', revokePreview)
modal.addEventListener('change', (ev) => {
  if (ev.target.id !== 'storyFile') return
  const file = ev.target.files[0]
  revokePreview()
  const node = $('#storyPreview')
  node.replaceChildren()
  if (!file) return
  if (file.size > 16 * 1024 ** 2) {
    node.textContent = 'Файл больше 16 МБ'
    return
  }
  const preview = document.createElement(
    file.type === 'video/mp4' || /\.mp4$/i.test(file.name) ? 'video' : 'img',
  )
  preview.controls = true
  previewURL = URL.createObjectURL(file)
  preview.src = previewURL
  node.appendChild(preview)
})
Object.assign(features, {
  stories() {
    return showFeed()
  },
  peerStories() {
    return showFeed('peer')
  },
  storyScope(id) {
    return showFeed(id)
  },
  moreStories() {
    return showFeed(storyScope, true)
  },
  storyList() {
    drawFeed()
  },
  async story(index) {
    const x = storyFeed[Number(index)]
    storyIndex = Number(index)
    const d = safeStoryTarget(x)
    popup(
      x.name,
      '<div id="storyMedia" class="storyStage"><div class="spinner"></div></div><div id="storyFooter"></div>',
    )
    const node = $('#storyMedia')
    const media = await fetchMedia({ ...d, type: 'story' })
    if (!media || !node.isConnected || !modal.open) return
    const video = media.mime.startsWith('video/')
    const el = document.createElement(video ? 'video' : 'img')
    el.controls = true
    el.playsInline = true
    el.src = media.src
    node.replaceChildren(el)
    const details = await call('storyRead', d)
    if (!node.isConnected || !modal.open) return
    x.unread = false
    x.liked = details.liked
    x.pinned = details.pinned
    $('#storyFooter').innerHTML =
      `<div class="body">${e(details.caption)}</div><div class="row albumNav">${storyIndex ? btn('story', 'chevron-left', 'Назад', 'icon', storyIndex - 1) : '<span></span>'}${btn('storyList', 'list-filter', 'Все истории', 'flat')}${storyIndex < storyFeed.length - 1 ? btn('story', 'chevron-right', 'Далее', 'icon', storyIndex + 1) : '<span></span>'}</div>` +
      (x.mine
        ? flat('viewers', 'eye', 'Просмотры · ' + details.views) +
          flat('storyPin', 'pin', x.pinned ? 'Убрать из профиля' : 'Добавить в профиль') +
          flat('storyDelete', 'trash-2', 'Удалить историю')
        : flat('storyLike', 'heart', x.liked ? 'Убрать реакцию' : 'Нравится'))
  },
  async viewers() {
    const names = await call('storyViewers', safeStoryTarget(storyFeed[storyIndex]))
    popup(
      'Просмотры',
      names.map((n) => `<p>${e(n)}</p>`).join('') + flat('storyList', 'arrow-left', 'Истории'),
    )
  },
  async storyLike() {
    const x = storyFeed[storyIndex]
    await call('storyReact', { ...safeStoryTarget(x), like: !x.liked })
    x.liked = !x.liked
    drawFeed()
  },
  storyPin() {
    const x = storyFeed[storyIndex]
    confirmAction(x.pinned ? 'Убрать из профиля?' : 'Добавить в профиль?', x.name, 'Подтвердить', () =>
      call('storyPin', { ...safeStoryTarget(x), pinned: !x.pinned }),
    )
  },
  storyDelete() {
    const x = storyFeed[storyIndex]
    confirmAction('Удалить историю?', x.name, 'Удалить', () => call('storyDelete', safeStoryTarget(x)))
  },
  storyCreate() {
    popup(
      'Новая история',
      `<label class="flat filepick">${ico('image')}Выберите JPEG, PNG или MP4<input type="file" accept="image/jpeg,image/png,video/mp4" id="storyFile" hidden></label><div id="storyPreview" class="storyStage"></div>` +
        field('caption', 'Подпись', 'Необязательно', 'text', 'maxlength=2048') +
        selectField('audience', 'Аудитория', {
          contacts: 'Контакты',
          friends: 'Близкие друзья',
          all: 'Все',
        }) +
        tick('protected', 'Запретить пересылку', true) +
        actionButton('publishStory', 'Далее'),
    )
  },
  async publishStory() {
    const audience = inputValue('audience'),
      caption = inputValue('caption'),
      protectedMedia = checkedValues().includes('protected')
    const data = await storyAttachment()
    if (!$('#storyFile') || !modal.open) return
    revokePreview()
    confirmAction(
      'Опубликовать на 24 часа?',
      modal.querySelector('[name=audience] option:checked').textContent + ' · ' + caption,
      'Опубликовать',
      async () => {
        await call('storySend', { ...data, caption, audience, protected: protectedMedia })
        toast('История опубликована')
      },
    )
  },
  miniForm(id) {
    checkUser()
    popup(
      'Мини-приложение',
      field('app', 'Имя бота или ссылка', 't.me/бот/приложение') + actionButton('launchMini', 'Далее'),
    )
    modal.querySelector('[name=app]').value = id || ''
  },
  launchMini() {
    const address = inputValue('app').trim()
    if (!address) throw Error('Введите имя бота или ссылку.')
    confirmAction(
      'Открыть мини-приложение?',
      address + ' получит данные вашего профиля Telegram. Не передавайте боту пароли и коды входа.',
      'Открыть',
      () => call('miniApp', { address }),
    )
  },
  socialHub() {
    checkUser()
    popup(
      'Telegram',
      flat('stories', 'circle-play', 'Истории') +
        flat('miniForm', 'blocks', 'Мини-приложения') +
        flat('new', 'square-pen', 'Новый диалог'),
    )
  },
})
function requireCamera() {
  if (!window.HexNative) return
  return new Promise((ok, fail) => {
    if (window.camResult) return fail(Error('Дождитесь разрешения на камеру.'))
    window.camResult = (allowed) => {
      delete window.camResult
      if (allowed) ok()
      else fail(Error('Нет доступа к камере.'))
    }
    if (HexNative.camera()) window.camResult(true)
  })
}
let circle
function releaseClip(v) {
  if (v.sourceURL) {
    v.video?.pause()
    URL.revokeObjectURL(v.sourceURL)
    v.sourceURL = null
    v.audio?.close().catch(() => {})
  }
}
function clearCircle() {
  const v = circle
  circle = null
  if (!v) return
  clearInterval(v.clock)
  cancelAnimationFrame(v.raf)
  if (v.recorder?.state === 'recording') v.recorder.stop()
  v.video?.pause()
  v.stream?.getTracks().forEach((t) => t.stop())
  releaseClip(v)
  if (v.url) URL.revokeObjectURL(v.url)
}
modal.addEventListener('close', clearCircle)
document.addEventListener('visibilitychange', () => {
  if (document.hidden && circle?.stream) {
    clearCircle()
    modal.close()
  }
})
Object.assign(features, {
  circle() {
    checkUser()
    if (me.call) throw Error('Сначала завершите звонок.')
    popup(
      'Видеокружок',
      '<p>До 60 секунд с камеры и микрофона. Перед отправкой будет предпросмотр.</p>' +
        actionButton('startCircle', 'Начать запись') +
        '<label class="flat filepick">Из видео на устройстве<input hidden id="clipFile" type="file" accept="video/*"></label><p id="clipName"></p>' +
        flat('startCircle', 'film', 'Сделать кружок из видео', 'clip'),
    )
    $('#clipFile').onchange = (ev) => ($('#clipName').textContent = ev.target.files[0]?.name || '')
  },
  async startCircle(id) {
    const target = chat
    const file = id === 'clip' ? $('#clipFile').files[0] : null
    if (id === 'clip' && !file) throw Error('Сначала выберите видео на устройстве.')
    if (!file) {
      await requireMic()
      await requireCamera()
    }
    if (chat !== target || !modal.open || me.call || !$('[data-a=startCircle]')) return
    const types = ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4;codecs=avc1,mp4a.40.2', 'video/mp4']
    const mimeType = types.find((t) => window.MediaRecorder?.isTypeSupported(t))
    if (!mimeType || !navigator.mediaDevices?.getUserMedia)
      throw Error('В этом WebView нет записи MP4. Обновите системный WebView.')
    clearCircle()
    const v = (circle = { chat: target, chunks: [] })
    try {
      const src = (v.video = document.createElement('video'))
      src.playsInline = true
      let stream
      if (file) {
        v.audio = new AudioContext()
        const output = v.audio.createMediaStreamDestination()
        v.audio.createMediaElementSource(src).connect(output)
        await v.audio.resume()
        stream = output.stream
        v.sourceURL = URL.createObjectURL(file)
        src.src = v.sourceURL
      } else {
        src.muted = true
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
          audio: true,
        })
        src.srcObject = stream
      }
      if (v !== circle || !modal.open || chat !== target) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      v.stream = stream
      await src.play()
      if (file) src.currentTime = 0
      if (v !== circle) return
      popup(
        'Видеокружок',
        '<canvas id="circle" width="384" height="384"></canvas><p id="recTime"></p>' +
          actionButton('finishCircle', 'Остановить'),
      )
      const canvas = $('#circle'),
        ctx = canvas.getContext('2d', { alpha: false })
      function frame() {
        if (v !== circle || !v.stream) return
        const w = src.videoWidth,
          h = src.videoHeight,
          side = Math.min(w, h)
        ctx.drawImage(src, (w - side) / 2, (h - side) / 2, side, side, 0, 0, 384, 384)
        v.raf = requestAnimationFrame(frame)
      }
      frame()
      const square = canvas.captureStream(24)
      square.addTrack(stream.getAudioTracks()[0])
      const r = (v.recorder = new MediaRecorder(square, {
        mimeType,
        videoBitsPerSecond: 900000,
        audioBitsPerSecond: 64000,
      }))
      r.ondataavailable = (ev) => {
        if (ev.data.size) v.chunks.push(ev.data)
      }
      r.onerror = () => {
        if (v === circle) {
          clearCircle()
          modal.close()
          toast('Не удалось записать видео. Проверьте кодеки.')
        }
      }
      r.onstop = () => {
        square.getTracks().forEach((t) => t.stop())
        if (v !== circle) return
        clearInterval(v.clock)
        cancelAnimationFrame(v.raf)
        stream.getTracks().forEach((t) => t.stop())
        v.stream = null
        v.seconds = Math.min(60, (performance.now() - v.start) / 1000)
        releaseClip(v)
        v.blob = new Blob(v.chunks, { type: 'video/mp4' })
        v.url = URL.createObjectURL(v.blob)
        popup(
          'Отправить в «' + v.chat.title + '»?',
          '<video playsinline controls id="circle"></video>' +
            actionButton('sendCircle', 'Отправить') +
            flat('close', 'trash-2', 'Удалить запись'),
        )
        $('#circle').src = v.url
      }
      if (file)
        src.onended = () => {
          if (r.state === 'recording') r.stop()
        }
      r.start(1000)
      v.start = performance.now()
      v.clock = setInterval(() => {
        if (!canvas.isConnected) {
          clearCircle()
          return
        }
        const t = (performance.now() - v.start) / 1000
        $('#recTime').textContent = Math.floor(t) + ' / 60 с'
        if (t >= 59.8 && r.state === 'recording') r.stop()
      }, 200)
    } catch (err) {
      clearCircle()
      throw err
    }
  },
  finishCircle() {
    if (circle?.recorder?.state === 'recording') circle.recorder.stop()
  },
  async sendCircle() {
    const v = circle
    if (!v?.blob || v.chat !== chat) throw Error('Чат изменился.')
    const bytes = await fileData(v.blob)
    if (v !== circle || !modal.open) return
    await call('circleSend', {
      bytes,
      chat: v.chat.id,
      width: 384,
      height: 384,
      seconds: v.seconds,
      reply: mode.reply,
      silent,
    })
    clearCircle()
    mode = {}
    silent = false
    updateMode()
    await refreshAfterMedia()
  },
})
function paintFrame(grid, frame) {
  const raw = atob(frame.bytes)
  const w = 320,
    h = 240,
    n = w * h
  if (raw.length !== n * 1.5) return
  const nodes = Array.from(grid.querySelectorAll('canvas'))
  let canvas = nodes.find((c) => c.dataset.source === frame.id)
  if (!canvas) {
    grid.querySelector('small')?.remove()
    if (nodes.length >= 4) nodes[0].remove()
    canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    canvas.dataset.source = frame.id
    grid.appendChild(canvas)
  }
  canvas.dataset.time = Date.now()
  const ctx = canvas.getContext('2d', { alpha: false }),
    image = ctx.createImageData(w, h),
    rgba = image.data
  for (let y = 0, i = 0; y < h; y++) {
    for (let x = 0; x < w; x++, i++) {
      const pos = n + (y >> 1) * (w / 2) + (x >> 1)
      const l = (raw.charCodeAt(i) - 16) * 1.164,
        u = raw.charCodeAt(pos) - 128,
        v = raw.charCodeAt(pos + n / 4) - 128
      rgba[4 * i] = l + 1.596 * v
      rgba[4 * i + 1] = l - 0.392 * u - 0.813 * v
      rgba[4 * i + 2] = l + 2.017 * u
      rgba[4 * i + 3] = 255
    }
  }
  canvas.style.transform = 'rotate(' + (Number(frame.rotation) || 0) + 'deg)'
  ctx.putImageData(image, 0, 0)
}
let fetchingFrames = false
setInterval(async () => {
  const grid = $('.videoGrid')
  if (!grid || document.hidden || fetchingFrames || !me?.call?.id) return
  fetchingFrames = true
  try {
    const frames = await call('videoFrames', { callId: me.call.id })
    if (!grid.isConnected) return
    for (const frame of frames) paintFrame(grid, frame)
    for (const el of grid.querySelectorAll('canvas'))
      if (Date.now() - Number(el.dataset.time) > 3500) el.remove()
  } catch {
    grid.textContent = 'Не удалось показать видео.'
  } finally {
    fetchingFrames = false
  }
}, 85)
Object.assign(features, {
  fastReply(id) {
    const m = rowById(id)
    mode = { reply: m.id, preview: m.text || m.media }
    updateMode()
    $('#text').focus()
  },
  async fastReact(id) {
    const c = chat
    await call('react', { id: Number(id), chat: c.id, emoji: '❤' })
    if (chat === c) await loadMessages(false, true)
  },
  quoteReply(id) {
    const m = rowById(id)
    popup(
      'Выделите цитату',
      '<textarea id="quoteSource" readonly></textarea>' +
        actionButton('quoteSelection', 'Ответить на фрагмент', id),
    )
    $('#quoteSource').value = m.text
    $('#quoteSource').select()
  },
  quoteSelection(id) {
    const el = $('#quoteSource'),
      quote = el.value.slice(el.selectionStart, el.selectionEnd)
    if (!quote.trim() || quote.length > 1024) throw Error('Выделите от 1 до 1024 знаков.')
    mode = { reply: Number(id), quote, quoteOffset: el.selectionStart, preview: '«' + quote + '»' }
    files = null
    modal.close()
    updateMode()
    $('#text').focus()
  },
  chooseFav() {
    popup(
      'Избранные эмодзи',
      field('favs', 'Будут показаны первыми', 'До 24 эмодзи') + actionButton('saveFav', 'Сохранить'),
    )
    modal.querySelector('[name=favs]').value = me.prefs.favorites
  },
  async saveFav() {
    const value = Array.from(inputValue('favs'))
      .filter((v) => /\p{Extended_Pictographic}/u.test(v))
      .slice(0, 24)
      .join('')
    await pref('favorites', value)
    features.emoji()
  },
})
