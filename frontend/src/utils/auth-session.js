export const LEGACY_TOKEN_STORAGE_KEY = 'streamflex-token'
export const USER_TOKEN_STORAGE_KEY = 'streamflex-user-token'
export const ADMIN_TOKEN_STORAGE_KEY = 'streamflex-admin-token'
export const VIEWER_STORAGE_KEY = 'streamflex-viewer-id'

export function resolveAuthAudience(pathname = '') {
  const targetPath = pathname || (typeof window !== 'undefined' ? window.location.pathname : '')
  return /^\/flex\/admin(?:\/|$)/i.test(targetPath) ? 'admin' : 'user'
}

export function tokenStorageKeyForAudience(audience = 'user') {
  return audience === 'admin' ? ADMIN_TOKEN_STORAGE_KEY : USER_TOKEN_STORAGE_KEY
}

// A tab may still be able to read storage after a quota error prevents writes.
const volatileValues = new Map()

export function readSessionValue(key) {
  if (volatileValues.has(key)) return volatileValues.get(key)
  try {
    return localStorage.getItem(key) || ''
  } catch {
    return ''
  }
}

export function writeSessionValue(key, value) {
  try {
    if (value) localStorage.setItem(key, value)
    else localStorage.removeItem(key)
    volatileValues.delete(key)
  } catch {
    volatileValues.set(key, value)
  }
}

export function readToken(audience = 'user') {
  return readSessionValue(tokenStorageKeyForAudience(audience))
}

export function writeToken(audience = 'user', token = '') {
  writeSessionValue(tokenStorageKeyForAudience(audience), token)
  clearLegacyToken()
}

export function clearToken(audience = 'user') {
  writeSessionValue(tokenStorageKeyForAudience(audience), '')
}

export function clearLegacyToken() {
  writeSessionValue(LEGACY_TOKEN_STORAGE_KEY, '')
}

export function loginRedirect(raw, audience = 'user') {
  const fallback = audience === 'admin' ? '/Flex/admin' : '/Flex'
  if (typeof raw !== 'string' || !/^\/flex(?:[/?#]|$)/i.test(raw)) return fallback
  const path = raw.split(/[?#]/, 1)[0]
  if (path.includes('\\') || /(?:^|\/)(?:\.|%2e){1,2}(?:\/|$)/i.test(path)) {
    return fallback
  }
  const admin = resolveAuthAudience(path) === 'admin'
  if (admin !== (audience === 'admin') || /^\/flex\/(?:admin\/login|login|register)(?:\/|$)/i.test(path)) {
    return fallback
  }
  return raw
}
