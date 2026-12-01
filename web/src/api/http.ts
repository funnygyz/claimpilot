import axios from 'axios'

/**
 * 统一出口：开发期由 Vite 代理到 Django（/api）与 FastAPI（/ai），
 * 生产期由 Nginx 按路径分流。前端不直连 AI 服务。
 *
 * CSRF：写请求（如「运行判定」）需要 csrftoken。cookie 由 /api/csrf/ 下发，
 * axios 读取后自动放进 X-CSRFToken 头（cookie 按主机生效，跨端口也带得上）。
 */
const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE ?? '',
  timeout: 20000,
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  withXSRFToken: true,
})

http.interceptors.response.use(
  (resp) => resp,
  (error) => {
    console.warn('[http]', error?.config?.url, error?.message)
    return Promise.reject(error)
  },
)

export default http
