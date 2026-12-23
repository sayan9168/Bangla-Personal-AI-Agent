const TEXT = {
  bn: {
    password: 'পাসওয়ার্ড', login: 'লগইন', logout: 'লগআউট', viewing: 'কার তথ্য দেখছো',
    loginHint: '.env ফাইলের DASHBOARD_PASSWORD। সেট না থাকলে পাসওয়ার্ড সার্ভারের লগে পাবে।',
    chat: 'আলাপ', reminders: 'রিমাইন্ডার ও টাস্ক', calendar: 'ক্যালেন্ডার', memory: 'স্মৃতি', channels: 'চ্যানেল ও অবস্থা',
    conversations: 'আলাপের তালিকা', newChat: 'নতুন আলাপ', untitled: 'নতুন আলাপ', writeHere: 'কিছু লেখো…', send: 'পাঠাও',
    readOnly: 'অন্য ব্যবহারকারীর আলাপ শুধু দেখা যায়।', thinking: 'ভাবছি…',
    emptyChat: 'বাংলা, Banglish বা ইংরেজিতে লেখো। যেমন: “কাল সকাল ৮টায় ওষুধের কথা মনে করিয়ে দিও”।',
    what: 'কী মনে করাতে বা করতে হবে', type: 'ধরন', reminder: 'রিমাইন্ডার', task: 'এজেন্ট টাস্ক', repeat: 'কতবার',
    once: 'একবার', daily: 'প্রতিদিন', weekly: 'প্রতি সপ্তাহে', customCron: 'নিজের cron', when: 'কখন', add: 'যোগ করো',
    taskHint: 'রিমাইন্ডার হুবহু লেখাটাই পাঠায়। টাস্কে এজেন্ট কাজটা করে ফলাফল পাঠায়, যেমন “আজকের খবরের সারাংশ দাও”। প্রতিদিন বা প্রতি সপ্তাহে বাছলে তারিখ থেকে শুধু সময় ও বার নেওয়া হয়।',
    title: 'শিরোনাম', start: 'শুরু', end: 'শেষ', place: 'জায়গা', remindBefore: 'রিমাইন্ডার', noReminder: 'না',
    min10: '১০ মিনিট আগে', min30: '৩০ মিনিট আগে', hour1: '১ ঘণ্টা আগে', day1: '১ দিন আগে',
    newFact: 'যা মনে রাখতে হবে', searchMemory: 'স্মৃতি ও পুরনো আলাপে খোঁজো', people: 'ব্যবহারকারী', unlink: 'WhatsApp আনলিংক করো',
    lists: 'কাজ ও খরচ', todos: 'কাজের তালিকা', newTodo: 'নতুন কাজ', done: 'হয়েছে', noTodos: 'কোনো কাজ বাকি নেই।',
    expenses: 'খরচ', amount: 'টাকা', category: 'কীসে', day: 'তারিখ', note: 'নোট', month: 'মাস', noExpenses: 'এই মাসে কোনো খরচ লেখা নেই।',
    attach: 'ফাইল বা ছবি দাও', record: 'ভয়েস রেকর্ড করো', recording: 'রেকর্ড হচ্ছে… শেষ করতে মাইক বাটন চাপো', noMic: 'মাইক্রোফোন ব্যবহার করা যাচ্ছে না।',
    briefing: 'রোজকার ব্রিফিং', voice: 'ভয়েস মেসেজ', photos: 'ছবি বোঝা', linked: 'যুক্ত',
    remove: 'মোছো', cancel: 'বাতিল', noJobs: 'কোনো রিমাইন্ডার নেই।', noEvents: 'সামনে কোনো ইভেন্ট নেই।', noMemories: 'কিছু পাওয়া যায়নি।',
    model: 'মডেল', on: 'চালু', off: 'বন্ধ', email: 'ইমেইল পড়া', shell: 'Shell টুল', access: 'Telegram-এ কারা', listed: 'শুধু ALLOWED_USERS', everyone: 'সবাই (ALLOWED_USERS খালি)',
    admin: 'অ্যাডমিন', blocked: 'অনুমতি নেই', me: 'আমি (ড্যাশবোর্ড)', failed: 'পাঠানো যায়নি', archived: 'পুরনো আলাপ',
    waQr: 'ফোনে WhatsApp → Linked devices → Link a device খুলে এই QR স্ক্যান করো।', waConnected: 'সংযুক্ত নম্বর:', waWaiting: 'ব্রিজের সাথে সংযোগের অপেক্ষা…',
    waSelf: 'নিজের “Message yourself” চ্যাটে লিখলেই এজেন্ট উত্তর দেবে।', confirmUnlink: 'WhatsApp আনলিংক করবে?', offline: 'সার্ভারে সংযোগ নেই।',
  },
  en: {
    password: 'Password', login: 'Log in', logout: 'Log out', viewing: 'Showing data of',
    loginHint: 'DASHBOARD_PASSWORD from the .env file. If it is not set, the server log shows one.',
    chat: 'Chat', reminders: 'Reminders and tasks', calendar: 'Calendar', memory: 'Memory', channels: 'Channels and status',
    conversations: 'Conversations', newChat: 'New chat', untitled: 'New chat', writeHere: 'Write something…', send: 'Send',
    readOnly: 'Conversations of other users are read-only.', thinking: 'Thinking…',
    emptyChat: 'Write in Bangla, Banglish or English, for example: “remind me tomorrow at 8 to take my medicine”.',
    what: 'What to remind or do', type: 'Type', reminder: 'Reminder', task: 'Agent task', repeat: 'Repeat',
    once: 'Once', daily: 'Every day', weekly: 'Every week', customCron: 'Custom cron', when: 'When', add: 'Add',
    taskHint: 'A reminder sends the text as it is. For a task the agent does the work and sends the result, e.g. “summarize today’s news”. Every day and every week use only the time and weekday of the date.',
    title: 'Title', start: 'Start', end: 'End', place: 'Place', remindBefore: 'Reminder', noReminder: 'None',
    min10: '10 minutes before', min30: '30 minutes before', hour1: '1 hour before', day1: '1 day before',
    newFact: 'Something to remember', searchMemory: 'Search memory and old conversations', people: 'Users', unlink: 'Unlink WhatsApp',
    lists: 'To-do and expenses', todos: 'To-do list', newTodo: 'New item', done: 'Done', noTodos: 'Nothing left to do.',
    expenses: 'Expenses', amount: 'Amount', category: 'Category', day: 'Date', note: 'Note', month: 'Month', noExpenses: 'No expenses this month.',
    attach: 'Attach a file or photo', record: 'Record a voice message', recording: 'Recording… press the microphone to stop', noMic: 'The microphone cannot be used.',
    briefing: 'Daily briefing', voice: 'Voice messages', photos: 'Photos', linked: 'linked',
    remove: 'Delete', cancel: 'Cancel', noJobs: 'No reminders.', noEvents: 'No upcoming events.', noMemories: 'Nothing found.',
    model: 'Model', on: 'On', off: 'Off', email: 'Email reading', shell: 'Shell tool', access: 'Telegram access', listed: 'Only ALLOWED_USERS', everyone: 'Everyone (ALLOWED_USERS is empty)',
    admin: 'admin', blocked: 'not allowed', me: 'Me (dashboard)', failed: 'Not delivered', archived: 'Old conversation',
    waQr: 'On your phone open WhatsApp → Linked devices → Link a device and scan this code.', waConnected: 'Connected number:', waWaiting: 'Waiting for the bridge…',
    waSelf: 'Write in your own “Message yourself” chat and the agent answers.', confirmUnlink: 'Unlink WhatsApp?', offline: 'Cannot reach the server.',
  },
}

