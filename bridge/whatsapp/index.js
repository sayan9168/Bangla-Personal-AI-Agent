// WhatsApp Web <-> Python agent. See channels/whatsapp_bot.py for the other side.
import { randomUUID } from 'node:crypto'
import { mkdir, rm } from 'node:fs/promises'

import makeWASocket, {
  Browsers,
  DisconnectReason,
  downloadMediaMessage,
  makeCacheableSignalKeyStore,
  useMultiFileAuthState,
} from 'baileys'
import pino from 'pino'
import QRCode from 'qrcode'

import { SeenIds, parseIncoming } from './messages.js'
import { createApi } from './server.js'

const {
  BRIDGE_SECRET,
  BRIDGE_HOST = '127.0.0.1',
  BRIDGE_PORT = '3001',
  AGENT_URL = 'http://127.0.0.1:8000',
  SESSION_DIR = './session',
  LOG_LEVEL = 'warn',
} = process.env

if (!BRIDGE_SECRET) {
  console.error('BRIDGE_SECRET is required')
  process.exit(1)
}

const logger = pino({ level: LOG_LEVEL })
const log = (...args) => console.log('[whatsapp]', ...args)
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

let sock = null
let state = { state: 'starting', qr: null, me: null }
let failures = 0
const seen = new SeenIds()
const MAX_MEDIA = 10 * 1024 * 1024
const waiting = new Map() // messages with media, while the agent answers them

async function connect() {
  await mkdir(SESSION_DIR, { recursive: true, mode: 0o700 })
  const { state: auth, saveCreds } = await useMultiFileAuthState(SESSION_DIR)
  sock = makeWASocket({
    auth: { creds: auth.creds, keys: makeCacheableSignalKeyStore(auth.keys, logger) },
    logger,
    browser: Browsers.ubuntu('Chrome'),
    markOnlineOnConnect: false, // keep notifications on the owner's phone
    syncFullHistory: false,
  })
  sock.ev.on('creds.update', saveCreds)
  sock.ev.on('connection.update', (update) =>
    onConnection(update).catch((err) => log('connection handler failed:', err.message)),
  )
  // 'notify' = live messages; 'append' = history and our own replies.
  sock.ev.on('messages.upsert', ({ messages, type }) => {
    if (type !== 'notify') return
    for (const msg of messages) {
      onMessage(msg).catch((err) => log('could not handle a message:', err.message))
    }
  })
}

async function onConnection({ connection, lastDisconnect, qr }) {
  if (qr) {
    state = { state: 'qr', qr: await QRCode.toDataURL(qr, { margin: 1, width: 300 }), me: null }
    log('scan the QR code in the dashboard, or here:')
    console.log(await QRCode.toString(qr, { type: 'terminal', small: true }))
  }
  if (connection === 'open') {
    failures = 0
    state = { state: 'connected', qr: null, me: sock.user.id.split(/[:@]/)[0] }
    log('connected')
  }
  if (connection === 'close') {
    const code = lastDisconnect?.error?.output?.statusCode
    state = { state: 'reconnecting', qr: null, me: null, error: lastDisconnect?.error?.message }
    if (code === DisconnectReason.loggedOut) {
      log('logged out, a new QR code is needed')
      await rm(SESSION_DIR, { recursive: true, force: true })
    } else if (code !== DisconnectReason.restartRequired) {
      failures += 1
      const delay = Math.min(2 ** failures, 60)
      log(`disconnected (${code ?? 'unknown'}), reconnecting in ${delay}s`)
      await sleep(delay * 1000)
    }
    await connectOrExit()
  }
}

async function connectOrExit() {
  try {
    await connect()
  } catch (err) {
    log('cannot start:', err.message)
    process.exit(1) // the supervisor starts us again
  }
}

async function onMessage(msg) {
  const incoming = await parseIncoming(msg, sock.user, (lid) =>
    sock.signalRepository.lidMapping.getPNForLID(lid),
  )
  if (!incoming || !seen.add(msg.key.id)) return

  const { jid, phone, text, isSelf, name, attachment } = incoming
  const id = randomUUID()
  if (attachment) waiting.set(id, msg)
  try {
    const answer = await askAgent({
      phone, text, is_self: isSelf, name, attachment: attachment && { id, ...attachment },
    })
    if (answer) await sock.sendMessage(jid, { text: answer })
  } finally {
    waiting.delete(id)
  }
}

/** Called by the agent, and only for people who may use it. */
async function download(id) {
  const msg = waiting.get(id)
  if (!msg) return null
  const stream = await downloadMediaMessage(msg, 'stream', {}, {
    logger,
    reuploadRequest: sock.updateMediaMessage,
  })
  const chunks = []
  let size = 0
  for await (const chunk of stream) {
    size += chunk.length
    if (size > MAX_MEDIA) throw Object.assign(new Error('media too large'), { status: 413 })
    chunks.push(chunk)
  }
  return Buffer.concat(chunks)
}

async function askAgent(body) {
  for (let attempt = 1; ; attempt++) {
    try {
      const res = await fetch(`${AGENT_URL}/bridge/whatsapp/incoming`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Bridge-Secret': BRIDGE_SECRET },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(280_000),
      })
      if (!res.ok) throw new Error(`agent answered ${res.status}`)
      return (await res.json()).reply
    } catch (err) {
      // Only retry when the agent was not reached, so nothing runs twice.
      if (err.cause?.code !== 'ECONNREFUSED' || attempt >= 5) throw err
      await sleep(3000)
    }
  }
}

const api = createApi(BRIDGE_SECRET, {
  status: () => state,
  async send(phone, text) {
    if (state.state !== 'connected') throw new Error('WhatsApp is not connected')
    await sock.sendMessage(`${phone}@s.whatsapp.net`, { text })
  },
  media: download,
  async logout() {
    if (state.state !== 'connected') throw new Error('WhatsApp is not connected')
    await sock.logout() // closes the connection; onConnection then shows a new QR
  },
})
api.listen(Number(BRIDGE_PORT), BRIDGE_HOST, () => log(`bridge on ${BRIDGE_HOST}:${BRIDGE_PORT}`))

for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => process.exit(0))

connectOrExit()
