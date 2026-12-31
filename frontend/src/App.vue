<template>
  <router-view v-if="isLoginPage" />

  <el-container v-else class="app-shell">
    <el-header class="app-header">
      <div class="brand">
        <span class="brand-title">银行理财产品查询</span>
        <span class="brand-sub">个人研究工具 · 数据来自公开披露</span>
      </div>
      <nav class="nav">
        <router-link
          to="/products"
          class="nav-tab"
          :class="{ 'is-active': activeMenu === '/products' }"
        >
          产品列表
        </router-link>
        <router-link to="/crawl" class="nav-tab" :class="{ 'is-active': activeMenu === '/crawl' }">
          定时任务
        </router-link>
      </nav>
      <div class="nav-user" v-if="auth.auth_enabled">
        <span class="nav-user-name">{{ auth.display_name || auth.username }}</span>
        <el-button link type="primary" @click="handleLogout">退出登录</el-button>
      </div>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { logout } from './api/auth'
import { auth, resetAuth } from './auth'

const route = useRoute()
const router = useRouter()
const activeMenu = computed(() => {
  if (route.path.startsWith('/crawl')) return '/crawl'
  return '/products'
})
const isLoginPage = computed(() => route.name === 'login')

async function handleLogout() {
  try {
    await logout()
  } finally {
    resetAuth()
    ElMessage.success('已退出登录')
    await router.replace('/login')
  }
}
</script>

<style scoped>
.nav-user {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-shrink: 0;
  font-size: var(--font-sm);
  color: var(--text-2);
}

.nav-user-name {
  color: var(--text-2);
}
</style>
