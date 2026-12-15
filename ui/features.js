let openedChats = [],
  showProfile = true
function ghostButton() {
  return btn(
    'ghost',
    'eye-off',
    me.prefs.ghost ? 'Выключить режим призрака' : 'Режим призрака',
    'icon rail' + (me.prefs.ghost ? ' enabled' : ''),
  )
}
function chatAvatar(c) {
  if (c.saved || c.kind === 'secret')
    return `<span class="avatar special">${ico(c.saved ? 'bookmark' : 'lock-keyhole')}</span>`
  return personAvatar(c)
}
function kindName(c) {
  if (c.saved) return 'Избранное'
  return (
    {
      private: 'Личный чат',
      group: 'Группа',
      supergroup: 'Группа',
      channel: 'Канал',
      secret: 'Секретный чат',
    }[c.kind] || 'Telegram'
  )
}
function drawTabs() {
  if (!$('#openTabs')) return
  $('#openTabs').innerHTML =
    openedChats
      .map(
        (c) => `<div class="openTab ${chat?.id === c.id ? 'here' : ''}">
    <button data-a="reopen" data-id="${c.id}">${chatAvatar(c)}<span class="cut">${e(c.title)}</span></button>
    ${btn('unpinTab', 'x', 'Закрыть вкладку', 'icon', c.id)}</div>`,
      )
      .join('') + btn('new', 'plus', 'Новый диалог', 'icon')
  $('.openTab.here')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}