let ME = 'web:admin' // another id once the dashboard is linked to an app
const $ = (selector) => document.querySelector(selector)
const storage = {
  // Storage can be blocked inside an iframe; the page still works without it.
  get(key) { try { return sessionStorage.getItem(key) } catch { return null } },
  set(key, value) { try { value ? sessionStorage.setItem(key, value) : sessionStorage.removeItem(key) } catch { /* blocked */ } },
}

let token = storage.get('token')
let language = storage.get('language') || 'bn'
let people = []
let user = ME
let session = null // the conversation on screen
let sending = false
let lastMessages = ''

const t = (key) => TEXT[language][key]

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props)
  node.append(...children)
  return node
}

/** Fill a select. Unchanged options are left alone so polling cannot close an open menu. */
function setOptions(selector, options, selected) {
  const select = $(selector)
  const key = JSON.stringify(options)
  if (select.dataset.key !== key) {
    select.replaceChildren(...options.map(([label, value]) => new Option(label, value)))
    select.dataset.key = key
  }
  select.value = selected
}

// --- server ---------------------------------------------------------------

async function api(path, { method = 'GET', body, query = {} } = {}) {
  let res
  try {
    res = await fetch(`/api/${path}?${new URLSearchParams(query)}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body && !(body instanceof FormData) && { 'Content-Type': 'application/json' }),
      },
      body: body instanceof FormData ? body : body && JSON.stringify(body),
    })
  } catch {
    throw new Error(t('offline'))
  }
  const data = await res.json().catch(() => ({}))
  if (res.status === 401 && path !== 'login') showLogin()
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`)
  return data
}

function notice(message) {
  $('#notice').textContent = message
  $('#notice').hidden = !message
}

/** Run a user action and show its error, if any. */
async function attempt(action) {
  notice('')
  try {
    await action()
  } catch (err) {
    notice(err.message)
  }
}

// --- pages ----------------------------------------------------------------

const pages = { chat: loadChat, reminders: loadJobs, calendar: loadEvents, lists: loadLists, memory: loadMemories, channels: loadChannels }
const page = () => (location.hash.slice(1) in pages ? location.hash.slice(1) : 'chat')

function showPage() {
  for (const name of Object.keys(pages)) $(`#${name}`).hidden = name !== page()
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === `#${page()}`) link.setAttribute('aria-current', 'page')
    else link.removeAttribute('aria-current')
  }
  attempt(pages[page()])
}

