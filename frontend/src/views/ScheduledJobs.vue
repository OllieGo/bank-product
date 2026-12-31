<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head-main">
        <template v-if="view === 'jobs'">
          <h1 class="page-title">定时任务</h1>
          <span class="cell-tip">按计划自动入队抓取；任务串行执行，单请求限速 0.5 请求/秒</span>
        </template>
        <template v-else>
          <h1 class="page-title">执行明细</h1>
          <span class="cell-tip">全部抓取记录（手动触发 + 定时任务）</span>
        </template>
      </div>
      <div class="page-head-actions">
        <template v-if="view === 'jobs'">
          <el-button @click="view = 'runs'">全部执行记录</el-button>
          <el-button type="primary" @click="openCreate">新建定时任务</el-button>
        </template>
        <el-button v-else @click="view = 'jobs'">← 返回任务列表</el-button>
      </div>
    </div>

    <template v-if="view === 'jobs'">
      <el-alert
        v-if="!schedulerEnabled"
        class="notice"
        type="warning"
        :closable="false"
        show-icon
        title="定时调度未启用（ENABLE_SCHEDULER=false）"
        description="任务不会被自动触发；可点行内「执行」手动跑一次，或把 ENABLE_SCHEDULER 改成 true 后重启后端。"
      />

      <section class="panel">
        <div class="toolbar">
          <div class="toolbar-left">
            <span class="toolbar-title">任务列表</span>
            <span class="cell-tip">共 {{ jobs.length }} 条，启用 {{ enabledCount }} 条</span>
          </div>
        </div>

      <el-table :data="jobs" v-loading="loading" stripe empty-text="暂无定时任务">
        <el-table-column prop="name" label="任务名称" min-width="150" />
        <el-table-column prop="task_type" label="类型" width="120" />
        <el-table-column label="发行机构" min-width="180">
          <template #default="{ row }">
            <DataCell :value="row.issuer" :fallback="row.task_type === 'SWEEP' ? '全部机构（SWEEP）' : null" />
          </template>
        </el-table-column>
        <el-table-column label="执行频率" min-width="170">
          <template #default="{ row }">{{ row.schedule_text }}</template>
        </el-table-column>
        <el-table-column label="启用" width="90" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.enabled"
              :loading="togglingId === row.id"
              @change="(value) => toggleJob(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column label="下次执行" width="170">
          <template #default="{ row }">
            <DataCell :value="row.next_run_at" :fallback="row.enabled ? '调度未启用' : '已停用'" />
          </template>
        </el-table-column>
        <el-table-column label="最近执行" min-width="190">
          <template #default="{ row }">
            <template v-if="row.last_run_at">
              <span class="cell-strong">{{ row.last_run_at }}</span>
              <el-tag v-if="row.last_run_status" :type="statusType(row.last_run_status)" size="small" class="status-tag">
                {{ row.last_run_status }}
              </el-tag>
            </template>
            <DataCell v-else value="" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :loading="runningId === row.id" @click="runNow(row)">
              执行
            </el-button>
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
            <el-button link type="primary" @click="openRuns(row)">执行记录</el-button>
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="removeJob(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      </section>
    </template>

    <CrawlRunsPanel v-else />

    <!-- 新建 / 编辑 -->
    <el-drawer
      v-model="formVisible"
      :title="editingId ? '编辑定时任务' : '新建定时任务'"
      size="500px"
      :close-on-click-modal="false"
    >
      <el-form :model="form" label-position="top" @submit.prevent>
        <el-form-item label="任务名称">
          <el-input v-model="form.name" maxlength="64" placeholder="唯一名称，如：招银理财-增量" />
        </el-form-item>
        <el-form-item label="任务类型">
          <el-select v-model="form.task_type">
            <el-option label="INCREMENT 增量（跳过近期已抓取）" value="INCREMENT" />
            <el-option label="FULL 列表+详情全量" value="FULL" />
            <el-option label="LIST_DETAIL 仅列表页" value="LIST_DETAIL" />
            <el-option label="SWEEP 多机构轮询（issuer 表驱动）" value="SWEEP" />
          </el-select>
        </el-form-item>
        <el-form-item label="发行机构" :required="form.task_type !== 'SWEEP'">
          <el-select
            v-model="form.issuer"
            filterable
            allow-create
            default-first-option
            :disabled="form.task_type === 'SWEEP'"
            :placeholder="form.task_type === 'SWEEP' ? 'SWEEP 按 issuer 表轮询，无需填写' : '如：浙银理财有限责任公司'"
          >
            <el-option v-for="item in options.issuers" :key="item.value" :label="item.value" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="执行频率">
          <el-radio-group v-model="form.frequency_mode">
            <el-radio value="hours">每天指定整点</el-radio>
            <el-radio value="interval">按间隔小时</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="form.frequency_mode === 'hours'" label="整点（0-23，可多选，均为每小时过 5 分触发）">
          <el-select v-model="form.hours" multiple filterable allow-create placeholder="如 2、14">
            <el-option v-for="hour in hourOptions" :key="hour" :label="`${hour}:05`" :value="String(hour)" />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="间隔小时数">
          <el-input-number v-model="form.interval_hours" :min="1" :max="168" controls-position="right" />
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="form.risk_level" clearable placeholder="不限">
            <el-option v-for="item in options.risk_levels" :key="item.value" :label="item.value" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="投资性质">
          <el-select v-model="form.investment_type" clearable placeholder="不限">
            <el-option v-for="item in options.investment_types" :key="item.value" :label="item.value" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="页数上限">
          <el-input-number v-model="form.max_pages" :min="1" :max="200" controls-position="right" />
        </el-form-item>
        <el-form-item label="单次产品数上限">
          <el-input-number v-model="form.max_products" :min="1" :max="2000" controls-position="right" />
        </el-form-item>
        <el-form-item v-if="form.task_type === 'SWEEP'" label="单次机构数上限">
          <el-input-number v-model="form.max_issuers" :min="1" :max="200" controls-position="right" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-drawer>

    <!-- 详情 -->
    <el-drawer v-model="detailVisible" title="定时任务详情" size="480px">
      <el-descriptions v-if="currentJob" :column="1" border>
        <el-descriptions-item label="名称">{{ currentJob.name }}</el-descriptions-item>
        <el-descriptions-item label="类型">{{ currentJob.task_type }}</el-descriptions-item>
        <el-descriptions-item label="发行机构">
          <DataCell :value="currentJob.issuer" :fallback="currentJob.task_type === 'SWEEP' ? '全部机构（SWEEP）' : null" />
        </el-descriptions-item>
        <el-descriptions-item label="执行频率">{{ currentJob.schedule_text }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="currentJob.enabled ? 'success' : 'info'" size="small">
            {{ currentJob.enabled ? '启用' : '停用' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="下次执行">
          <DataCell :value="currentJob.next_run_at" :fallback="schedulerEnabled ? null : '调度未启用'" />
        </el-descriptions-item>
        <el-descriptions-item label="最近执行">
          <DataCell :value="currentJob.last_run_at" />
        </el-descriptions-item>
        <el-descriptions-item label="最近任务">
          <el-button v-if="currentJob.last_task_id" link type="primary" @click="goTask(currentJob.last_task_id)">
            #{{ currentJob.last_task_id }}
          </el-button>
          <span v-else>未执行过</span>
        </el-descriptions-item>
        <el-descriptions-item label="过滤条件">
          <pre class="json-block">{{ JSON.stringify(currentJob.filters || {}, null, 2) }}</pre>
        </el-descriptions-item>
      </el-descriptions>
    </el-drawer>

    <!-- 执行记录 -->
    <el-drawer v-model="runsVisible" :title="`执行记录 · ${runsJob?.name || ''}`" size="820px">
      <div class="runs-toolbar">
        <span class="cell-tip">共 {{ runsTotal }} 条，任务串行执行</span>
        <el-button @click="loadRuns">刷新</el-button>
      </div>
      <el-table :data="runs" v-loading="runsLoading" stripe empty-text="暂无执行记录">
        <el-table-column prop="id" label="任务ID" width="90" />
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
        <el-table-column label="错误信息" min-width="180">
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
          :total="runsTotal"
          :page-size="runsPagination.page_size"
          v-model:current-page="runsPagination.page"
          @current-change="loadRuns"
        />
      </div>
    </el-drawer>

    <DisclaimerBar :notices="notices" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import DataCell from '../components/DataCell.vue'
import DisclaimerBar from '../components/DisclaimerBar.vue'
import CrawlRunsPanel from '../components/CrawlRunsPanel.vue'
import {
  createScheduledJob,
  deleteScheduledJob,
  fetchScheduledJobRuns,
  fetchScheduledJobs,
  runScheduledJob,
  updateScheduledJob,
} from '../api/scheduledJobs'
import { fetchFilters } from '../api/meta'

const view = ref('jobs')
const loading = ref(false)
const jobs = ref([])
const schedulerEnabled = ref(true)
const togglingId = ref(null)
const runningId = ref(null)
const notices = ref({})
const options = reactive({ issuers: [], risk_levels: [], investment_types: [] })

const hourOptions = Array.from({ length: 24 }, (_, index) => index)

const enabledCount = computed(() => jobs.value.filter((item) => item.enabled).length)

// 表单
const formVisible = ref(false)
const submitting = ref(false)
const editingId = ref(null)
const form = reactive({
  name: '',
  task_type: 'INCREMENT',
  issuer: '',
  frequency_mode: 'hours',
  hours: ['6'],
  interval_hours: 12,
  risk_level: '',
  investment_type: '',
  max_pages: 3,
  max_products: 8,
  max_issuers: 1,
  enabled: true,
})

// 详情
const detailVisible = ref(false)
const currentJob = ref(null)

// 执行记录
const runsVisible = ref(false)
const runsJob = ref(null)
const runs = ref([])
const runsTotal = ref(0)
const runsLoading = ref(false)
const runsPagination = reactive({ page: 1, page_size: 20 })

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
  return text.length > 30 ? `${text.slice(0, 30)}…` : text
}

async function loadJobs() {
  loading.value = true
  try {
    const data = await fetchScheduledJobs()
    jobs.value = data.items || []
    schedulerEnabled.value = Boolean(data.scheduler_enabled)
    syncPolling()
  } finally {
    loading.value = false
  }
}

// 有任务处于排队/执行中时自动轮询，无需手动刷新
let pollTimer = null

function syncPolling() {
  const running = jobs.value.some((item) =>
    ['PENDING', 'RUNNING'].includes(item.last_run_status),
  )
  if (running && pollTimer === null) {
    pollTimer = window.setInterval(loadJobs, 10000)
  } else if (!running && pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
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
    // 拦截器已提示
  }
}

function resetForm() {
  Object.assign(form, {
    name: '',
    task_type: 'INCREMENT',
    issuer: '',
    frequency_mode: 'hours',
    hours: ['6'],
    interval_hours: 12,
    risk_level: '',
    investment_type: '',
    max_pages: 3,
    max_products: 8,
    max_issuers: 1,
    enabled: true,
  })
}

function openCreate() {
  editingId.value = null
  resetForm()
  formVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  const hours = row.cron_hours ? String(row.cron_hours).split(',') : []
  Object.assign(form, {
    name: row.name,
    task_type: row.task_type,
    issuer: row.issuer || '',
    frequency_mode: hours.length ? 'hours' : 'interval',
    hours,
    interval_hours: row.interval_hours || 12,
    risk_level: row.filters?.risk_level || '',
    investment_type: row.filters?.investment_type || '',
    max_pages: row.filters?.max_pages || 3,
    max_products: row.filters?.max_products || 8,
    max_issuers: row.filters?.max_issuers || 1,
    enabled: row.enabled,
  })
  formVisible.value = true
}

function buildPayload() {
  const payload = {
    name: form.name.trim(),
    task_type: form.task_type,
    issuer: form.task_type === 'SWEEP' ? null : form.issuer.trim(),
    filters: {
      risk_level: form.risk_level || null,
      investment_type: form.investment_type || null,
      max_pages: form.max_pages || null,
      max_products: form.max_products || null,
      max_issuers: form.task_type === 'SWEEP' ? form.max_issuers || null : null,
    },
    cron_hours: form.frequency_mode === 'hours' ? form.hours.join(',') : null,
    interval_hours: form.interval_hours || 12,
    enabled: form.enabled,
  }
  if (payload.filters === null) delete payload.filters
  return payload
}

async function submitForm() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写任务名称')
    return
  }
  if (form.task_type !== 'SWEEP' && form.issuer.trim().length < 2) {
    ElMessage.warning('非 SWEEP 任务必须填写发行机构全称')
    return
  }
  if (form.frequency_mode === 'hours' && !form.hours.length) {
    ElMessage.warning('请至少选择一个触发整点')
    return
  }
  submitting.value = true
  try {
    const payload = buildPayload()
    if (editingId.value) {
      await updateScheduledJob(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await createScheduledJob(payload)
      ElMessage.success('定时任务已创建')
    }
    formVisible.value = false
    await loadJobs()
  } catch (error) {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}

async function toggleJob(row, enabled) {
  togglingId.value = row.id
  try {
    await updateScheduledJob(row.id, { enabled })
    ElMessage.success(enabled ? '已启用' : '已停用')
    await loadJobs()
  } finally {
    togglingId.value = null
  }
}

async function runNow(row) {
  runningId.value = row.id
  try {
    const result = await runScheduledJob(row.id)
    ElMessage.success(`已入队任务 #${result.task_id}`)
    await loadJobs()
  } catch (error) {
    // 拦截器已提示（例如已有进行中任务）
  } finally {
    runningId.value = null
  }
}

async function removeJob(row) {
  try {
    await ElMessageBox.confirm(`确定删除定时任务「${row.name}」？已有执行记录会保留。`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
    })
  } catch (error) {
    return
  }
  await deleteScheduledJob(row.id)
  ElMessage.success('已删除')
  await loadJobs()
}

function openDetail(row) {
  currentJob.value = row
  detailVisible.value = true
}

async function openRuns(row) {
  runsJob.value = row
  runsPagination.page = 1
  runsVisible.value = true
  await loadRuns()
}

async function loadRuns() {
  if (!runsJob.value) return
  runsLoading.value = true
  try {
    const data = await fetchScheduledJobRuns(runsJob.value.id, {
      page: runsPagination.page,
      page_size: runsPagination.page_size,
    })
    runs.value = data.items || []
    runsTotal.value = data.total || 0
  } finally {
    runsLoading.value = false
  }
}

function goTask(taskId) {
  detailVisible.value = false
  view.value = 'runs'
  ElMessage.info(`任务 #${taskId} 可在「执行明细」中按 ID 查找`)
}

onMounted(async () => {
  await loadOptions()
  await loadJobs()
})

onBeforeUnmount(() => {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
})
</script>

<style scoped>
.page-head-actions {
  display: flex;
  gap: var(--space-2);
}

.notice {
  margin-bottom: var(--space-4);
}

.status-tag {
  margin-left: var(--space-2);
}

.cell-strong {
  color: var(--text-1);
}

.runs-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-3);
}

/* 背景与字体色沿用全局 .json-block（深底浅字），这里只去掉 pre 默认外边距 */
.json-block {
  margin: 0;
}
</style>
