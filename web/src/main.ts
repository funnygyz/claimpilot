import { createPinia } from 'pinia'
import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'

import 'element-plus/dist/index.css'
import App from './App.vue'
import http from './api/http'
import router from './router'

createApp(App)
  .use(createPinia())
  .use(router)
  .use(ElementPlus, { locale: zhCn })
  .mount('#app')

// 启动时先领一张 CSRF cookie，后续写请求由 axios 自动带上 X-CSRFToken
http.get('/api/csrf/').catch(() => {
  /* 后端未起时静默失败，页面自己的错误提示会覆盖 */
})
