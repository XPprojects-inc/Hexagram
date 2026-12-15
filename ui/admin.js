const groupKind = (c) => ['group', 'channel', 'supergroup'].includes(c?.kind)
const flat = (a, icon, label, id = '') => btn(a, icon, label, 'flat', id)
const actionButton = (a, label, id = '') => btn(a, '', label, 'primary', id)
const inputValue = (name) => modal.querySelector('[name="' + name + '"]')?.value || ''
const opt = (choices, current = '') =>
  Object.entries(choices)
    .map(([k, v]) => `<option value="${e(k)}" ${String(current) === k ? 'selected' : ''}>${e(v)}</option>`)
    .join('')
const selectField = (key, label, choices, current) =>
  `<label class="pick">${e(label)}<select name="${key}">${opt(choices, current)}</select></label>`
const tick = (key, label, checked) =>
  `<label class="pick"><span>${e(label)}</span><input type="checkbox" name="${e(key)}" ${checked ? 'checked' : ''}></label>`
const checkedValues = () =>
  Array.from(modal.querySelectorAll('input[type=checkbox]:checked'), (el) => el.name)
let community = null
async function adminRequest(task, data = {}) {
  if (!community || community.chat !== chat?.id || community.profile !== me.active)
    throw Error('Выберите сообщество снова.')
  return call('admin', { chat: community.chat, task, ...data })
}
const adminBack = () => flat('admin', 'arrow-left', 'К сообществу')
function panel(label, html) {
  popup(label, html + adminBack())
  modal.scrollTop = 0
}
function saveAdmin(task, data, question, detail) {
  const c = community
  confirmAction(question, detail || c.name, 'Подтвердить', async () => {
    if (c !== community) throw Error('Обновите список.')
    await adminRequest(task, data)
    await refreshDialogs()
    if (task === 'deleteMessage') await loadMessages()
    toast('Изменения применены')
  })
}
const rightsList = (labels, selected) =>
  Object.entries(labels)
    .map(([k, v]) => tick(k, v, selected.includes(k)))
    .join('')