async function loadChat() {
  const wanted = { user, session }
  const data = await api('chat', { query: { user, ...(session && { session }) } })
  if (wanted.user !== user || wanted.session !== session) return // switched meanwhile
  session = data.session
  setOptions('#session', data.sessions.map((s) => [`${s.title || t('untitled')} (${s.messages})`, s.id]), session)
  $('#new-session').hidden = $('#composer').hidden = user !== ME
  $('#read-only').hidden = user === ME
  if (sending) return // keep the message that is on its way

  const key = JSON.stringify([user, session, language, data.messages.map((m) => m.id)])
  if (key === lastMessages) return
  lastMessages = key
  $('#messages').replaceChildren(...data.messages.map((m) => bubble(m.role, m.content)))
  if (!data.messages.length) $('#messages').append(el('p', { className: 'empty', textContent: t('emptyChat') }))
  scrollDown()
}

const bubble = (role, text) => el('div', { className: `message ${role}`, textContent: text })
const scrollDown = () => ($('#messages').scrollTop = $('#messages').scrollHeight)

$('#composer').addEventListener('submit', async (event) => {
  event.preventDefault()
  const input = $('#text')
  const text = input.value.trim()
  const file = attached
  if ((!text && !file) || sending) return
  sending = true
  input.value = ''
  attach(null)
  $('#send').disabled = true
  $('#messages .empty')?.remove()
  const mine = bubble('user', [file && `📎 ${file.name}`, text].filter(Boolean).join('\n'))
  const pending = bubble('assistant pending', t('thinking'))
  $('#messages').append(mine, pending)
  scrollDown()
  await attempt(async () => {
    try {
      let body = { text }
      if (file) {
        body = new FormData()
        body.append('text', text)
        body.append('file', file, file.name)
      }
      const { reply } = await api(file ? 'chat/file' : 'chat', { method: 'POST', body })
      pending.replaceWith(bubble('assistant', reply))
      scrollDown()
      // Commands and errors are not part of the stored conversation, so leave
      // the page as it is unless the command changed the conversation.
      if (/^\/(new|switch|clear)\b/.test(text)) {
        session = null
        lastMessages = ''
        sending = false
        await loadChat()
      }
      if (/^\/(link|unlink)\b/.test(text)) {
        ME = user = (await api('status')).me
        await loadPeople()
      }
    } catch (err) {
      pending.remove()
      mine.remove()
      input.value ||= text
      if (file && !attached) attach(file)
      throw err
    } finally {
      sending = false
      $('#send').disabled = false
    }
  })
  input.focus()
})

