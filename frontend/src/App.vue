<template>
  <el-container class="app-shell">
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
          爬虫任务
        </router-link>
      </nav>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const activeMenu = computed(() => (route.path.startsWith('/crawl') ? '/crawl' : '/products'))
</script>
