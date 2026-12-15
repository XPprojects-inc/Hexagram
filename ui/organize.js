let folderId = 0,
  folders = [],
  profileData = null,
  menuChat = null
const subject = () => menuChat || chat
modal.addEventListener('close', () => {
  if (!modal.open) menuChat = null
})
document.addEventListener('contextmenu', (ev) => {
  const source = ev.target.closest('.chat[data-id]')
  if (!source || me?.kind === 'bot') return
  const item = chats.find((c) => c.id === Number(source.dataset.id))
  if (!item || item.kind === 'secret') return
  ev.preventDefault()
  menuChat = item
  popup(
    item.title,
    btn(
      'directMute',
      isMuted(item) ? 'bell' : 'bell-off',
      isMuted(item) ? 'Включить уведомления' : 'Без звука',
      'flat',
    ) + organizerMenu(item),
  )
})
function resetLibrary() {
  folderId = 0
  menuChat = null
  folders = []
  profileData = null
  mediaCache.clear()
  mediaPending.clear()
  ++mediaEpoch
}
function isMuted(c) {
  return Boolean(me.prefs.muted.includes(c.id) || (c.until ? c.until * 1000 > Date.now() : c.serverMuted))
}
function currentFolder() {
  return folders.find((f) => f.id === folderId)
}
function isPinned(c) {
  if (folderId > 0) return currentFolder()?.pins.includes(c.id)
  return c.pinned
}
function inFolder(c, fid) {
  return fid === -1 ? c.archived : fid ? c.folders?.includes(fid) : !c.archived
}
function renderFolders() {
  if (!$('#folders')) return
  if (!currentFolder() || (!me.prefs.showFolders && folderId > 0)) folderId = 0
  const visible = folders.filter((f) => f.id >= 0)
  $('#folders').hidden = visible.length < 2 || !me.prefs.showFolders || folderId === -1
  const scroll = $('#folders').scrollLeft
  $('#folders').onwheel = (e) => {
    const el = e.currentTarget
    if (el.scrollWidth > el.clientWidth && e.deltaY) {
      e.preventDefault()
      el.scrollLeft += e.deltaY
    }
  }
  $('#folders').innerHTML =
    visible
      .map((f) => {
        const n = chats.filter((c) => inFolder(c, f.id) && c.unread && !isMuted(c)).length
        return tab(f.id, '', f.title + (n ? '  ' + n : ''), folderId, 'folder')
      })
      .join('') + btn('folderOrder', 'sliders-horizontal', 'Порядок папок')
  $('#folders').scrollLeft = scroll
}
function visibleDialogs(query) {
  const archived = chats.filter((c) => c.archived)
  const badge = archived.reduce((n, c) => n + Number(c.unread || 0), 0)
  const row = $('#archiveRow')
  row.hidden =
    (me.prefs.hideArchive && folderId !== -1) ||
    me.kind === 'bot' ||
    !!query ||
    folderId > 0 ||
    (!!dialogKind && folderId !== -1)
  row.innerHTML =
    folderId === -1
      ? btn('folder', 'arrow-left', 'Архив · Назад к чатам', 'flat', 0)
      : `<button class="archive" data-a="folder" data-id="-1"><span class="avatar">${ico('archive')}</span><span class="grow"><strong>Архив</strong><span class="sub cut">${e(me.prefs.streamer || !me.prefs.showPreviews ? 'Скрыто' : archived.map((c) => c.title).join(', ') || 'Нет чатов')}</span></span>${badge ? `<b class="badge quiet">${badge}</b>` : ''}</button>`
  const pins = currentFolder()?.pins || []
  const pos = (c) => (pins.includes(c.id) ? pins.indexOf(c.id) : Infinity)
  return chats
    .filter(
      (c) =>
        (inFolder(c, folderId) || (query && folderId === 0)) &&
        (c.title + ' ' + (c.handle ? '@' + c.handle : '')).toLowerCase().includes(query) &&
        (!dialogKind ||
          (dialogKind === 'unread'
            ? c.unread || c.unreadMark
            : dialogKind === 'muted'
              ? isMuted(c)
              : dialogKind === 'pinned'
                ? isPinned(c)
                : c.kind === dialogKind || (dialogKind === 'group' && c.kind === 'supergroup'))),
    )
    .sort((a, b) => pos(a) - pos(b))
}
function organizerMenu(c) {
  if (me.kind === 'bot' || c.kind === 'secret') return ''
  return (
    btn('pin', isPinned(c) ? 'pin-off' : 'pin', isPinned(c) ? 'Открепить' : 'Закрепить', 'flat') +
    (isPinned(c) && pinOrder(c).length > 1
      ? btn('pinOrder', 'grip-vertical', 'Переместить закреплённый чат', 'flat')
      : '') +
    btn(
      'archive',
      c.archived ? 'archive-restore' : 'archive',
      c.archived ? 'Вернуть из архива' : 'В архив',
      'flat',
    ) +
    btn('folderList', 'folders', 'Папки чата', 'flat') +
    btn('markUnread', 'message-circle', 'Отметить непрочитанным', 'flat') +
    (!menuChat && c.callable && !me.prefs.showCall ? btn('dial', 'phone', 'Позвонить', 'flat') : '')
  )
}
function pinOrder(c) {
  const id = folderId > 0 ? folderId : c.archived ? -1 : 0
  return folders.find((f) => f.id === id)?.pins || []
}
async function organize(op, data = {}) {
  const target = subject()
  await call(op, { chat: target?.id, folder: folderId, ...data })
  modal.close()
  await refreshDialogs()
  if (op === 'archive' || op === 'markUnread' || (op === 'folderMember' && !inFolder(target, folderId))) {
    if (target?.id === chat?.id) {
      chat = null
      msgs = []
      chatLayout()
    }
  } else if (op === 'mute' && chat && chat.id === target.id) {
    renderChat()
  }
}
function muteMenu() {
  const chat = subject()
  const label =
    chat.until && chat.until < 2147483647 && isMuted(chat)
      ? 'Без звука до ' + new Date(chat.until * 1000).toLocaleString('ru')
      : 'Уведомления'
  popup(
    label,
    [
      [0, 'Включить звук'],
      [3600, 'На час'],
      [28800, 'На 8 часов'],
      [86400, 'На сутки'],
      [604800, 'На неделю'],
      [-1, 'Бессрочно'],
    ]
      .map(([id, name]) => btn('muteFor', id ? 'bell-off' : 'bell', name, 'flat', id))
      .join('') + (me.kind === 'user' ? '<p>Меняет уведомления в Telegram на всех устройствах.</p>' : ''),
  )
}
Object.assign(features, {
  folder(id) {
    folderId = Number(id)
    dialogKind = ''
    $('#filter').value = ''
    $('.kinds').hidden = true
    $('.search [data-a=filters]').classList.remove('enabled')
    document.querySelectorAll('.kinds .tab').forEach((x) => x.classList.toggle('selected', !x.dataset.id))
    renderFolders()
    renderDialogs()
    $('#dialogs').scrollTop = 0
  },
  manage() {
    modal.close()
    return chatAction('details')
  },
  pin() {
    return organize('pin')
  },
  pinOrder() {
    const target = subject()
    popup(
      'Позиция в закреплённых',
      '<p>Выберите новое место для «' +
        e(target.title) +
        '».</p>' +
        pinOrder(target)
          .map((id, i) => {
            const title = chats.find((c) => c.id === id)?.title || 'Чат'
            return btn(
              'movePin',
              id === target.id ? 'check' : 'grip-vertical',
              i + 1 + '. ' + title,
              'flat',
              i,
            )
          })
          .join(''),
    )
  },
  movePin(id) {
    return organize('movePin', { position: Number(id) })
  },
  archive() {
    return organize('archive', { value: !subject().archived })
  },
  markUnread() {
    return organize('markUnread')
  },
  directMute() {
    muteMenu()
  },
  muteFor(id) {
    return organize('mute', { seconds: Number(id) })
  },
  folderList() {
    popup(
      'Папки чата',
      folders
        .filter((f) => f.id > 0 && !f.shared)
        .map((f) => btn('folderMember', inFolder(subject(), f.id) ? 'check' : 'plus', f.title, 'flat', f.id))
        .join('') +
        `<form id="folderForm">${field('title', 'Новая папка', 'Название', 'text', 'required maxlength=12')}<button class="primary">Создать и добавить чат</button></form>`,
    )
  },
  folderMember(id) {
    return organize('folderMember', { folder: Number(id), value: !inFolder(subject(), Number(id)) })
  },
  folderOrder() {
    const custom = folders.filter((f) => f.id > 0)
    popup(
      'Порядок папок',
      custom
        .map(
          (f, i) =>
            `<div class="row"><span class="grow cut">${e(f.title)}</span>${i ? btn('folderUp', 'arrow-up', 'Выше', 'icon', f.id) : ''}${i < custom.length - 1 ? btn('folderDown', 'arrow-down', 'Ниже', 'icon', f.id) : ''}</div>`,
        )
        .join('') + '<p>Порядок папок личного аккаунта сохраняется в Telegram.</p>',
    )
  },
  async folderUp(id) {
    await organize('moveFolder', { folder: Number(id), up: true })
    features.folderOrder()
  },
  async folderDown(id) {
    await organize('moveFolder', { folder: Number(id), up: false })
    features.folderOrder()
  },
  async setupCode() {
    const code = await call('setup')
    popup(
      'Настройка Android',
      `<p>Введите эти 16 цифр при входе в личную сборку Hexagram. Не передавайте код другим людям.</p><code>${e(code.match(/.{4}/g).join(' '))}</code>`,
    )
  },
  async contact() {
    const c = await call('contactInfo', { chat: chat.id })
    popup(
      c.name,
      `<p class="body">${[c.username ? '@' + c.username : '', c.phone ? '+' + c.phone : '', c.about].filter(Boolean).map(e).join('\n') || 'Нет дополнительных сведений'}</p>`,
    )
  },
  async editProfile() {
    profileData = await call('profile')
    profileEditor()
  },
  async removeAvatar() {
    confirmAction('Удалить текущий аватар?', 'Предыдущее фото может стать основным.', 'Удалить', async () => {
      profileData = await call('deleteAvatar')
      invalidateMedia()
      settingsPage()
    })
  },
})
function ownAvatar() {
  return profileData?.avatar || me.kind === 'user'
    ? personAvatar({ id: 0, title: me.name, avatar: profileData?.avatar || 'own' })
    : avatar(me.name, 2)
}
function profileEditor() {
  const x = profileData
  popup(
    'Изменить профиль',
    `<div class="profilePhoto">${ownAvatar()}<label class="soft">${ico('camera')}Выбрать фото<input id="avatarUpload" type="file" accept="image/jpeg,image/png,image/webp" hidden></label>${x.avatar ? btn('removeAvatar', 'trash-2', 'Удалить фото', 'icon danger') : ''}</div>
 <form id="editProfile">
 ${field('first', 'Имя', 'Имя', 'text', 'maxlength=64 required')}${field('last', 'Фамилия', 'Необязательно', 'text', 'maxlength=64')}
 ${field('username', 'Имя пользователя', '@username', 'text', 'maxlength=33')}
 <label class="field">О себе<textarea name="about" rows="3" maxlength="140">${e(x.about)}</textarea></label>
 <p>${me.kind === 'demo' ? 'Изменения действуют до выхода из деморежима.' : 'Изменения сохранятся в вашем аккаунте Telegram.'}</p>
 <button class="primary">Сохранить</button></form>`,
  )
  for (const key of ['first', 'last', 'username']) $('#editProfile').elements[key].value = x[key]
}
async function submitExtra(form, d) {
  if (form === 'newCommunity' || form === 'joinInvite') {
    const create = form === 'newCommunity'
    confirmAction(
      create ? 'Создать ' + (d.type === 'group' ? 'группу?' : 'канал?') : 'Вступить в чат?',
      create ? d.title : d.link,
      create ? 'Создать' : 'Вступить',
      async () => {
        const cid = await call(form, d)
        await refreshDialogs()
        const item = chats.find((x) => x.id === cid)
        if (item) await openChat(item)
        else toast('Проверьте список чатов')
      },
    )
  }
  if (form === 'editProfile') {
    me = await call('saveProfile', d)
    profiles = me.profiles
    profileData = { ...profileData, ...d }
    modal.close()
    settingsPage()
    toast('Профиль сохранён')
  }
  if (form === 'folderForm') await organize('newFolder', { title: d.title })
  if (form === 'packSearch') await showPack({ name: d.name })
  if (form === 'createPoll') {
    await call('makePoll', {
      chat: chat.id,
      question: d.question,
      answers: d.answers.split('\n'),
      multiple: !!d.multiple,
    })
    modal.close()
    await loadMessages()
    await refreshDialogs()
  }
}
function newConversation() {
  popup(
    'Новый диалог',
    btn('contacts', 'contact', 'Контакты', 'flat') +
      btn('searchUser', 'search', 'Найти по имени пользователя', 'flat') +
      btn('createCommunity', 'users', 'Создать группу', 'flat', 'group') +
      btn('createCommunity', 'megaphone', 'Создать канал', 'flat', 'channel') +
      btn('invite', 'link-2', 'Вступить по ссылке', 'flat'),
  )
}
Object.assign(features, {
  searchUser() {
    modal.close()
    renderShell('search')
  },
  async contacts() {
    const list = await call('contacts')
    popup(
      'Контакты',
      `<input id="people" placeholder="Поиск по контактам" aria-label="Поиск по контактам"><div id="contactList"></div>`,
    )
    const update = () => {
      const q = $('#people').value.toLowerCase()
      const found = list.filter((u) => (u.title + ' @' + (u.handle || '')).toLowerCase().includes(q))
      $('#contactList').innerHTML =
        found
          .slice(0, 200)
          .map(
            (u) =>
              `<button class="flat" data-a="contactChat" data-id="${u.id}">${personAvatar(u)}<span class="cut">${e(u.title)}</span></button>`,
          )
          .join('') +
        (!found.length
          ? '<p>Контактов не найдено.</p>'
          : found.length > 200
            ? '<p>Показаны первые 200 контактов. Уточните запрос.</p>'
            : '')
    }
    $('#people').oninput = update
    update()
  },
  async contactChat(id) {
    const c = await call('openContact', { chat: Number(id) })
    modal.close()
    await openChat(c)
  },
  createCommunity(type) {
    popup(
      type === 'group' ? 'Новая группа' : 'Новый канал',
      `<form id="newCommunity">
    <input type="hidden" name="type" value="${type === 'group' ? 'group' : 'channel'}">
    ${field('title', 'Название', 'Название', 'text', 'required maxlength=128')}
    <label class="field">Описание<textarea name="about" rows="3" maxlength="255"></textarea></label>
    <p>При создании участники не добавляются.</p><button class="primary">Продолжить</button></form>`,
    )
  },
  invite() {
    popup(
      'Вступить в чат',
      `<form id="joinInvite">${field('link', 'Приглашение', 'https://t.me/…', 'text', 'required')}<button class="primary">Продолжить</button></form>`,
    )
  },
  async viewAvatar() {
    const target = chat
    const data = await fetchMedia({ type: 'avatar', chat: target.id })
    if (target !== chat) return
    if (!data) throw Error('Фото недоступно.')
    popup(target.title, `<div id="player"><img alt="Фото профиля" src="${data.src}"></div>`)
    modal.classList.add('viewer')
  },
})
