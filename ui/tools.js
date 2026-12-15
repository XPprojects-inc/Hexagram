function section(icon, title, desc, body) {
  $('#main').innerHTML =
    `<div class="scroll"><div class="panel"><div class="title">${ico(icon, 28)}<h2>${title}</h2></div><p>${desc}</p>${body}</div></div>`
}
const group = (name, body) => `<h4>${name}</h4><div class="group">${body}</div>`
const control = (key, name, desc, input) =>
  `<label class="control"><span class="grow"><b>${name}</b>${desc ? `<span class="sub">${desc}</span>` : ''}</span>${input || `<input type="checkbox" class="switch" data-pref="${key}" ${me.prefs[key] ? 'checked' : ''}>`}</label>`
const select = (key, name, values, suffix = '', desc = '') =>
  control(
    key,
    name,
    desc,
    `<select aria-label="${name}" data-pref="${key}" ${typeof me.prefs[key] === 'number' ? 'data-num="1"' : ''}>${values
      .map((v) => {
        const [keyVal, label] = Array.isArray(v) ? v : [v, v + suffix]
        return `<option value="${keyVal}" ${me.prefs[key] === keyVal ? 'selected' : ''}>${label}</option>`
      })
      .join('')}</select>`,
  )
async function pref(key, value) {
  me = await call('settings', { key, value })
  displayTheme()
  banner()
}
function settingsPage() {
  const s = me.prefs
  if (page === 'security') {
    section(
      'shield-check',
      'Защита',
      'Настройки действуют только на этом устройстве.',
      (window.HexNative?.screenshots
        ? group(
            'Android',
            control(
              '',
              'Разрешить скриншоты',
              'Действует на этом устройстве, включая запись экрана.',
              `<input id="allowShots" type="checkbox" class="switch" ${HexNative.screenshots() ? 'checked' : ''}>`,
            ),
          )
        : '') +
        (me.kind === 'bot'
          ? ''
          : group(
              'Режим призрака',
              btn(
                'ghost',
                'eye-off',
                s.ghost ? 'Выключить режим призрака' : 'Настроить режим призрака',
                'flat',
              ),
            )) +
        (me.kind === 'user'
          ? group(
              'Безопасность аккаунта',
              btn('devices', 'monitor-smartphone', 'Активные сеансы Telegram', 'flat'),
            )
          : '') +
        group(
          'Антибомбер',
          control(
            'guard',
            'Пауза при потоке кодов',
            'Если Telegram присылает несколько кодов подряд, временно отключаем все уведомления от аккаунта 777000. Сообщения остаются в чате.',
          ) +
            (s.guard
              ? select('threshold', 'Количество кодов', [2, 3, 4, 5, 6, 7, 8, 9, 10]) +
                select('window', 'За период', [30, 60, 120, 300], ' с') +
                select('minutes', 'Длительность паузы', [1, 5, 15, 30, 60], ' мин') +
                (me.kind === 'demo' ? btn('simulate', 'play', 'Проверить на тестовых событиях', 'flat') : '')
              : ''),
        ) +
        `<div class="note">${ico('shield-alert')}<span>Если вы не запрашивали коды, проверьте активные сеансы в Telegram и включите двухэтапную аутентификацию. Пауза может заглушить и другие служебные сообщения.</span></div>` +
        group(
          'Конфиденциальность',
          control(
            'streamer',
            'Режим стримера',
            'Скрывает ID и превью в списке чатов, текст уведомлений и имя в выборе аккаунта. Открытая переписка видна.',
          ) +
            control(
              'history',
              'История правок и удалений',
              'Сохраняет локально до 400 увиденных текстов и пять предыдущих версий каждого. Без служебных кодов и защищённых сообщений. При отключении записи стираются.',
            ) +
            (s.history ? btn('clear', 'trash-2', 'Очистить историю', 'flat danger') : ''),
        ),
    )
    return
  }
  section(
    'settings',
    'Настройки',
    'Параметры выбранного аккаунта',
    group(
      'Аккаунт',
      `<div class="identity">${ownAvatar()}<div class="grow"><b>${s.streamer ? 'Аккаунт' : e(me.name)}</b><div class="sub">${{ bot: 'Бот · Bot API', user: 'Telegram · MTProto', demo: 'Локальный профиль' }[me.kind]}</div></div></div>` +
        (me.kind === 'bot' ? '' : btn('editProfile', 'pen-line', 'Изменить профиль', 'flat')) +
        (provision === 'windows' ? btn('setupCode', 'smartphone', 'Код настройки Android', 'flat') : '') +
        btn('switch', 'user-round-plus', 'Сменить или добавить аккаунт', 'flat') +
        (me.kind !== 'demo' ? btn('logout', 'log-out', 'Выйти из аккаунта', 'flat danger') : ''),
    ) +
      group(
        'Оформление',
        btn('appearance', 'swatch-book', 'Стили и интерфейс', 'flat') +
          select('theme', 'Тема', [
            ['system', 'Системная'],
            ['dark', 'Тёмная'],
            ['light', 'Светлая'],
          ]) +
          select('accent', 'Акцент', [
            ['rose', 'Роза'],
            ['blue', 'Синий'],
            ['mint', 'Мята'],
            ['violet', 'Сирень'],
            ['peach', 'Персик'],
          ]) +
          select('scale', 'Шрифт сообщений', [13, 14, 15, 16, 17, 18, 19, 20, 21, 22], ' px') +
          control(
            'glass',
            'Glass + MD3E',
            'Общие обои для чата и панелей. Размытие и прозрачность можно изменить в разделе «Стили и интерфейс».',
          ) +
          control('compact', 'Компактный список чатов') +
          control('clockSeconds', 'Секунды в сообщениях'),
      ) +
      group(
        'Сообщения',
        control(
          'autoMedia',
          'Предпросмотр медиа',
          'Автоматически загружать миниатюры изображений и стикеров.',
        ) +
          control('notifications', 'Системные уведомления', 'Пока процесс Hexagram работает в фоне.') +
          `<label class="stack"><b>Фильтр сообщений</b><span class="sub">Скрывать сообщения с любой из строк, кроме чата Telegram. Одна фраза на строку. Регистр не учитывается.</span><textarea rows="4" maxlength="1500" id="filters" placeholder="Слова или фразы">${e(s.filters)}</textarea>${btn('filterSave', 'check', 'Сохранить фильтр', 'soft')}</label>`,
      ) +
      '<p class="footnote">Hexagram 0.5.2 · Неофициальный клиент Telegram</p>',
  )
}
function pluginsPage() {
  const list = me.plugins
    .map(
      (
        p,
      ) => `<div class="group addon"><div class="control"><span class="tile">${ico('blocks')}</span><span class="grow"><b>${e(p.meta.name)}</b><span class="sub">${e(p.meta.author)} · ${e(p.meta.version)}</span></span>
 ${btn('toggle', '', p.enabled ? 'Включён' : 'Выключен', 'soft ' + (p.enabled ? 'on' : ''), p.meta.id)}${btn('remove', 'trash-2', 'Удалить', 'icon danger', p.meta.id)}</div>
 <p>${e(p.meta.description)}</p>${p.fields.map((f) => `<label class="control"><b>${e(f.text)}</b><input data-pid="${e(p.meta.id)}" name="${e(f.key)}" maxlength="499" ${f.kind === 'Switch' ? 'class="switch" type="checkbox" ' + (p.values[f.key] ? 'checked' : '') : `value="${e(p.values[f.key])}"`}></label>`).join('')}</div>`,
    )
    .join('')
  section(
    'blocks',
    'Плагины',
    'Совместимость с частью Python SDK exteraGram. Поддерживаются простые обработчики исходящего текста и настройки Input и Switch.',
    `<input type="file" id="pluginFile" hidden accept=".plugin,.py">${btn('import', 'plus', 'Установить .plugin', 'primary inline')}
 <h4>Установленные · ${me.plugins.length}</h4>${list || empty('blocks', 'Пока нет плагинов', 'Выберите файл или добавьте пример из каталога.')}` +
      group(
        'Встроенные примеры',
        ['Чистый текст', 'Подпись']
          .map((name, i) => {
            const exists = me.plugins.some((p) => p.meta.id === ['clean_spaces', 'signature'][i])
            return `<div class="control"><span class="grow"><b>${name}</b><span class="sub">${i ? 'Дописывает подпись к сообщениям' : 'Убирает лишние пробелы'}</span></span>${exists ? ico('check') : btn('sample', 'plus', 'Добавить', 'soft', i)}</div>`
          })
          .join(''),
      ) +
      `<div class="note">${ico('info')}<span>Плагин может изменить текст перед отправкой. Включайте только проверенные файлы. Java-хуки, сеть, доступ к файлам и .elyx не поддерживаются.</span></div>`,
  )
}
async function installPlugin(source) {
  me = await call('plugin', { op: 'install', source })
  pluginsPage()
  toast('Добавлено. Плагин пока выключен.')
}
function searchPage() {
  section(
    'at-sign',
    'Поиск по нику',
    'Найдите публичный профиль по @username или ссылке t.me.',
    `<form id="lookup"><div class="row"><input class="grow" name="name" aria-label="Имя пользователя" value="${e(lastHandle)}" maxlength="64" required placeholder="@username" autocomplete="off" autocapitalize="off"><button class="primary inline">${ico('search')}Найти</button></div>
 <label class="consent"><input name="outside" type="checkbox" ${external ? 'checked' : ''}><span>Отправить ник для проверки в VK, Одноклассники, MAX, GitHub, GitLab, DEV, Chess.com и Codeberg</span></label></form><div id="results"></div>
 <div class="note">${ico('info')}<span>${me.kind === 'bot' ? 'Бот может проверить каналы и публичные супергруппы. Для поиска людей войдите в личный аккаунт. ' : me.kind === 'demo' ? 'Для проверки в Telegram войдите в личный аккаунт. Сейчас доступна прямая ссылка. ' : ''}Номер виден только при доступе к нему в Telegram. Город регистрации Telegram не сообщает. Совпадение имени на разных сайтах не подтверждает, что аккаунты принадлежат одному человеку.</span></div>`,
  )
  searchResults()
  $('#lookup input').focus()
}
async function search(data) {
  lastHandle = data.name
  external = !!data.outside
  lookupResults = []
  $('#results').innerHTML = '<div class="spinner"></div>'
  try {
    const owner = me.active
    const rows = await call('search', { name: lastHandle, external })
    if (me?.active === owner) lookupResults = rows
  } finally {
    searchResults()
  }
}
function searchResults() {
  if (!$('#results')) return
  const labels = {
    link: 'Проверить вручную',
    found: 'Ник найден',
    public: 'Публичная страница с таким адресом',
    missing: 'Не найден',
    unknown: 'Не удалось проверить',
  }
  $('#results').innerHTML = lookupResults.length
    ? group(
        'Результаты',
        lookupResults
          .map(
            (r, i) =>
              `<div class="control"><span class="tile">${ico(r.source === 'Telegram' ? 'messages-square' : 'earth')}</span><span class="grow"><b>${e(r.source)} ${r.title ? '· ' + e(r.title) : ''}</b><span class="sub ${r.status === 'found' ? 'green' : ''}">${labels[r.status]}${r.phone && !me.prefs.streamer ? ' · +' + e(r.phone) : ''}</span></span>${r.chat ? btn('openFound', 'messages-square', 'Чат', 'soft', r.chat) : ''}${r.status !== 'missing' ? btn('external', 'external-link', 'Открыть профиль', 'icon', i) : ''}</div>`,
          )
          .join(''),
      )
    : ''
}
async function toolsAction(a, id) {
  if (a === 'devices') {
    const devices = await call('sessions')
    popup(
      'Активные сеансы',
      devices
        .map(
          (s) =>
            `<div class="control"><span class="grow"><b>${e(s.device || s.app)}</b><span class="sub">${e([s.app, s.place, s.last ? new Date(s.last * 1000).toLocaleString('ru') : ''].filter(Boolean).join(' · '))}</span>${s.pending ? '<span class="danger">Вход не подтверждён</span>' : ''}</span>${s.current ? '<span class="green">Этот</span>' : btn('terminate', 'log-out', 'Завершить сеанс', 'icon danger', s.hash)}</div>`,
        )
        .join(''),
    )
  }
  if (a === 'terminate')
    confirmAction(
      'Завершить сеанс?',
      'Telegram выйдет из аккаунта на выбранном устройстве.',
      'Завершить',
      async () => {
        await call('terminate', { hash: id })
        toast('Сеанс завершён')
      },
    )
  if (a === 'simulate') {
    me = await call('simulate')
    banner()
  }
  if (a === 'clear')
    confirmAction(
      'Очистить журнал?',
      'Локальные записи всех чатов этого аккаунта будут стёрты.',
      'Очистить',
      async () => {
        await pref('clear')
        toast('Журнал очищен')
      },
    )
  if (a === 'filterSave') {
    await pref('filters', $('#filters').value)
    await refreshDialogs()
    chat = null
    msgs = []
    toast('Фильтр сохранён')
  }
  if (a === 'sample') await installPlugin(assets.samples[Number(id)])
  if (a === 'import') $('#pluginFile').click()
  if (a === 'toggle') {
    me = await call('plugin', { op: 'toggle', id })
    pluginsPage()
  }
  if (a === 'remove')
    confirmAction('Удалить плагин?', 'Настройки плагина также будут удалены.', 'Удалить', async () => {
      me = await call('plugin', { op: 'remove', id })
      pluginsPage()
    })
  if (a === 'openFound') await features.selectPeer(id)
  if (a === 'external') await call('link', { url: lookupResults[Number(id)].url })
}