// --- files and voice --------------------------------------------------------

let attached = null
let recorder = null

function attach(file) {
  attached = file
  $('#file').value = ''
  $('#file-name').textContent = file ? `📎 ${file.name} ✕` : ''
  $('#file-name').hidden = !file
}

$('#attach').addEventListener('click', () => $('#file').click())
$('#file').addEventListener('change', (event) => {
  const [file] = event.target.files
  if (file) attach(file)
})
$('#file-name').addEventListener('click', () => !recorder && attach(null))

$('#record').addEventListener('click', () => {
  if (recorder) return recorder.stop()
  attempt(async () => {
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      throw new Error(t('noMic')) // refused, no device, or the page is not on HTTPS
    }
    const chunks = []
    recorder = new MediaRecorder(stream)
    recorder.addEventListener('dataavailable', (event) => chunks.push(event.data))
    recorder.addEventListener('stop', () => {
      for (const track of stream.getTracks()) track.stop()
      const type = recorder.mimeType
      recorder = null
      $('#record').setAttribute('aria-pressed', 'false')
      attach(new File(chunks, type.includes('mp4') ? 'voice.m4a' : 'voice.webm', { type }))
      $('#composer').requestSubmit()
    })
    recorder.start()
    $('#record').setAttribute('aria-pressed', 'true')
    $('#file-name').textContent = t('recording')
    $('#file-name').hidden = false
  })
})

$('#text').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    $('#composer').requestSubmit()
  }
})

$('#session').addEventListener('change', (event) =>
  attempt(async () => {
    session = Number(event.target.value)
    if (user === ME) await api(`sessions/${session}/switch`, { method: 'POST' })
    await loadChat()
  }),
)

$('#new-session').addEventListener('click', () =>
  attempt(async () => {
    session = (await api('sessions', { method: 'POST', body: {} })).id
    await loadChat()
    $('#text').focus()
  }),
)

// --- lists ----------------------------------------------------------------

