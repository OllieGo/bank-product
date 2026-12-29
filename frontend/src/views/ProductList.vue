<template>
  <div class="page">
    <section class="panel filter-panel">
      <el-form :model="filters" label-width="80px" class="filter-form" @submit.prevent>
        <div class="filter-grid">
          <el-form-item label="发行机构">
            <el-select v-model="filters.issuer" clearable filterable placeholder="全部">
              <el-option
                v-for="item in options.issuers"
                :key="item.value"
                :label="item.value"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="风险等级">
            <el-select v-model="filters.risk_level" clearable placeholder="全部">
              <el-option
                v-for="item in options.risk_levels"
                :key="item.value"
                :label="item.value"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label-width="0" class="filter-actions">
            <el-button link type="primary" class="filter-more" @click="showMore = !showMore">
              {{ showMore ? '收起' : '更多筛选' }}
            </el-button>
            <el-button type="primary" @click="handleSearch">查询</el-button>
            <el-button @click="handleReset">重置</el-button>
          </el-form-item>
        </div>
        <div class="filter-grid" v-show="showMore">
          <el-form-item label="投资性质">
            <el-select v-model="filters.investment_type" clearable placeholder="全部">
              <el-option
                v-for="item in options.investment_types"
                :key="item.value"
                :label="item.value"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="期限类型">
            <el-select v-model="filters.term_type" clearable placeholder="全部">
              <el-option
                v-for="item in options.term_types"
                :key="item.value"
                :label="item.value"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" clearable placeholder="全部">
              <el-option
                v-for="item in options.statuses"
                :key="item.value"
                :label="item.value"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="关键词">
            <el-input
              v-model="filters.keyword"
              clearable
              placeholder="产品名称 / 登记编码"
              @keyup.enter="handleSearch"
            />
          </el-form-item>
        </div>
      </el-form>
    </section>

    <section class="panel">
      <div class="toolbar">
        <div class="toolbar-left">
          <span class="toolbar-title">产品列表</span>
          <span class="cell-tip">共 {{ total }} 条</span>
        </div>
        <div class="toolbar-right">
          <el-select v-model="filters.sort" style="width: 260px" @change="handleSearch">
            <el-option
              v-for="item in options.sort_options"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
          <el-select
            v-model="pagination.page_size"
            style="width: 110px"
            @change="handleSearch"
          >
            <el-option
              v-for="size in PAGE_SIZES"
              :key="size"
              :label="`${size} 条/页`"
              :value="size"
            />
          </el-select>
        </div>
      </div>
      <div class="cell-tip table-note" v-if="notices.sort">{{ notices.sort }}</div>

      <el-table :data="products" v-loading="loading" stripe class="product-table">
        <el-table-column label="产品名称" min-width="280">
          <template #default="{ row }">
            <router-link :to="`/products/${row.product_reg_code}`" class="product-link">
              <div class="product-name">{{ row.product_name }}</div>
              <div class="product-code">{{ row.product_reg_code }}</div>
            </router-link>
          </template>
        </el-table-column>
        <el-table-column label="业绩比较基准区间" width="190">
          <template #default="{ row }">
            <DataCell :value="benchmarkRange(row)" />
            <div v-if="row.share_count" class="cell-tip">{{ row.share_count }} 个份额</div>
          </template>
        </el-table-column>
        <el-table-column label="基准中值(%)" width="110" align="right">
          <template #default="{ row }">
            <span v-if="row.benchmark_mid !== null" class="metric-strong">{{ row.benchmark_mid }}</span>
            <DataCell v-else :value="null" />
          </template>
        </el-table-column>
        <el-table-column label="风险等级" width="90" align="center">
          <template #default="{ row }">
            <el-tag
              v-if="row.risk_level"
              size="small"
              effect="dark"
              :style="riskStyle(row.risk_level)"
            >
              {{ row.risk_level }}
            </el-tag>
            <DataCell v-else :value="null" />
          </template>
        </el-table-column>
        <el-table-column label="发行机构" min-width="170" show-overflow-tooltip>
          <template #default="{ row }"><DataCell :value="row.issuer" /></template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }"><DataCell :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="期限类型" width="120">
          <template #default="{ row }"><DataCell :value="row.term_type" /></template>
        </el-table-column>
        <el-table-column label="投资性质" width="120">
          <template #default="{ row }"><DataCell :value="row.investment_type" /></template>
        </el-table-column>
        <el-table-column label="最后抓取时间" width="160">
          <template #default="{ row }"><DataCell :value="row.last_fetched_at" /></template>
        </el-table-column>
        <el-table-column label="来源" width="80" align="center">
          <template #default="{ row }">
            <a :href="row.source_url" target="_blank" rel="noreferrer" class="source-link">披露页</a>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无数据">
            <el-button type="primary" @click="router.push('/crawl')">去抓取</el-button>
          </el-empty>
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          background
          layout="prev, pager, next, jumper"
          :total="total"
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.page_size"
          @current-change="load"
        />
      </div>
    </section>

    <DisclaimerBar :notices="notices" :last-fetched-at="latestFetchedAt" />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import DataCell from '../components/DataCell.vue'
