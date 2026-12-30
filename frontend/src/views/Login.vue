<template>
  <div class="login-page">
    <section class="login-card">
      <header class="login-head">
        <div class="login-title">银行理财产品查询</div>
        <div class="login-sub">个人研究工具 · 数据来自公开披露</div>
      </header>

      <div class="login-tabs">
        <button
          type="button"
          class="login-tab"
          :class="{ 'is-active': mode === 'login' }"
          @click="switchMode('login')"
        >
          登录
        </button>
        <button
          type="button"
          class="login-tab"
          :class="{ 'is-active': mode === 'register' }"
          @click="switchMode('register')"
        >
          注册
        </button>
      </div>

      <el-form :model="form" label-position="top" @submit.prevent="handleSubmit">
        <el-form-item label="用户名">
          <el-input
            v-model="form.username"
            autocomplete="username"
            :placeholder="mode === 'login' ? '请输入用户名' : '3-32 位字母、数字或 _ . -'"
            :disabled="loading"
          />
        </el-form-item>
        <el-form-item v-if="mode === 'register'" label="展示名（可选）">
          <el-input
            v-model="form.displayName"
            maxlength="32"
            placeholder="导航栏显示的名称，留空则用用户名"
            :disabled="loading"
          />
        </el-form-item>
        <el-form-item label="密码">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
            :placeholder="mode === 'login' ? '请输入密码' : '至少 6 位'"
            :disabled="loading"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>
        <el-form-item v-if="mode === 'register'" label="确认密码">
          <el-input
            v-model="form.confirmPassword"
            type="password"
            show-password
            autocomplete="new-password"
            placeholder="再次输入密码"
            :disabled="loading"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>
        <el-button type="primary" class="login-submit" :loading="loading" @click="handleSubmit">
          {{ mode === 'login' ? '登录' : '注册' }}
        </el-button>
      </el-form>

      <p class="login-tip">
        仅限内网研究使用。数据来自中国理财网公开披露页面，业绩比较基准不是预期收益率，不构成投资建议。
      </p>
    </section>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { login, register } from '../api/auth'
import { loadAuth, resetAuth } from '../auth'

const route = useRoute()
const router = useRouter()

const mode = ref('login')
const loading = ref(false)
const form = reactive({ username: '', password: '', confirmPassword: '', displayName: '' })

function switchMode(next) {
  if (loading.value || mode.value === next) return
  mode.value = next
  form.password = ''
  form.confirmPassword = ''
}

function errorMessage(error, fallback) {
  return error.response?.data?.message || fallback
}

async function doLogin() {
  await login({ username: form.username, password: form.password })
  resetAuth()
  await loadAuth(true)
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/products'
  await router.replace(redirect)
}

async function doRegister() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  if (form.password.length < 6) {
    ElMessage.warning('密码至少 6 位')
    return
  }
  if (form.password !== form.confirmPassword) {
    ElMessage.warning('两次输入的密码不一致')
    return
  }
  const data = await register({
    username: form.username,
    password: form.password,
    display_name: form.displayName || undefined,
  })
  ElMessage.success(data.message || '注册成功，请登录')
  mode.value = 'login'
  form.password = ''
  form.confirmPassword = ''
}

async function handleSubmit() {
  if (loading.value) return
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    if (mode.value === 'login') {
      await doLogin()
    } else {
      await doRegister()
    }
  } catch (error) {
    const fallback = mode.value === 'login' ? '登录失败，请重试' : '注册失败，请重试'
    ElMessage.error(errorMessage(error, fallback))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: var(--space-6);
  background: var(--bg);
}

.login-card {
  width: 100%;
  max-width: 380px;
  padding: var(--space-8);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-1);
}

.login-head {
  margin-bottom: var(--space-4);
  text-align: center;
}

.login-title {
  font-size: var(--font-xl);
  font-weight: 600;
  color: var(--text-1);
}

.login-sub {
  margin-top: var(--space-1);
  font-size: var(--font-xs);
  color: var(--text-3);
}

.login-tabs {
  display: flex;
  gap: var(--space-4);
  margin-bottom: var(--space-4);
  border-bottom: 1px solid var(--border-light);
}

.login-tab {
  padding: var(--space-2) 2px;
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  font-size: var(--font-base);
  color: var(--text-3);
  cursor: pointer;
}

.login-tab.is-active {
  color: var(--text-1);
  font-weight: 600;
  border-bottom-color: var(--brand);
}

.login-submit {
  width: 100%;
  margin-top: var(--space-2);
}

.login-tip {
  margin: var(--space-4) 0 0;
  font-size: var(--font-xs);
  line-height: 1.6;
  color: var(--text-3);
}
</style>