function profileBody(c) {
  const muted = isMuted(c),
    secret = c.kind === 'secret'
  const item = (v, k) => `<div class="detail">${e(v)}<span class="sub">${k}</span></div>`
  return `<div class="person">${c.avatar && !me.prefs.streamer ? `<button class="openPortrait" data-a="viewAvatar" aria-label="Открыть фото профиля">${chatAvatar(c)}</button>` : chatAvatar(c)}<h3>${e(c.title)}</h3><span class="sub"><span class="peerBadges"></span>${e(c.status || (c.bot ? 'Бот' : kindName(c)))}</span><div class="peerSong"></div></div>
  <div class="shortcuts">
  ${btn('focusChat', 'message-circle', 'Чат', 'shortcut')}
  ${btn('mute', muted ? 'bell-off' : 'bell', muted ? 'Без звука' : 'Звук', 'shortcut')}
  ${c.callable ? btn('dial', 'phone', 'Звонок', 'shortcut') : btn('findProfile', 'search', 'Поиск', 'shortcut')}
  </div>
  <div class="peerMore">${cardDetails(c)}</div>
  <div class="info">
  ${c.serverMuted ? item('Отключены', 'Уведомления в Telegram') : ''}
  ${c.date ? item(day(c.date) + ' · ' + clock(c.date), 'Последнее событие') : ''}
  ${secret ? item('Только на этом устройстве', 'Секретный чат · эксперимент') : ''}</div>
  <div class="info">
  ${!secret ? btn('manage', 'sliders-horizontal', 'Управление чатом', 'flat') : ''}
  ${c.saved && me.kind !== 'bot' ? btn('editProfile', 'pen-line', 'Изменить профиль', 'flat') : ''}
  ${c.callable ? btn('secretStart', 'lock-keyhole', 'Секретный чат', 'flat') : ''}
  ${c.callable ? btn('findProfile', 'search', 'Найти сообщение', 'flat') : ''}
  ${secret ? secretActions(c) : me.prefs.history ? btn('journalProfile', 'history', 'Правки и удаления', 'flat') : ''}
  </div>`
}
matchMedia('(min-width:1080px)').addEventListener('change', drawProfile)
function drawProfile() {
  const target = $('#profile')
  if (!target) return
  target.hidden = !chat || !showProfile
  updateHtml(
    target,
    target.hidden ? '' : btn('profile', 'x', 'Скрыть профиль', 'icon dismiss') + profileBody(chat),
  )
  if (!target.hidden) fillProfile(target, chat)
}
function secretActions(c) {
  return (
    (c.phase === 'active'
      ? btn('secretKey', 'key-round', 'Сверить ключ', 'flat') +
        btn('timer', 'timer', 'Автоудаление · ' + (c.ttl ? c.ttl + ' с' : 'выкл.'), 'flat')
      : '') +
    btn(
      'secretClose',
      'trash-2',
      c.phase === 'incoming' ? 'Отклонить' : 'Закрыть секретный чат',
      'flat danger',
    )
  )
}
function secretWaiting(c) {
  const incoming = c.phase === 'incoming'
  return `<div class="welcome">${ico('lock-keyhole', 32)}<h3>${incoming ? 'Приглашение в секретный чат' : 'Ожидаем ответа'}</h3>
    <p>${incoming ? 'Принимайте приглашения только от знакомых людей. Сверьте ключ лично.' : 'Переписка начнётся, когда собеседник примет приглашение.'}</p>
    <p>Экспериментальная функция. Текст доступен до выхода из сеанса. Доставка вне сети не гарантируется.</p>
    ${incoming ? btn('secretAccept', 'check', 'Принять', 'soft') : ''}${secretActions(c)}</div>`
}
function checkUser() {
  if (me.kind !== 'user')
    throw Error('Для этого нужен личный аккаунт Telegram. В деморежиме действие недоступно.')
}
function requireMic() {
  if (!window.HexNative) return
  return new Promise((resolve, reject) => {
    if (window.micResult) return reject(Error('Дождитесь разрешения на микрофон.'))
    window.micResult = (ok) => {
      delete window.micResult
      if (ok) resolve()
      else reject(Error('Для звонка нужен доступ к микрофону.'))
    }
    if (HexNative.microphone()) window.micResult(true)
  })
}
async function voiceAction(op, cid, video = false, create = false) {
  const owner = me.active,
    incoming = me.call?.id
  if (op === 'dial' || op === 'answer' || op === 'joinRoom') {
    await requireMic()
    if (video || (op === 'answer' && me?.call?.video)) await requireCamera()
  }
  if (op === 'toggleCamera' && !me?.call?.camera) await requireCamera()
  if (owner !== me?.active) return
  const state = await call(op, { chat: cid, callId: incoming, video, create })
  if (owner !== me?.active) return
  me.call = state
  drawCall()
}
function drawCall() {
  const el = $('#voicebar'),
    v = me.call
  if (!el) return
  if (v?.stage === 'incoming' && modal.open) modal.close()
  if (!v) {
    el.innerHTML = ''
    return
  }
  const stage = {
    incoming: v.video ? 'Входящий видеозвонок' : 'Входящий звонок',
    outgoing: 'Вызов…',
    connecting: 'Соединение…',
    active: v.group ? 'В чате · ' + v.count : v.video ? 'Видеозвонок' : 'Разговор',
  }[v.stage]
  el.innerHTML = `<div class="call row"><div class="grow"><b class="cut">${e(v.name)}</b><span class="sub">${stage} <span id="duration"></span></span></div>
  ${v.stage === 'incoming' ? btn('answer', 'phone', 'Принять', 'icon pick') : ''}
  ${v.stage === 'active' ? btn('muteCall', v.muted ? 'mic-off' : 'mic', v.muted ? 'Включить микрофон' : 'Выключить микрофон', 'icon') : ''}
  ${v.stage === 'active' && v.video ? btn('toggleCamera', v.camera ? 'video' : 'video-off', v.camera ? 'Отключить камеру' : 'Включить камеру') : ''}
  ${v.stage === 'active' && v.locked ? btn('raiseHand', 'arrow-up', 'Поднять руку') : ''}
  ${btn('hangup', 'phone-off', v.stage === 'incoming' ? 'Отклонить' : 'Завершить', 'icon end')}</div>${v.video && v.stage === 'active' ? '<div class="videoGrid"><small>Ожидание видео…</small></div>' : ''}`
}
setInterval(() => {
  if (!me?.call?.started || !$('#duration')) return
  const n = Math.max(0, Math.floor(Date.now() / 1000) - me.call.started)
  $('#duration').textContent = Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0')
}, 1000)
const features = {
  ghost() {
    const enabled = me.prefs.ghost
    async function change() {
      await pref('ghost', !enabled)
      renderShell()
      if (page === 'chats') await refreshDialogs()
      toast(enabled ? 'Режим призрака выключен' : 'Режим призрака включён')
    }
    if (enabled) return change()
    popup(
      'Режим призрака',
      `<p>Hexagram перестанет отправлять отметки о чтении и наборе текста и будет запрашивать статус «не в сети».</p>
      <p>Telegram может показать вас в сети. Другие устройства, звонки и исходящие сообщения по-прежнему видны.</p>
      <p>Режим противоречит п. 1.4 условий Telegram API. Доступ приложения к API могут ограничить.</p>
      <button class="primary" id="ghostOn">Включить</button>`,
    )
    $('#ghostOn').onclick = async (ev) => {
      ev.currentTarget.disabled = true
      modal.close()
      try {
        await change()
      } catch (err) {
        toast(err.message)
      }
    }
  },
  async saved() {
    folderId = 0
    renderFolders()
    const saved = chats.find((c) => c.saved)
    if (saved) return openChat(saved)
    const target = await call('saved')
    if (target) await openChat(target)
  },
  filters() {
    $('.kinds').hidden = !$('.kinds').hidden
  },
  reopen(id) {
    return openChat(openedChats.find((c) => c.id === Number(id)))
  },
  unpinTab(id) {
    openedChats = openedChats.filter((c) => c.id !== Number(id))
    if (chat?.id === Number(id)) {
      if (openedChats.length) return openChat(openedChats.at(-1))
      chat = null
      chatLayout()
    } else drawTabs()
  },
  profile() {
    if (innerWidth < 1080) openPeerCard()
    else {
      showProfile = !showProfile
      drawProfile()
    }
  },
  focusChat() {
    modal.close()
    $('#text')?.focus()
  },
  findProfile() {
    modal.close()
    return chatAction('find')
  },
  journalProfile() {
    modal.close()
    return chatAction('journal')
  },
  async dial() {
    checkUser()
    const c = chat
    confirmAction(
      'Позвонить?',
      c.title + ' · Аудиозвонок в Telegram с доступом к микрофону.',
      'Позвонить',
      () => voiceAction('dial', c.id),
    )
  },
  videoDial() {
    checkUser()
    const c = chat
    confirmAction('Видеозвонок?', c.title + ' · Камера и микрофон будут включены.', 'Позвонить', () =>
      voiceAction('dial', c.id, true),
    )
  },
  room() {
    checkUser()
    popup(
      chat.title,
      flat('roomAction', 'phone', 'Подключиться со звуком', 'join') +
        flat('roomAction', 'video', 'Подключиться с камерой', 'joinVideo') +
        flat('roomAction', 'plus', 'Начать голосовой чат', 'create') +
        flat('roomAction', 'video', 'Начать видеочат', 'createVideo'),
    )
  },
  roomAction(id) {
    const c = chat,
      create = id.startsWith('create'),
      video = id.endsWith('Video')
    confirmAction(
      create ? 'Начать групповой звонок?' : 'Подключиться к звонку?',
      c.title + ' · Микрофон выключен.' + (video ? ' Камера будет включена.' : ''),
      create ? 'Начать' : 'Подключиться',
      () => voiceAction('joinRoom', c.id, video, create),
    )
  },
  toggleCamera: () => voiceAction('toggleCamera'),
  raiseHand: () => voiceAction('raiseHand'),
  answer: () => voiceAction('answer'),
  muteCall: () => voiceAction('muteCall'),
  hangup: () => voiceAction('hangup'),
  secretStart() {
    checkUser()
    const c = chat
    confirmAction(
      'Начать секретный чат?',
      c.title +
        '. Экспериментальный режим для текста. Сообщения хранятся до выхода из сеанса, доставка вне сети не гарантируется. Сверьте ключ при личной встрече.',
      'Создать',
      async () => {
        const cid = await call('secretStart', { chat: c.id })
        await refreshDialogs()
        await openChat(chats.find((c) => c.id === cid))
      },
    )
  },
  async secretAccept() {
    await call('secretAccept', { chat: chat.id })
    await refreshDialogs()
    await loadMessages()
  },
  timer() {
    popup(
      'Автоудаление',
      `<p>Для новых сообщений обоих участников. В Hexagram таймер начинается при отправке или получении.</p>` +
        [
          [0, 'Выключить'],
          [5, '5 секунд'],
          [15, '15 секунд'],
          [60, '1 минута'],
          [3600, '1 час'],
          [86400, '1 день'],
        ]
          .map(([n, label]) => btn('setTimer', chat.ttl === n ? 'check' : 'timer', label, 'flat', n))
          .join(''),
    )
  },
  async setTimer(id) {
    await call('secretTimer', { chat: chat.id, ttl: Number(id) })
    modal.close()
    await refreshDialogs()
    toast('Таймер обновлён')
  },
  async secretKey() {
    const key = await call('secretKey', { chat: chat.id })
    if (key)
      popup(
        'Проверка ключа',
        `<p>Сравните этот отпечаток с отпечатком на устройстве собеседника при личной встрече. Если они различаются, закройте чат.</p><code>${e(key)}</code>`,
      )
  },
  secretClose() {
    const cid = chat.id
    confirmAction(
      'Закрыть секретный чат?',
      'Ключ и сообщения будут удалены с этого устройства.',
      'Закрыть чат',
      async () => {
        await call('secretClose', { chat: cid })
        await refreshDialogs()
      },
    )
  },
  emoji() {
    popup(
      'Эмодзи',
      flat('chooseFav', 'heart', 'Избранные эмодзи') +
        `<div class="picker">${[
          ...new Set(Array.from(me.prefs.favorites + '😀😄😂🥰😍😎😅🥲🤔🙃😴😢😮🥳👍👏🙏🤝🔥💛🌿🎉☕📷')),
        ]
          .map((x) => btn('insertEmoji', '', x, 'flat', x))
          .join('')}</div>`,
    )
  },
  insertEmoji(char) {
    modal.close()
    const el = $('#text')
    if (el.value.length + char.length > 4096) return
    el.setRangeText(char, el.selectionStart, el.selectionEnd, 'end')
    resizeInput()
    el.focus()
  },
}
// Hide secret contents immediately in the background and reload only live rows.
document.addEventListener('visibilitychange', () => {
  if (chat?.kind !== 'secret') return
  if (document.hidden) {
    focusVersion++
    msgs = []
    if ($('#stream')) $('#stream').replaceChildren()
    if (modal.open) modal.close()
    modal.innerHTML = ''
  } else if (page === 'chats') {
    refreshDialogs()
      .then(() => loadMessages())
      .catch((err) => toast(err.message))
  }
})
modal.addEventListener('close', () => {
  if (!modal.open) modal.innerHTML = ''
})
