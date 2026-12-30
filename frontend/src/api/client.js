import axios from 'axios'
import { ElMessage } from 'element-plus'

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000,
  withCredentials: true,
})

// 不弹提示、不跳转的接口：登录/注册（由页面自行提示）、当前用户（由路由守卫处理）
const SILENT_401 = ['/auth/login', '/auth/register', '/auth/me']

client.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const status = error.response?.status
    const url = error.config?.url || ''
    const silent = SILENT_401.some((path) => url.includes(path))

    if (status === 401 && !silent) {
      ElMessage.warning('登录已过期，请重新登录')
      const redirect = encodeURIComponent(window.location.pathname + window.location.search)
      if (!window.location.pathname.startsWith('/login')) {
        window.location.replace(`/login?redirect=${redirect}`)
      }
      return Promise.reject(error)
    }

    if (!silent) {
      const payload = error.response?.data
      ElMessage.error(payload?.message || error.message || '请求失败')
    }
    return Promise.reject(error)
  },
)

export default client
