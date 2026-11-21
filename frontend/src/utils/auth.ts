// Token 持久化与简单编解码（前端存储层）
// 注：生产环境建议结合后端 httpOnly Cookie，这里 localStorage token 作为可恢复登录态的兜底。

const TOKEN_KEY = 'aoneng_token'
const EXPIRE_KEY = 'aoneng_token_expire'

/** 简单 base64 编码，避免明文展示（非真正加密，仅防肉眼） */
function encode(raw: string): string {
  try {
    return btoa(unescape(encodeURIComponent(raw)))
  } catch {
    return raw
  }
}
function decode(encoded: string): string {
  try {
    return decodeURIComponent(escape(atob(encoded)))
  } catch {
    return encoded
  }
}

export function getToken(): string {
  const raw = localStorage.getItem(TOKEN_KEY)
  return raw ? decode(raw) : ''
}

export function setToken(token: string, expireHours = 24): void {
  localStorage.setItem(TOKEN_KEY, encode(token))
  const expire = Date.now() + expireHours * 3600 * 1000
  localStorage.setItem(EXPIRE_KEY, String(expire))
}

export function removeToken(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(EXPIRE_KEY)
}

/** token 是否存在且未过期 */
export function isTokenValid(): boolean {
  const token = getToken()
  if (!token) return false
  const expire = Number(localStorage.getItem(EXPIRE_KEY) || 0)
  if (!expire) return true
  return Date.now() < expire
}

/**
 * 彻底清理所有登录态：token（aoneng_token）+ pinia 持久化的用户信息（aoneng_user）。
 * 401 / 登出时必须同步清理两套存储，否则 persist 会恢复残留 token，
 * 而 getToken() 读到空 → 请求不带鉴权头 → 反复 401 死循环。
 */
export function clearAuthStorage(): void {
  removeToken()
  localStorage.removeItem('aoneng_user')
}
