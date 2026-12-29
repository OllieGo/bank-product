import { createRouter, createWebHistory } from 'vue-router'

import ProductList from '../views/ProductList.vue'
import ProductDetail from '../views/ProductDetail.vue'
import CrawlTasks from '../views/CrawlTasks.vue'

const routes = [
  { path: '/', redirect: '/products' },
  { path: '/products', name: 'products', component: ProductList },
  { path: '/products/:code', name: 'product-detail', component: ProductDetail, props: true },
  { path: '/crawl', name: 'crawl', component: CrawlTasks },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})