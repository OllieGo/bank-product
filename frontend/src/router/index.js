import { createRouter, createWebHistory } from 'vue-router'

import { loadAuth } from '../auth'
import ProductList from '../views/ProductList.vue'
import ProductDetail from '../views/ProductDetail.vue'
import ScheduledJobs from '../views/ScheduledJobs.vue'
import Login from '../views/Login.vue'

const routes = [
  { path: '/', redirect: '/products' },
  { path: '/login', name: 'login', component: Login },
  { path: '/products', name: 'products', component: ProductList },
  { path: '/products/:code', name: 'product-detail', component: ProductDetail, props: true },
  { path: '/crawl', name: 'crawl', component: ScheduledJobs },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 未登录统一跳登录页；已登录访问登录页直接回产品列表
router.beforeEach(async (to) => {
  const state = await loadAuth()
  if (!state.auth_enabled) return true
  if (!state.authenticated && to.name !== 'login') {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (state.authenticated && to.name === 'login') {
    return { name: 'products' }
  }
  return true
})

export default router
