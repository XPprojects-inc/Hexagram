const styles = [
  ['classic', 'Telegram'],
  ['md3', 'baseMD3'],
  ['md3e', 'MD3E'],
  ['glass', 'Glass + MD3E'],
]
const avatarShapes = [
  'Круг',
  'Скруглённый квадрат',
  'Квадрат',
  'Печенье',
  'Клевер',
  'Звезда',
  'Солнце',
  'Пятиугольник',
  'Шестиугольник',
]
// Use one normalized mask for every size. Only the outline spins, never the photo.
function avatarMask(shape, spin) {
  const key = shape + '-' + spin
  const mask = $('#avatarMask')
  if (mask.dataset.shape === key) return
  mask.dataset.shape = key
  const rotate = spin
    ? '<animateTransform attributeName="transform" type="rotate" from="0 .5 .5" to="360 .5 .5" dur="8s" repeatCount="indefinite"/>'
    : ''
  if (shape <= 2) {
    mask.innerHTML = `<rect width="1" height="1" rx="${[0.5, 0.24, 0.04][shape]}">${rotate}</rect>`
  } else {
    const [n, depth] = [
      [10, 0.08],
      [4, 0.15],
      [12, 0.13],
      [8, 0.1],
      [5, 0],
      [6, 0],
    ][shape - 3]
    const points = Array.from({ length: 120 }, (_, i) => {
      const a = (2 * Math.PI * i) / 120
      const wave = Math.cos(n * a) * (shape === 4 ? -1 : 1)
      const r = depth
        ? (1 - depth + depth * wave) / 2
        : (0.5 * Math.cos(Math.PI / n)) / Math.cos((a % ((2 * Math.PI) / n)) - Math.PI / n)
      return [(0.5 + r * Math.sin(a)).toFixed(4), (0.5 - r * Math.cos(a)).toFixed(4)].join(',')
    })
    mask.innerHTML = `<polygon points="${points.join(' ')}">${rotate}</polygon>`
  }
}
function applyAppearance(s) {
  const b = document.body
  for (const k of ['--accent', '--tint', '--out', '--primary', '--paper']) b.style.removeProperty(k)
  const css = {
    size: (s?.scale || 16) + 'px',
    radius: (s?.roundness ?? 16) + 'px',
    avatarSize: (s?.avatarSize ?? 48) + 'px',
    density: (s?.density ?? 8) + 'px',
    blur: (s?.blur ?? 30) + 'px',
    alpha: (s?.transparency ?? 42) + '%',
    bubbleAlpha: (s?.bubbleOpacity ?? 54) + '%',
    glassRadius: (s?.glassRadius ?? 18) + 'px',
    listWidth: (s?.listWidth ?? 25) + 'vw',
    bubbleWidth: (s?.bubbleWidth ?? 83) + '%',
    font: s?.font || 'Manrope',
  }
  for (const [k, v] of Object.entries(css)) b.style.setProperty('--' + k, v)
  b.dataset.mode = s?.mode || 'md3e'
  avatarMask(s?.glass ? s.avatarShape : 0, Boolean(s?.glass && s.avatarRotate && s.motion && s.avatarShape))
  if (!s) return
  if (s.background) b.style.setProperty('--paper', `url("data:image/jpeg;base64,${s.background}")`)
  if (s.customColor) {
    const dark = !b.classList.contains('light')
    const mix = (bg, p) => `color-mix(in srgb, ${s.customColor} ${p}%, ${bg})`
    b.style.setProperty('--accent', mix(dark ? 'white' : 'black', dark ? 58 : 55))
    b.style.setProperty('--tint', mix(dark ? '#201e20' : 'white', dark ? 29 : 23))
    b.style.setProperty('--out', mix(dark ? '#201e20' : 'white', dark ? 32 : 26))
    b.style.setProperty('--primary', mix('black', 52))
  }
  for (const k of ['motion', 'showTime', 'showTabs', 'showCounter', 'showWallpaper', 'avatars'])
    b.classList.toggle('no-' + k, !s[k])
  b.classList.toggle('gradient', s.chatGradient)
  b.classList.toggle('smooth', s.smooth && s.motion)
  b.classList.toggle('noTails', !s.bubbleTails)
  b.classList.toggle('labels', s.showLabels)
  b.classList.toggle('contrast', s.contrast)
  b.classList.toggle('unified', s.unified)
  b.classList.toggle('glassBorder', s.glassBorder)
  b.classList.toggle('customWall', !!s.background && s.showWallpaper)
}
matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
  if (me?.prefs.theme === 'system') displayTheme()
})
function slider(key, label, min, max, unit = 'px') {
  return control(
    key,
    label,
    '',
    `<div class="slider"><output>${me.prefs[key]} ${unit}</output><input aria-label="${label}" data-pref="${key}" data-num="1" type="range" min="${min}" max="${max}" value="${me.prefs[key]}"></div>`,
  )
}
document.addEventListener('input', (ev) => {
  const el = ev.target,
    key = el.dataset.pref
  if (!key || !['range', 'color'].includes(el.type)) return
  const isRange = el.type === 'range'
  if (isRange)
    el.previousElementSibling.textContent =
      el.value + ' ' + el.previousElementSibling.textContent.split(' ').pop()
  displayTheme()
  applyAppearance({ ...me.prefs, [key]: isRange ? Number(el.value) : el.value })
})
function syncLook() {
  if (!$('#styleModes')) return
  for (const b of document.querySelectorAll('#styleModes button')) {
    const on = b.dataset.id === me.prefs.mode
    b.classList.toggle('selected', on)
    b.setAttribute('aria-pressed', String(on))
  }
  $('#glassSliders').hidden = !me.prefs.glass
  $('#customColor').value = me.prefs.customColor || '#c789a0'
}
function appearance() {
  page = 'appearance'
  section(
    'palette',
    'Стили и интерфейс',
    'Изменения видны в образце и сохраняются в этом профиле.',
    `<div class="sample wallpaper"><div class="glassPreview">${avatar('Алиса Миронова', 1)}<b>Алиса Миронова</b>${ico('phone', 17)}</div><div class="message"><div class="bubble">Как выглядит чат?<time>10:24</time></div></div><div class="message out"><div class="bubble">Вот так<time>10:25 ${ico('check', 14)}</time></div></div></div>
 <div id="styleModes">${styles.map(([id, label]) => `<button class="styleChoice tab" data-a="style" data-id="${id}"><span class="styleCard ${id}"><i></i><i></i><i></i></span>${label}</button>`).join('')}</div>` +
      `<div id="glassSliders">${group(
        'Glass + MD3E',
        control('unified', 'Единый фон', 'Продолжить обои чата под списком диалогов и профилем.') +
          slider('blur', 'Размытие панелей', 0, 48) +
          slider('transparency', 'Плотность панелей', 15, 85, '%') +
          slider('bubbleOpacity', 'Плотность сообщений', 20, 95, '%') +
          slider('glassRadius', 'Скругление панелей', 8, 28) +
          control('glassBorder', 'Тонкая обводка') +
          select(
            'avatarShape',
            'Форма аватара',
            avatarShapes.map((label, i) => [i, label]),
          ) +
          control('avatarRotate', 'Вращать контур аватара', 'Для фигурных аватаров при включённой анимации.'),
      )}</div>` +
      group(
        'Цвет и фон',
        select('theme', 'Тема', [
          ['system', 'Системная'],
          ['dark', 'Тёмная'],
          ['light', 'Светлая'],
        ]) +
          select('accent', 'Цветовая схема', [
            ['rose', 'Роза'],
            ['blue', 'Синий'],
            ['mint', 'Мята'],
            ['violet', 'Сирень'],
            ['peach', 'Персик'],
          ]) +
          control(
            '',
            'Свой цвет',
            'Цвет сообщений и выделения подбирается по акценту.',
            `<input id="customColor" aria-label="Свой цвет" type="color" data-pref="customColor">`,
          ) +
          control('showWallpaper', 'Фон переписки') +
          `<div class="row"><label class="flat filepick">${ico('image')}Выбрать обои<input type="file" accept="image/jpeg,image/png,image/webp" id="wallInput" hidden></label>${btn('clearWall', 'rotate-ccw', 'Встроенный фон')}</div>`,
      ) +
      group(
        'Сообщения',
        select('font', 'Шрифт', ['Manrope', 'Roboto', 'Segoe UI', 'Arial', 'Georgia', 'monospace']) +
          slider('scale', 'Размер текста', 13, 22) +
          slider('roundness', 'Скругление', 0, 28) +
          slider('bubbleWidth', 'Ширина реплики', 56, 96, '%') +
          control('showTime', 'Время в сообщениях') +
          control('showCounter', 'Счётчик символов') +
          control('showEmoji', 'Кнопка эмодзи') +
          control('showCall', 'Трубка в шапке чата'),
      ) +
      group(
        'Список чатов',
        slider('avatarSize', 'Размер аватаров', 32, 64) +
          slider('density', 'Отступы', 2, 16) +
          control('avatars', 'Загружать фото профилей') +
          control('showPreviews', 'Показывать текст последней реплики') +
          control('showFolders', 'Папки над списком'),
      ) +
      group(
        'Элементы чата',
        control('quickActions', 'Быстрые действия у сообщения') +
          control('bubbleTails', 'Уголки сообщений') +
          control('chatGradient', 'Градиент исходящих сообщений') +
          control('smooth', 'Плавная прокрутка') +
          control('showPins', 'Значки закреплений') +
          control('showMute', 'Значки беззвучных чатов') +
          control('hideArchive', 'Скрыть архив в списке') +
          control('showStories', 'Кнопка историй в поиске'),
      ) +
      group(
        'Широкий экран',
        slider('listWidth', 'Ширина списка', 20, 38, '%') +
          control('showPanel', 'Профиль справа') +
          control('showTabs', 'Вкладки снизу') +
          control('showLabels', 'Подписи у значков'),
      ) +
      group(
        'Доступность',
        control('contrast', 'Повышенный контраст') + control('motion', 'Анимация интерфейса'),
      ) +
      btn('resetLook', 'rotate-ccw', 'Сбросить оформление', 'flat danger'),
  )
  $('.title').insertAdjacentHTML('afterbegin', btn('settingsBack', 'arrow-left', 'К настройкам'))
  syncLook()
}
async function imageInput(input) {
  const file = input.files[0],
    owner = me.active
  if (!file) return
  if (!['image/png', 'image/webp', 'image/jpeg'].includes(file.type) || file.size > 12 * 1024 ** 2)
    throw Error('Выберите JPEG, PNG или WebP до 12 МБ.')
  const img = await createImageBitmap(file)
  const wall = input.id === 'wallInput',
    side = Math.min(img.width, img.height),
    w = wall ? img.width : side,
    h = wall ? img.height : side
  const factor = Math.min(1, (wall ? 1440 : 800) / Math.max(w, h))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, w * factor)
  canvas.height = Math.max(1, h * factor)
  canvas
    .getContext('2d')
    .drawImage(img, (img.width - w) / 2, (img.height - h) / 2, w, h, 0, 0, canvas.width, canvas.height)
  img.close()
  const data = canvas.toDataURL('image/jpeg', wall ? 0.74 : 0.9).split(',')[1]
  if (owner !== me?.active) return
  if (wall) {
    await pref('background', data)
    await pref('showWallpaper', true)
    $('[data-pref=showWallpaper]').checked = true
    toast('Обои сохранены')
  } else {
    popup(
      'Новое фото',
      `<img class="crop" alt="Квадратное фото профиля" src="data:image/jpeg;base64,${data}"><button class="primary" id="saveAvatar">Сохранить фото</button>`,
    )
    $('#saveAvatar').onclick = async (ev) => {
      ev.currentTarget.disabled = true
      try {
        profileData = await call('changeAvatar', { image: data })
        invalidateMedia()
        settingsPage()
        profileEditor()
      } catch (err) {
        toast(err.message)
        if ($('#saveAvatar')) $('#saveAvatar').disabled = false
      }
    }
  }
}
Object.assign(features, {
  appearance,
  async style(id) {
    await pref('mode', id)
    syncLook()
  },
  settingsBack() {
    renderShell('settings')
  },
  async clearWall() {
    await pref('background', '')
    toast('Фоновое фото удалено')
  },
  resetLook() {
    confirmAction(
      'Сбросить оформление?',
      'Обои будут удалены, настройки внешнего вида вернутся к исходным.',
      'Сбросить',
      async () => {
        await pref('resetLook')
        showProfile = true
        appearance()
      },
    )
  },
})