import DisclaimerBar from '../components/DisclaimerBar.vue'
import { fetchFilters } from '../api/meta'
import { fetchProducts } from '../api/products'

const PAGE_SIZES = [10, 20, 50, 100]

const router = useRouter()
const loading = ref(false)
const products = ref([])
const total = ref(0)
const notices = ref({})
const showMore = ref(false)

const options = reactive({
  issuers: [],
  risk_levels: [],
  investment_types: [],
  term_types: [],
  statuses: [],
  sort_options: [],
})

const filters = reactive({
  issuer: '',
  risk_level: '',
  investment_type: '',
  term_type: '',
  status: '',
  keyword: '',
  sort: 'benchmark_mid_desc',
})

const pagination = reactive({ page: 1, page_size: 20 })

const latestFetchedAt = computed(() => {
  const times = products.value.map((item) => item.last_fetched_at).filter(Boolean).sort()
  return times.length ? times[times.length - 1] : ''
})

// 风险等级配色：R1 低风险→R5 高风险 由绿到红渐进区分
const RISK_COLORS = {
  R1: '#67c23a',
  R2: '#409eff',
  R3: '#e6a23c',
  R4: '#ff7d00',
  R5: '#c45656',
}

function riskStyle(level) {
  const color = RISK_COLORS[(level || '').toUpperCase()] || '#909399'
  return { backgroundColor: color, borderColor: color, color: '#fff' }
}

function benchmarkRange(row) {
  const low = row.benchmark_low
  const high = row.benchmark_high
  if (low === null && high === null) return null
  if (low !== null && high !== null) return low === high ? `${low}%` : `${low}% ~ ${high}%`
  return low !== null ? `${low}% 起` : `最高 ${high}%`
}

async function loadFilters() {
  try {
    const data = await fetchFilters()
    options.issuers = data.issuers || []
    options.risk_levels = data.risk_levels || []
    options.investment_types = data.investment_types || []
    options.term_types = data.term_types || []
    options.statuses = data.statuses || []
    options.sort_options = data.sort_options || []
    notices.value = data.notices || {}
  } catch (error) {
    // 错误已由拦截器提示
  }
}

async function load() {
  loading.value = true
  try {
    const data = await fetchProducts({
      ...filters,
      page: pagination.page,
      page_size: pagination.page_size,
    })
    products.value = data.items || []
    total.value = data.total || 0
    if (data.notices) notices.value = data.notices
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  pagination.page = 1
  load()
}

function handleReset() {
  Object.assign(filters, {
    issuer: '',
    risk_level: '',
    investment_type: '',
    term_type: '',
    status: '',
    keyword: '',
    sort: 'benchmark_mid_desc',
  })
  handleSearch()
}

onMounted(async () => {
  await loadFilters()
  await load()
})
</script>
