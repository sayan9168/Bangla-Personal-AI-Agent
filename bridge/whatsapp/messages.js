// Turns a raw Baileys message into what the agent needs. No network access.
import {
  areJidsSameUser,
  isLidUser,
  isPnUser,
  jidDecode,
  normalizeMessageContent,
} from 'baileys'

export function textOf(message) {
  const content = normalizeMessageContent(message)
  return (
    content?.conversation ||
    content?.extendedTextMessage?.text ||
    content?.imageMessage?.caption ||
    content?.videoMessage?.caption ||
    ''
  ).trim()
}

/**
 * @param msg Baileys WAMessage
 * @param me sock.user: { id, lid }
 * @param lidToPhoneJid async (lid) => phone jid or null
 * @returns {Promise<null | {jid, phone, text, isSelf, name}>} null = not for us
 */
export async function parseIncoming(msg, me, lidToPhoneJid) {
  const { remoteJid, remoteJidAlt, fromMe } = msg.key
  if (!isPnUser(remoteJid) && !isLidUser(remoteJid)) return null // groups, status, channels

  // The owner's own messages only count in the "Message yourself" chat.
  const isSelf = areJidsSameUser(remoteJid, me.id) || areJidsSameUser(remoteJid, me.lid)
  if (fromMe && !isSelf) return null

  const text = textOf(msg.message)
  if (!text) return null

  let phoneJid = isSelf ? me.id : remoteJid
  if (isLidUser(phoneJid)) {
    phoneJid = isPnUser(remoteJidAlt) ? remoteJidAlt : await lidToPhoneJid(remoteJid)
  }
  const phone = jidDecode(phoneJid)?.user
  if (!phone) return null

  return { jid: remoteJid, phone, text, isSelf, name: isSelf ? null : msg.pushName || null }
}

/** Remembers the last `limit` ids so a message is handled once. */
export class SeenIds {
  constructor(limit = 1000) {
    this.limit = limit
    this.ids = new Set()
  }

  /** Returns true the first time an id is seen. */
  add(id) {
    if (this.ids.has(id)) return false
    this.ids.add(id)
    if (this.ids.size > this.limit) this.ids.delete(this.ids.values().next().value)
    return true
  }
}
