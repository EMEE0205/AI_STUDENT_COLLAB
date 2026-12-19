export async function emailId(email) {
  const cryptoApi = globalThis.crypto
  if (!cryptoApi?.subtle?.digest || typeof TextEncoder === 'undefined') {
    throw new Error('Secure Web Crypto is unavailable. Use localhost or HTTPS for e-mail demo login.')
  }

  const normalizedEmail = email.trim().toLowerCase()
  const input = new TextEncoder().encode(normalizedEmail)
  const digest = new Uint8Array(await cryptoApi.subtle.digest('SHA-256', input))
  const bytes = digest.slice(0, 16)

  bytes[6] = (bytes[6] & 0x0f) | 0x80
  bytes[8] = (bytes[8] & 0x3f) | 0x80

  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}
