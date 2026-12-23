import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'

import { SeenIds, parseIncoming } from '../messages.js'
import { createApi } from '../server.js'

const me = { id: '919800000000:7@s.whatsapp.net', lid: '555000:7@lid' }
const noLid = async () => null
const message = (key, text = 'hi') => ({ key: { id: '1', ...key }, message: { conversation: text }, pushName: 'Rina' })

test('a direct message from a contact', async () => {
  const got = await parseIncoming(message({ remoteJid: '919811111111@s.whatsapp.net' }), me, noLid)
  assert.deepEqual(got, {
    jid: '919811111111@s.whatsapp.net', phone: '919811111111', text: 'hi', isSelf: false, name: 'Rina', attachment: null,
  })
})

test('a contact addressed by LID resolves to the phone number', async () => {
  const alt = message({ remoteJid: '777@lid', remoteJidAlt: '919811111111@s.whatsapp.net' })
  assert.equal((await parseIncoming(alt, me, noLid)).phone, '919811111111')
  const mapped = await parseIncoming(message({ remoteJid: '777@lid' }), me, async () => '919822222222:0@s.whatsapp.net')
  assert.equal(mapped.phone, '919822222222')
  assert.equal(await parseIncoming(message({ remoteJid: '777@lid' }), me, noLid), null)
})

test('the self chat works through both addresses', async () => {
  for (const remoteJid of ['919800000000@s.whatsapp.net', '555000@lid']) {
    const got = await parseIncoming(message({ remoteJid, fromMe: true }), me, noLid)
    assert.equal(got.isSelf, true)
    assert.equal(got.phone, '919800000000')
  }
})

test('messages that are not for the agent are ignored', async () => {
  const ignored = [
    message({ remoteJid: '919811111111@s.whatsapp.net', fromMe: true }), // owner to a friend
    message({ remoteJid: '1203630@g.us', participant: '919811111111@s.whatsapp.net' }),
    message({ remoteJid: 'status@broadcast' }),
    { key: { id: '1', remoteJid: '919811111111@s.whatsapp.net' }, message: { stickerMessage: {} } },
  ]
  for (const msg of ignored) assert.equal(await parseIncoming(msg, me, noLid), null)
})

test('disappearing and quoted texts are read', async () => {
  const msg = message({ remoteJid: '919811111111@s.whatsapp.net' })
  msg.message = { ephemeralMessage: { message: { extendedTextMessage: { text: 'কেমন আছো' } } } }
  assert.equal((await parseIncoming(msg, me, noLid)).text, 'কেমন আছো')
})

test('voice, photo and document messages carry their attachment', async () => {
  const parse = async (content) => {
    const msg = message({ remoteJid: '919811111111@s.whatsapp.net' })
    return parseIncoming({ ...msg, message: content }, me, noLid)
  }
  const voice = await parse({ audioMessage: { mimetype: 'audio/ogg; codecs=opus', fileLength: 1200, ptt: true } })
  assert.equal(voice.text, '')
  assert.deepEqual(voice.attachment, { mime: 'audio/ogg; codecs=opus', name: 'voice.ogg', size: 1200 })
  const document = await parse({
    documentWithCaptionMessage: {
      message: { documentMessage: { mimetype: 'application/pdf', fileName: 'বিল.pdf', fileLength: '9', caption: 'দেখো' } },
    },
  })
  assert.equal(document.text, 'দেখো')
  assert.deepEqual(document.attachment, { mime: 'application/pdf', name: 'বিল.pdf', size: 9 })
})

test('SeenIds drops repeats and stays bounded', () => {
  const seen = new SeenIds(2)
  assert.deepEqual(['a', 'a', 'b', 'c', 'a'].map((id) => seen.add(id)), [true, false, true, true, true])
})

let api, url
const sent = []
before(async () => {
  api = createApi('s3cret', {
    status: () => ({ state: 'connected' }),
    send: async (to, text) => sent.push([to, text]),
    media: async (id) => (id === 'm1' ? Buffer.from([1, 2, 3]) : null),
    logout: async () => { throw new Error('WhatsApp is not connected') },
  })
  await new Promise((resolve) => api.listen(0, '127.0.0.1', resolve))
  url = `http://127.0.0.1:${api.address().port}`
})
after(() => api.close())

const call = (path, { secret = 's3cret', ...init } = {}) =>
  fetch(url + path, { ...init, headers: { 'X-Bridge-Secret': secret } })

test('the API checks the secret and its input', async () => {
  assert.equal((await call('/status', { secret: 'wrong' })).status, 401)
  assert.deepEqual(await (await call('/status')).json(), { state: 'connected' })
  const send = (body) => call('/send', { method: 'POST', body })
  assert.equal((await send('{')).status, 400)
  assert.equal((await send(JSON.stringify({ to: 'x@g.us', text: 'hi' }))).status, 400)
  assert.equal((await send(JSON.stringify({ to: '919811111111', text: 'হাই' }))).status, 200)
  assert.deepEqual(sent, [['919811111111', 'হাই']])
  assert.equal((await call('/logout', { method: 'POST' })).status, 500)
})

test('media is served by id and needs the secret', async () => {
  const get = (id, secret) => fetch(`${url}/media/${id}`, { headers: { 'X-Bridge-Secret': secret } })
  assert.deepEqual([...new Uint8Array(await (await get('m1', 's3cret')).arrayBuffer())], [1, 2, 3])
  assert.equal((await get('m2', 's3cret')).status, 404)
  assert.equal((await get('m1', 'wrong')).status, 401)
})
