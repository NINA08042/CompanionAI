export const RTC_MESSAGE_TYPE = {
  subtitle: 'subv',
  control: 'ctrl',
} as const

export const RTC_AGENT_COMMAND = {
  interrupt: 'interrupt',
  externalTextToSpeech: 'ExternalTextToSpeech',
} as const

export function stringToTlv(value: string, type: string) {
  const typeBuffer = new Uint8Array(4)
  for (let index = 0; index < 4; index += 1) {
    typeBuffer[index] = type.charCodeAt(index) || 0
  }

  const encoded = new TextEncoder().encode(value)
  const payload = new Uint8Array(8 + encoded.length)
  payload.set(typeBuffer, 0)
  payload[4] = (encoded.length >> 24) & 0xff
  payload[5] = (encoded.length >> 16) & 0xff
  payload[6] = (encoded.length >> 8) & 0xff
  payload[7] = encoded.length & 0xff
  payload.set(encoded, 8)
  return payload.buffer
}

export function tlvToString(buffer: ArrayBufferLike) {
  const view = new Uint8Array(buffer)
  let type = ''
  for (let index = 0; index < 4; index += 1) {
    type += String.fromCharCode(view[index] || 0)
  }
  const length = (view[4] << 24) | (view[5] << 16) | (view[6] << 8) | view[7]
  const value = new TextDecoder().decode(view.slice(8, 8 + length))
  return { type, value }
}
