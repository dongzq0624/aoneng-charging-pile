import axios, { type AxiosInstance, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import { getToken, clearAuthStorage } from '@/utils/auth'

// 401 跳转防抖：并发多个请求同时 401 时，只清理 + 跳转一次，避免反复弹框/跳转
let isRedirectingToLogin = false

const service: AxiosInstance = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' }
})

// 请求拦截：统一携带 token
service.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = getToken()
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截：统一错误处理
service.interceptors.response.use(
  (response) => {
    // 文件流（blob / arraybuffer）直接透传完整 response，让调用方自己处理 headers 和 data
    const ct = response.headers?.['content-type'] || ''
    if (response.config.responseType === 'blob'
        || response.config.responseType === 'arraybuffer'
        || ct.includes('pdf') || ct.includes('octet-stream')) {
      return response
    }
    const res = response.data
    // 约定后端返回 { code, data, message }，code === 0 / 200 视为成功
    if (res && typeof res === 'object' && 'code' in res) {
      if (res.code === 0 || res.code === 200) return res.data
      ElMessage.error(res.message || '请求失败')
      return Promise.reject(new Error(res.message || 'Error'))
    }
    return res
  },
  (error) => {
    const status = error?.response?.status
    if (status === 401) {
      if (!isRedirectingToLogin) {
        isRedirectingToLogin = true
        // 彻底清理 token + pinia 持久化用户信息，避免刷新后残留导致死循环 401
        clearAuthStorage()
        ElMessage.error('登录已过期，请重新登录')
        window.location.href = '/login'
      }
    } else {
      ElMessage.error(error?.response?.data?.message || error.message || '网络异常')
    }
    return Promise.reject(error)
  }
)

export default service
