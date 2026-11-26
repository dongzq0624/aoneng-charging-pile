import request from './request'

export interface LoginParams {
  username: string
  password: string
}

export interface UserInfo {
  id: number
  username: string
  name: string
  avatar?: string
  role: 'admin' | 'operator' | 'agent' | string
  permissions: string[]
}

export interface LoginResult {
  token: string
  user: UserInfo
}

/** 登录：只走真实后端 API，禁止任何 mock */
export function login(params: LoginParams): Promise<LoginResult> {
  return request.post('/auth/login', params)
}

/** 获取当前用户信息（用于刷新后恢复登录态 / 权限） */
export function fetchUserInfo(): Promise<UserInfo> {
  return request.get('/auth/me')
}

/** 退出登录 */
export function logout(): Promise<void> {
  return request.post('/auth/logout')
}
