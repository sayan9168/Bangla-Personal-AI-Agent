// Small HTTP API for the Python agent.
import { createHash, timingSafeEqual } from 'node:crypto'
import { createServer } from 'node:http'

const MAX_BODY = 256 * 1024

const digest = (value) => createHash('sha256').update(String(value)).digest()

async function readJson(req) {
  let body = ''
  for await (const chunk of req) {
    body += chunk
    if (body.length > MAX_BODY) throw Object.assign(new Error('body too large'), { status: 413 })
  }
  try {
    return JSON.parse(body)
  } catch {
    throw Object.assign(new Error('invalid JSON'), { status: 400 })
  }
}

/** `whatsapp` provides status(), send(phone, text), media(id) => Buffer or null, and logout(). */
export function createApi(secret, whatsapp) {
  return createServer(async (req, res) => {
    const reply = (status, body) => {
      res.writeHead(status, { 'Content-Type': 'application/json' })
      res.end(JSON.stringify(body))
    }
    try {
      if (!timingSafeEqual(digest(req.headers['x-bridge-secret'] ?? ''), digest(secret))) {
        return reply(401, { error: 'bad bridge secret' })
      }
      const route = `${req.method} ${req.url}`
      if (route === 'GET /status') return reply(200, whatsapp.status())
      if (route === 'POST /send') {
        const { to, text } = await readJson(req)
        if (!/^\d{5,20}$/.test(to ?? '') || typeof text !== 'string' || !text) {
          return reply(400, { error: 'to (digits) and text are required' })
        }
        await whatsapp.send(to, text)
        return reply(200, { ok: true })
      }
      if (route.startsWith('GET /media/')) {
        const data = await whatsapp.media(req.url.slice('/media/'.length))
        if (!data) return reply(404, { error: 'no such media' })
        res.writeHead(200, { 'Content-Type': 'application/octet-stream' })
        return res.end(data)
      }
      if (route === 'POST /logout') {
        await whatsapp.logout()
        return reply(200, { ok: true })
      }
      reply(404, { error: 'not found' })
    } catch (err) {
      reply(err.status ?? 500, { error: err.message })
    }
  })
}