async function showMembers(scope = 'all', offset = 0, q = '') {
  const x = community
  const { rows, more } = await adminRequest('members', { scope, offset, q })
  x.members = rows
  x.memberPage = { scope, offset, q }
  panel(
    'Участники',
    (x.basic
      ? ''
      : selectField(
          'scope',
          'Раздел',
          {
            all: 'Все',
            admins: 'Администраторы',
            bots: 'Боты',
            limited: 'Ограниченные',
            banned: 'Заблокированные',
          },
          scope,
        )) +
      field('q', 'Поиск по общему списку', 'Имя или @username') +
      flat('findMembers', 'search', 'Показать') +
      rows
        .map((u, i) =>
          flat(
            'member',
            'user-round',
            u.name + ' · ' + (u.username ? '@' + u.username + ' · ' : '') + u.role,
            i,
          ),
        )
        .join('') +
      (!rows.length ? '<p>Никого нет</p>' : '') +
      (offset ? flat('membersPage', 'arrow-left', 'Назад', -50) : '') +
      (more ? flat('membersPage', 'arrow-right', 'Дальше', 50) : ''),
  )
  modal.querySelector('[name=q]').value = q
}
Object.assign(features, {
  async admin() {
    checkUser()
    const c = chat
    community = { chat: c.id, profile: me.active }
    const info = await adminRequest('summary')
    if (chat !== c) return
    Object.assign(community, info)
    const can = (key) => info.can.includes(key)
    panelCommunity(info, can)
  },
  adminInfo() {
    const c = community
    panel(
      'Данные сообщества',
      field('title', 'Название', '', 'text', 'maxlength=128') +
        `<label class="field">Описание<textarea name="about" maxlength="255" rows="4">${e(c.about)}</textarea></label>` +
        actionButton('adminSave', 'Сохранить') +
        (c.owner && !c.basic
          ? field('username', 'Публичное имя', 'Пустое поле снимает публичное имя') +
            flat('publicName', 'at-sign', 'Обновить публичное имя')
          : ''),
    )
    modal.querySelector('[name=title]').value = c.name
    if (modal.querySelector('[name=username]')) modal.querySelector('[name=username]').value = c.username
  },
  adminSave() {
    saveAdmin(
      'info',
      { title: inputValue('title'), about: inputValue('about') },
      'Обновить сведения?',
      inputValue('title') + ' · ' + inputValue('about'),
    )
  },
  publicName() {
    saveAdmin(
      'username',
      { username: inputValue('username') },
      'Изменить публичную ссылку?',
      inputValue('username') || 'Старое публичное имя станет недоступно.',
    )
  },
  members() {
    return showMembers()
  },
  findMembers() {
    return showMembers(inputValue('scope') || 'all', 0, inputValue('q'))
  },
  membersPage(id) {
    const p = community.memberPage
    return showMembers(p.scope, p.offset + Number(id), p.q)
  },
  async member(i) {
    const c = community,
      u = c.members[i]
    c.selected = u
    const person = await adminRequest('person', { user: u.id })
    c.person = person
    const can = (k) => c.can.includes(k)
    panel(
      u.name,
      '<p>' +
        e(u.role) +
        '</p>' +
        (can('add_admins') ? flat('role', 'shield-check', 'Права администратора') : '') +
        (can('ban_users')
          ? (c.basic
              ? ''
              : person.blocked
                ? flat('memberAction', 'check', 'Снять блокировку', 'unban')
                : flat('restrict', 'sliders-horizontal', 'Ограничения') +
                  flat('memberAction', 'circle-off', 'Заблокировать', 'ban')) +
            (!person.blocked ? flat('memberAction', 'x', 'Исключить', 'remove') : '')
          : '') +
        flat('members', 'users', 'К списку участников'),
    )
  },
  role() {
    const c = community
    panel(
      'Администратор · ' + c.selected.name,
      (c.basic
        ? tick('admin', 'Назначить администратором', c.selected.role === 'Администратор')
        : rightsList(c.mods, c.person.admin) +
          field('rank', 'Должность', 'До 16 символов', 'text', 'maxlength=16')) +
        actionButton('roleSave', 'Применить') +
        flat('demote', 'user-round', 'Снять все права администратора'),
    )
    if (!c.basic) modal.querySelector('[name=rank]').value = c.person.rank
  },
  roleSave() {
    const c = community
    saveAdmin(
      'role',
      { user: c.selected.id, values: checkedValues(), rank: inputValue('rank') },
      'Обновить права?',
      c.selected.name +
        ' · ' +
        (checkedValues()
          .map((k) => c.mods[k] || 'Администратор')
          .join(', ') || 'Снять права'),
    )
  },
  demote() {
    saveAdmin(
      'role',
      { user: community.selected.id, values: [] },
      'Снять права администратора?',
      community.selected.name,
    )
  },
  restrict() {
    const c = community
    panel(
      'Запретить · ' + c.selected.name,
      rightsList(c.deny, c.person.restricted) +
        selectField('hours', 'Срок', { 0: 'Бессрочно', 1: 'Час', 24: 'Сутки', 168: 'Неделя' }) +
        actionButton('memberAction', 'Сохранить ограничения', 'restrict'),
    )
  },
  memberAction(task) {
    saveAdmin(
      task,
      { user: community.selected.id, values: checkedValues(), hours: inputValue('hours') || 0 },
      {
        restrict: 'Изменить ограничения?',
        ban: 'Заблокировать?',
        unban: 'Разблокировать?',
        remove: 'Исключить из чата?',
      }[task],
      community.selected.name,
    )
  },
  defaults() {
    const c = community
    panel('Запретить участникам', rightsList(c.deny, c.defaults) + actionButton('saveDefaults', 'Применить'))
  },
  saveDefaults() {
    saveAdmin('defaults', { values: checkedValues() }, 'Изменить права для всех участников?')
  },
  slow() {
    panel(
      'Медленный режим',
      selectField(
        'slow',
        'Интервал',
        { 0: 'Отключён', 10: '10 с', 30: '30 с', 60: '1 мин', 300: '5 мин', 900: '15 мин', 3600: 'Час' },
        community.slow,
      ) + actionButton('saveSlow', 'Применить'),
    )
  },
  saveSlow() {
    saveAdmin('slow', { value: inputValue('slow') }, 'Изменить медленный режим?')
  },
  joinRule() {
    saveAdmin(
      'join',
      { value: !community.join },
      community.join ? 'Отключить одобрение заявок?' : 'Включить одобрение заявок?',
    )
  },
  async invitations() {
    const links = await adminRequest('invites')
    community.links = links
    panel(
      'Приглашения',
      field('username', 'Добавить участника', '@username') +
        flat('addPerson', 'user-round-plus', 'Пригласить') +
        flat('linkForm', 'plus', 'Создать ссылку') +
        links.map((x, i) => flat('inviteDetails', 'link-2', x.title + ' · ' + x.uses, i)).join(''),
    )
  },
  inviteDetails(id) {
    const l = community.links[id]
    panel(
      l.title,
      `<input class="linkBox" readonly value="${e(l.link)}">` +
        flat('revokeLink', 'x', 'Отозвать ссылку', id),
    )
  },
  revokeLink(i) {
    saveAdmin('revoke', { link: community.links[i].link }, 'Отозвать приглашение?', community.links[i].link)
  },
  addPerson() {
    saveAdmin(
      'invite',
      { username: inputValue('username') },
      'Добавить участника?',
      inputValue('username') + ' → ' + community.name,
    )
  },
  linkForm() {
    panel(
      'Новая ссылка',
      field('label', 'Метка', 'Название ссылки') +
        selectField('days', 'Срок', { 0: 'Без срока', 1: 'Сутки', 7: 'Неделя', 30: '30 дней' }) +
        tick('approval', 'По заявке', false) +
        actionButton('issueLink', 'Создать ссылку'),
    )
  },
  async issueLink() {
    const link = await adminRequest('issue', {
      title: inputValue('label'),
      days: inputValue('days'),
      request: checkedValues().includes('approval'),
    })
    panel('Приглашение создано', `<input class="linkBox" readonly value="${e(link)}">`)
  },
  async requests() {
    const rows = await adminRequest('requests')
    community.requests = rows
    panel(
      'Заявки',
      rows
        .map(
          (u, i) =>
            `<p>${e(u.name)} · ${e(u.about)}</p><div class="row">${flat('approve', 'check', 'Принять', i)}${flat('reject', 'x', 'Отклонить', i)}</div>`,
        )
        .join('') || '<p>Новых заявок нет</p>',
    )
  },
  approve(i) {
    reviewRequest(i, true)
  },
  reject(i) {
    reviewRequest(i, false)
  },
  async adminLog(max) {
    const rows = await adminRequest('log', { max: max || 0 })
    const labels = {
      ChangeTitle: 'Название',
      ChangeAbout: 'Описание',
      ChangeUsername: 'Публичное имя',
      ChangePhoto: 'Аватар',
      ParticipantJoin: 'Вступление',
      ParticipantLeave: 'Выход',
      ParticipantInvite: 'Приглашение',
      ParticipantToggleBan: 'Ограничения',
      ParticipantToggleAdmin: 'Права администратора',
      DeleteMessage: 'Удаление сообщения',
      EditMessage: 'Правка сообщения',
      UpdatePinned: 'Закрепление',
      ToggleSlowMode: 'Медленный режим',
      DefaultBannedRights: 'Права участников',
    }
    panel(
      'Журнал действий',
      (rows
        .map(
          (r) =>
            `<div class="log"><b>${e(r.actor)}</b><p>${e(labels[r.action] || r.action)} · ${new Date(r.date * 1000).toLocaleString('ru')}</p></div>`,
        )
        .join('') || '<p>Нет недавних действий</p>') +
        (rows.length === 40 ? flat('adminLog', 'history', 'Ранее', rows.at(-1).id) : ''),
    )
  },
  adminDelete(id) {
    community = { chat: chat.id, profile: me.active, name: chat.title }
    saveAdmin('deleteMessage', { id }, 'Удалить для всех?', rowById(id).text || chat.title)
  },
})
function reviewRequest(i, value) {
  const person = community.requests[i]
  saveAdmin(
    'approve',
    { user: person.id, value },
    value ? 'Принять заявку?' : 'Отклонить заявку?',
    person.name,
  )
}
function panelCommunity(c, can) {
  popup(
    c.name,
    `<p>${e(c.about)} ${c.count ? ' · ' + e(c.count) : ''}</p>` +
      (can('change_info') ? flat('adminInfo', 'pen-line', 'Название и описание') : '') +
      flat('members', 'users', 'Участники') +
      (can('invite_users')
        ? flat('invitations', 'link-2', 'Приглашения') +
          flat('requests', 'user-round-plus', 'Заявки') +
          (c.basic
            ? ''
            : flat(
                'joinRule',
                'shield-check',
                c.join ? 'Отключить одобрение заявок' : 'Включить одобрение заявок',
              ))
        : '') +
      (can('ban_users') && !c.broadcast
        ? flat('defaults', 'sliders-horizontal', 'Общие ограничения') +
          (c.basic ? '' : flat('slow', 'clock', 'Медленный режим'))
        : '') +
      (c.admin && !c.basic ? flat('adminLog', 'history', 'Журнал действий') : ''),
  )
}
