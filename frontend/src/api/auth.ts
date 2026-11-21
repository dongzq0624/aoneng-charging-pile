import request from './request'

export interface LoginParams {
  username: string
  password: string
}

export interface UserInfo {
  id: number
  username: string
  name: string
  avatar: string
  role: 'admin' | 'operator' | 'agent'
  permissions: string[]
}

export interface LoginResult {
  token: string
  user: UserInfo
}

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

/** 登录：走 API 层；无后端时由 mock 模拟，预留真实接口对接点 */
export function login(params: LoginParams): Promise<LoginResult> {
  if (USE_MOCK) {
    return mockLogin(params)
  }
  // 真实后端接口对接点
  return request.post('/auth/login', params)
}

/** 获取当前用户信息（用于刷新后恢复登录态 / 权限） */
export function fetchUserInfo(): Promise<UserInfo> {
  if (USE_MOCK) {
    return Promise.resolve(mockUser())
  }
  return request.get('/auth/me')
}

/** 退出登录 */
export function logout(): Promise<void> {
  if (USE_MOCK) {
    return Promise.resolve()
  }
  return request.post('/auth/logout')
}

// ===== Mock 实现（开发期无后端时使用）=====
function mockUser(): UserInfo {
  return {
    id: 1,
    username: 'admin',
    name: '系统管理员',
    avatar: '',
    role: 'admin',
    permissions: ['*']
  }
}

function mockLogin(params: LoginParams): Promise<LoginResult> {
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      if (!params.username || !params.password) {
        reject(new Error('请输入账号和密码'))
        return
      }
      // 演示账号：admin / 123456；其他账号密码也放行（mock 模式）
      const token = 'mock_' + btoa(params.username + ':' + Date.now())
      resolve({ token, user: mockUser() })
    }, 600)
  })
}