function formatTime(epoch) {
  const timeZone = people.find((p) => p.id === user)?.timezone
  return new Date(epoch * 1000).toLocaleString(language === 'bn' ? 'bn-IN' : 'en-IN', {
    timeZone, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}

function item(title, details, action) {
  const body = el('div', {}, title)
  for (const [text, className] of details) if (text) body.append(el('small', { textContent: text, className: className ?? '' }))
  const li = el('li', {}, body)
  if (action) {
    const { method = 'DELETE', path, label } = action
    const button = el('button', { type: 'button', className: method === 'DELETE' ? 'danger' : '', textContent: label })
    button.addEventListener('click', () => attempt(async () => {
      button.disabled = true
      try {
        await api(path, { method, query: { user } })
        await pages[page()]()
      } finally {
        button.disabled = false
      }
    }))
    li.append(button)
  }
  return li
}

function fill(selector, items, emptyText) {
  $(selector).replaceChildren(...(items.length ? items : [el('li', { className: 'empty', textContent: emptyText })]))
}

async function loadJobs() {
  const jobs = await api('jobs', { query: { user } })
  fill('#jobs', jobs.map((job) => item(
    job.text,
    [
      [`${t(job.kind)} · ${formatTime(job.next_run)}${job.cron ? ` · ${job.cron}` : ''}`],
      [job.last_error && `${t('failed')}: ${job.last_error}`, 'error'],
    ],
    { path: `jobs/${job.id}`, label: t('cancel') },
  )), t('noJobs'))
}

async function loadEvents() {
  const events = await api('events', { query: { user } })
  fill('#events', events.map((event) => item(
    event.title,
    [
      [formatTime(event.starts_at) + (event.ends_at ? ` – ${formatTime(event.ends_at)}` : '')],
      [[event.location, event.notes].filter(Boolean).join(' · ')],
    ],
    { path: `events/${event.id}`, label: t('remove') },
  )), t('noEvents'))
}

async function loadLists() {
  const month = $('#month').value
  const [todos, expenses] = await Promise.all([
    api('todos', { query: { user } }),
    api('expenses', { query: { user, month } }),
  ])
  if (month !== $('#month').value) return // another month was chosen meanwhile
  $('#month').value = expenses.start.slice(0, 7)
  fill('#todos', todos.map((todo) => item(todo.text, [], {
    path: `todos/${todo.id}/done`, method: 'POST', label: t('done'),
  })), t('noTodos'))
  $('#total').textContent = expenses.money
  $('#by-category').textContent = expenses.categories.map((c) => `${c.category} ${c.money}`).join(' · ')
  $('#categories').replaceChildren(...expenses.categories.map((c) => new Option(c.category)))
  fill('#expense-list', expenses.entries.map((e) => item(
    `${e.money} · ${e.category}`,
    [[[e.day, e.note].filter(Boolean).join(' · ')]],
    { path: `expenses/${e.id}`, label: t('remove') },
  )), t('noExpenses'))
}

$('#month').addEventListener('change', () => attempt(loadLists))

async function loadMemories() {
  const q = $('#memory-search').value.trim()
  const memories = await api('memories', { query: { user, q } })
  if (q !== $('#memory-search').value.trim()) return // a newer search is running
  fill('#memories', memories.map((memory) => item(
    memory.content,
    [[`${memory.kind === 'chat' ? `${t('archived')} · ` : ''}${formatTime(memory.created_at)}`]],
    { path: `memories/${memory.id}`, label: t('remove') },
  )), t('noMemories'))
}

let searchTimer
$('#memory-search').addEventListener('input', () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => attempt(loadMemories), 300)
})

/** Post a form, then clear it and reload the page. */
function onSubmit(selector, path, toBody) {
  $(selector).addEventListener('submit', (event) => {
    event.preventDefault()
    const form = event.target
    const button = form.querySelector('button')
    attempt(async () => {
      button.disabled = true
      try {
        await api(path, { method: 'POST', query: { user }, body: toBody(Object.fromEntries(new FormData(form))) })
        form.reset()
        form.dispatchEvent(new Event('change'))
        await pages[page()]()
      } finally {
        button.disabled = false
      }
    })
  })
}

onSubmit('#memory-form', 'memories', (form) => form)

onSubmit('#todo-form', 'todos', (form) => form)
onSubmit('#expense-form', 'expenses', (form) => ({ ...form, amount: Number(form.amount) }))

onSubmit('#event-form', 'events', (form) => ({
  ...form,
  end: form.end || null,
  remind_minutes_before: form.remind_minutes_before === '' ? null : Number(form.remind_minutes_before),
}))

onSubmit('#job-form', 'jobs', ({ kind, text, repeat, at, cron }) => {
  if (repeat === 'once') return { kind, text, at }
  if (repeat === 'cron') return { kind, text, cron }
  const [date, time] = at.split('T')
  const [hour, minute] = time.split(':').map(Number)
  const weekday = repeat === 'weekly' ? new Date(`${date}T00:00`).getDay() : '*'
  return { kind, text, cron: `${minute} ${hour} * * ${weekday}` }
})

$('#job-form').addEventListener('change', () => {
  const form = $('#job-form')
  const custom = form.repeat.value === 'cron'
  form.querySelector('.when-at').hidden = form.at.disabled = custom
  form.querySelector('.when-cron').hidden = custom === false
  form.cron.disabled = !custom
})

// --- channels -------------------------------------------------------------

