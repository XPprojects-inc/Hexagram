const desktop = document.querySelector('.desktop')
const modes = document.querySelector('.modes')
const dialog = document.querySelector('dialog')
const share = document.querySelector('#share')
const statusText = document.querySelector('output')
modes.hidden = false
for (const option of modes.children) {
  option.addEventListener('click', () => {
    for (const other of modes.children) other.setAttribute('aria-pressed', String(other === option))
    desktop.href = 'gallery/0.5.0-' + option.dataset.file + '.jpg'
    desktop.firstElementChild.src = desktop.href
    desktop.firstElementChild.alt =
      option.dataset.file === 'settings'
        ? 'Настройки оформления Hexagram'
        : option.textContent + ' тема Glass с панелью профиля'
  })
}
if (dialog.showModal) {
  for (const link of document.querySelectorAll('.screens a')) {
    link.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
      event.preventDefault()
      const img = dialog.querySelector('img')
      img.src = link.href
      img.alt = link.firstElementChild.alt
      dialog.showModal()
    })
  }
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close()
  })
}
share.hidden = false
share.addEventListener('click', async () => {
  const url = new URL('./', location.href).href
  statusText.textContent = ''
  try {
    if (navigator.share) {
      await navigator.share({ title: document.title, url })
      return
    }
    await navigator.clipboard.writeText(url)
    statusText.textContent = 'Ссылка скопирована'
  } catch (error) {
    if (error.name !== 'AbortError') statusText.textContent = url
  }
})
