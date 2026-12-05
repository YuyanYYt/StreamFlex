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

export function readToken(audience = 'user') {
  if (typeof localStorage === 'undefined') {
    return ''
  }

  return localStorage.getItem(tokenStorageKeyForAudience(audience)) || ''
}

export function writeToken(audience = 'user', token = '') {
  if (typeof localStorage === 'undefined') {
    return
  }

  localStorage.setItem(tokenStorageKeyForAudience(audience), token)
  localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY)
}

export function clearToken(audience = 'user') {
  if (typeof localStorage === 'undefined') {
    return
  }

  localStorage.removeItem(tokenStorageKeyForAudience(audience))
}

export function clearLegacyToken() {
  if (typeof localStorage === 'undefined') {
    return
  }

  localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY)
}