async function loadChannels() {
  const [status] = await Promise.all([api('status'), loadPeople()])
  const wa = status.whatsapp
  const rows = {
    [t('model')]: `${status.provider} · ${status.model}`,
    Telegram: status.telegram,
    WhatsApp: wa.state,
    [t('access')]: t(status.access_list ? 'listed' : 'everyone'),
    [t('voice')]: status.voice ?? t('off'),
    [t('photos')]: status.photos ?? t('off'),
    [t('email')]: t(status.email ? 'on' : 'off'),
    [t('shell')]: t(status.shell ? 'on' : 'off'),
  }
  $('#status').replaceChildren(
    ...Object.entries(rows).flatMap(([name, value]) => [el('dt', { textContent: name }), el('dd', { textContent: value })]),
  )
  $('#whatsapp').hidden = wa.state === 'disabled'
  $('#wa-text').textContent =
    wa.state === 'connected' ? `${t('waConnected')} +${wa.me}. ${t('waSelf')}`
    : wa.state === 'qr' ? t('waQr')
    : wa.state === 'error' ? wa.error
    : t('waWaiting')
  $('#wa-qr').hidden = !wa.qr
  if (wa.qr) $('#wa-qr').src = wa.qr
  $('#wa-logout').hidden = wa.state !== 'connected'
  fill('#people', people.map((p) => item(personName(p), [
    [[p.id, p.timezone, p.admin && t('admin'), p.linked.length && `${t('linked')}: ${p.linked.join(', ')}`].filter(Boolean).join(' · ')],
    [!p.allowed && t('blocked'), 'error'],
  ])), '')
}

$('#wa-logout').addEventListener('click', () => {
  if (confirm(t('confirmUnlink'))) {
    attempt(async () => {
      await api('whatsapp/logout', { method: 'POST' })
      await loadChannels()
    })
  }
})

const personName = (p) => (p.id === ME ? t('me') : p.name || p.id)

async function loadPeople() {
  people = await api('users')
  setOptions('#user', people.map((p) => [personName(p), p.id]), user)
}

$('#user').addEventListener('change', (event) => {
  user = event.target.value
  session = null
  showPage()
})

// --- login and start --------------------------------------------------------

function translate() {
  document.documentElement.lang = language
  for (const node of document.querySelectorAll('[data-t]')) node.textContent = t(node.dataset.t)
  for (const node of document.querySelectorAll('[data-placeholder]')) node.placeholder = t(node.dataset.placeholder)
  for (const node of document.querySelectorAll('[data-label]')) node.setAttribute('aria-label', t(node.dataset.label))
  $('#language').textContent = language === 'bn' ? 'English' : 'বাংলা'
}

function showLogin() {
  token = null
  storage.set('token', null)
  $('#app').hidden = true
  $('#login').hidden = false
  $('#password').focus()
}

async function start() {
  const status = await api('status')
  ME = user = status.me
  for (const node of document.querySelectorAll('[data-agent-name]')) node.textContent = status.agent_name
  document.title = status.agent_name
  if (!storage.get('language')) language = status.language
  translate()
  await loadPeople()
  $('#login').hidden = true
  $('#app').hidden = false
  showPage()
}

$('#login').addEventListener('submit', async (event) => {
  event.preventDefault()
  const error = $('#login .error')
  error.textContent = ''
  try {
    token = (await api('login', { method: 'POST', body: { password: $('#password').value } })).token
    storage.set('token', token)
    $('#password').value = ''
    await start()
  } catch (err) {
    error.textContent = err.message
  }
})

$('#logout').addEventListener('click', async () => {
  await api('logout', { method: 'POST' }).catch(() => {})
  showLogin()
})

$('#language').addEventListener('click', () => {
  language = language === 'bn' ? 'en' : 'bn'
  storage.set('language', language)
  lastMessages = ''
  translate()
  attempt(loadPeople)
  showPage()
})

window.addEventListener('hashchange', showPage)

// Reminders arrive in the chat, and the WhatsApp QR code changes every few seconds.
setInterval(() => {
  if (token && !document.hidden && !$('#app').hidden && ['chat', 'channels'].includes(page())) {
    pages[page()]().catch(() => {})
  }
}, 5000)

translate()
if (token) {
  start().catch((err) => {
    showLogin()
    $('#login .error').textContent = err.message
  })
} else {
  showLogin()
}
