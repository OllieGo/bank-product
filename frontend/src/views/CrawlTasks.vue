<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head-main">
        <h1 class="page-title">爬虫任务</h1>
        <span class="cell-tip">任务串行执行；单请求限速 0.5 请求/秒，命中访问限制立即停止</span>
      </div>
      <el-button type="primary" @click="drawerVisible = true">新建任务</el-button>
    </div>

    <section class="panel">
      <div class="toolbar">
        <div class="toolbar-left">
          <span class="toolbar-title">任务列表</span>
          <span class="cell-tip">共 {{ total }} 条</span>
        </div>
        <div class="toolbar-right">
          <span class="cell-tip">存在进行中任务时每 3 秒自动刷新</span>
          <el-button @click="loadTasks">刷新</el-button>
        </div>
      </div>

      <el-table :data="tasks" v-loading="loading" stripe empty-text="暂无任务">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="task_type" label="类型" width="130" />
        <el-table-column label="发行机构" min-width="200">
          <template #default="{ row }"><DataCell :value="row.issuer" /></template>
        </el-table-column>
        <el-table-column label="状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="开始时间" width="170">
          <template #default="{ row }"><DataCell :value="row.started_at" /></template>
        </el-table-column>
        <el-table-column label="结束时间" width="170">
          <template #default="{ row }"><DataCell :value="row.finished_at" /></template>
        </el-table-column>
        <el-table-column prop="total_count" label="总数" width="80" align="right" />
        <el-table-column prop="success_count" label="成功" width="80" align="right" />
        <el-table-column prop="fail_count" label="失败" width="80" align="right" />
        <el-table-column label="错误信息" min-width="260">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_msg" placement="top" :show-after="120">
              <template #content>
                <div class="error-text error-tooltip">{{ row.error_msg }}</div>
              </template>
              <span class="error-preview">{{ errorPreview(row.error_msg) }}</span>
            </el-tooltip>
            <span v-else>-</span>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="total"
          :page-size="pagination.page_size"
          v-model:current-page="pagination.page"
          @current-change="loadTasks"
        />
      </div>
    </section>

    <el-drawer v-model="drawerVisible" title="新建抓取任务" size="480px" :close-on-click-modal="false">
      <el-form :model="form" label-position="top" class="drawer-form" @submit.prevent>
        <el-form-item label="发行机构">
          <el-select
            v-model="form.issuer"
            filterable
            allow-create
            default-first-option
            :placeholder="form.task_type === 'SWEEP' ? 'SWEEP 模式无需填写' : '如：浙银理财有限责任公司'"
          >
            <el-option
              v-for="item in options.issuers"
              :key="item.value"
              :label="item.value"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="任务类型">
          <el-select v-model="form.task_type">
            <el-option label="FULL 列表+详情全量" value="FULL" />
            <el-option label="INCREMENT 增量（跳过近期已抓取）" value="INCREMENT" />
            <el-option label="LIST_DETAIL 仅列表页" value="LIST_DETAIL" />
            <el-option label="SWEEP 多机构轮询（issuer 表驱动）" value="SWEEP" />
          </el-select>
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="form.risk_level" clearable placeholder="不限">
            <el-option
              v-for="item in options.risk_levels"
              :key="item.value"
              :label="item.value"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="投资性质">
          <el-select v-model="form.investment_type" clearable placeholder="不限">
            <el-option
              v-for="item in options.investment_types"
              :key="item.value"
              :label="item.value"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="页数上限">
          <el-input-number
            v-model="form.max_pages"
            :min="1"
            :max="200"
            controls-position="right"
          />
        </el-form-item>
        <el-form-item label="产品数上限">
          <el-input-number
            v-model="form.max_products"
            :min="1"
            :max="2000"
            controls-position="right"
          />
        </el-form-item>
        <el-form-item label="机构数上限" v-if="form.task_type === 'SWEEP'">
          <el-input-number
            v-model="form.max_issuers"
            :min="1"
            :max="200"
            controls-position="right"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">触发抓取</el-button>
      </template>
    </el-drawer>

    <DisclaimerBar :notices="notices" />
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import DataCell from '../components/DataCell.vue'
import DisclaimerBar from '../components/DisclaimerBar.vue'
import { createCrawlTask, fetchCrawlTasks } from '../api/crawl'
import { fetchFilters } from '../api/meta'

const loading = ref(false)
const submitting = ref(false)
const drawerVisible = ref(false)
const tasks = ref([])
const total = ref(0)
const notices = ref({})
const options = reactive({ issuers: [], risk_levels: [], investment_types: [] })
const pagination = reactive({ page: 1, page_size: 20 })

const form = reactive({
  issuer: '',
  task_type: 'FULL',
  risk_level: '',
  investment_type: '',
  max_pages: 5,
  max_products: 20,
  max_issuers: 5,
})

let timer = null

function statusType(status) {
  return (
    {
      PENDING: 'info',
      RUNNING: 'warning',
      SUCCESS: 'success',
      PARTIAL: 'warning',
      FAILED: 'danger',
    }[status] || 'info'
  )
}

function errorPreview(message) {
  const text = String(message)
  return text.length > 40 ? `${text.slice(0, 40)}…` : text
}

function syncPolling() {
  const running = tasks.value.some((item) => ['PENDING', 'RUNNING'].includes(item.status))
  if (running && timer === null) {
    timer = window.setInterval(loadTasks, 3000)
  } else if (!running && timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
}

async function loadTasks() {
  loading.value = true
  try {
    const data = await fetchCrawlTasks({
      page: pagination.page,
      page_size: pagination.page_size,
    })
    tasks.value = data.items || []
    total.value = data.total || 0
    syncPolling()
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  try {
    const data = await fetchFilters()
    options.issuers = data.issuers || []
    options.risk_levels = data.risk_levels || []
    options.investment_types = data.investment_types || []
    notices.value = data.notices || {}
  } catch (error) {
    // 错误已由拦截器提示
  }
}

async function submit() {
  const isSweep = form.task_type === 'SWEEP'
  if (!isSweep && (!form.issuer || form.issuer.trim().length < 2)) {
    ElMessage.warning('请填写发行机构全称，例如：浙银理财有限责任公司')
    return
  }
  submitting.value = true
  try {
    const payload = {
      issuer: isSweep ? undefined : form.issuer.trim(),
      task_type: form.task_type,
      filters: {
        risk_level: form.risk_level || undefined,
        investment_type: form.investment_type || undefined,
        max_pages: form.max_pages || undefined,
        max_products: form.max_products || undefined,
        max_issuers: isSweep ? form.max_issuers || undefined : undefined,
      },
    }
    const result = await createCrawlTask(payload)
    ElMessage.success(`任务已创建：#${result.task_id}`)
    drawerVisible.value = false
    pagination.page = 1
    await loadTasks()
  } catch (error) {
    // 错误已由拦截器提示（例如已有进行中任务）
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await loadOptions()
  await loadTasks()
})

onBeforeUnmount(() => {
  if (timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
})
</script>
