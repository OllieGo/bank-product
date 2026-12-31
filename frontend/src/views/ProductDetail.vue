<template>
  <div class="page" v-loading="loading">
    <div class="page-head">
      <div class="page-head-main">
        <el-button @click="router.push('/products')">返回列表</el-button>
        <h1 class="page-title" :title="detail?.product?.product_name">
          {{ detail?.product?.product_name }}
        </h1>
      </div>
      <div class="page-head-meta" v-if="detail">
        <span>登记编码：{{ detail.product.product_reg_code }}</span>
        <span v-if="detail.product.last_fetched_at">最后抓取时间：{{ detail.product.last_fetched_at }}</span>
      </div>
    </div>

    <div class="detail-layout" v-if="detail">
      <div class="detail-main">
        <section class="panel">
          <div class="toolbar">
            <span class="toolbar-title">基本信息</span>
          </div>
          <div class="kv-grid">
            <div class="kv-item">
              <span class="kv-label">产品代码</span>
              <span class="kv-value"><DataCell :value="detail.product.product_code" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">发行机构</span>
              <span class="kv-value"><DataCell :value="detail.product.issuer" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">风险等级</span>
              <span class="kv-value"><DataCell :value="detail.product.risk_level" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">投资性质</span>
              <span class="kv-value"><DataCell :value="detail.product.investment_type" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">运作模式</span>
              <span class="kv-value"><DataCell :value="detail.product.operation_mode" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">期限类型</span>
              <span class="kv-value"><DataCell :value="detail.product.term_type" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">状态</span>
              <span class="kv-value"><DataCell :value="detail.product.status" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">起始日期</span>
              <span class="kv-value"><DataCell :value="detail.product.start_date" /></span>
            </div>
            <div class="kv-item">
              <span class="kv-label">结束日期</span>
              <span class="kv-value"><DataCell :value="detail.product.end_date" /></span>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="toolbar">
            <div class="toolbar-left">
              <span class="toolbar-title">份额与业绩比较基准</span>
              <span class="cell-tip" v-if="detail.product.share_count">
                {{ detail.product.share_count }} 个份额
              </span>
            </div>
            <span class="cell-tip">{{ notices.sort }}</span>
          </div>
          <el-table :data="detail.shares" stripe empty-text="暂无份额数据">
            <el-table-column prop="share_code" label="份额代码" width="140" />
            <el-table-column label="业绩比较基准" min-width="260">
              <template #default="{ row }"><DataCell :value="row.benchmark_text" /></template>
            </el-table-column>
            <el-table-column label="中值(%)" width="80" align="right">
              <template #default="{ row }"><DataCell :value="row.benchmark_mid" /></template>
            </el-table-column>
            <el-table-column label="测算依据" min-width="270">
              <template #default="{ row }"><DataCell :value="row.benchmark_reason" /></template>
            </el-table-column>
          </el-table>
        </section>
      </div>

      <aside class="detail-aside">
        <section class="panel">
          <div class="toolbar">
            <span class="toolbar-title">摘要</span>
          </div>
          <div class="summary-item">
            <span class="summary-label">业绩比较基准区间</span>
            <span class="summary-value"><DataCell :value="benchmarkRange" /></span>
          </div>
          <div class="summary-item">
            <span class="summary-label">基准中值</span>
            <span class="summary-value"><DataCell :value="detail.product.benchmark_mid" /></span>
          </div>
          <div class="summary-item">
            <span class="summary-label">期限类型</span>
            <span class="summary-value"><DataCell :value="detail.product.term_type" /></span>
          </div>
          <div class="summary-item">
            <span class="summary-label">风险等级</span>
            <span class="summary-value"><DataCell :value="detail.product.risk_level" /></span>
          </div>
          <div class="summary-item">
            <span class="summary-label">产品状态</span>
            <span class="summary-value"><DataCell :value="detail.product.status" /></span>
          </div>
        </section>

        <section class="panel">
          <div class="toolbar">
            <span class="toolbar-title">来源与快照</span>
          </div>
          <a
            :href="detail.product.source_url"
            target="_blank"
            rel="noreferrer"
            class="source-link cell-tip"
          >
            {{ detail.product.source_url }}
          </a>
          <el-collapse style="margin-top: 12px">
            <el-collapse-item name="raw">
              <template #title>原始字段与抓取快照（用于字段核对，不做二次对外提供）</template>
              <div class="cell-tip">产品级 raw_json</div>
              <pre class="json-block">{{ pretty(detail.raw_json) }}</pre>
              <div class="cell-tip">
                最近一次详情页快照
                {{ detail.snapshot ? `（${detail.snapshot.fetched_at}）` : '（无）' }}
              </div>
              <pre class="json-block">{{ pretty(detail.snapshot?.snapshot_json) }}</pre>
            </el-collapse-item>
          </el-collapse>
        </section>
      </aside>
    </div>

    <DisclaimerBar :notices="notices" :last-fetched-at="detail?.product?.last_fetched_at || ''" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import DataCell from '../components/DataCell.vue'
import DisclaimerBar from '../components/DisclaimerBar.vue'
import { fetchProductDetail } from '../api/products'

const props = defineProps({
  code: { type: String, required: true },
})

const router = useRouter()
const loading = ref(false)
const detail = ref(null)
const notices = ref({})

const benchmarkRange = computed(() => {
  const product = detail.value?.product
  if (!product) return null
  const low = product.benchmark_low
  const high = product.benchmark_high
  if (low === null && high === null) return null
  if (low !== null && high !== null) return low === high ? `${low}%` : `${low}% ~ ${high}%`
  return low !== null ? `${low}% 起` : `最高 ${high}%`
})

function pretty(value) {
  if (value === null || value === undefined) return ''
  try {
    return JSON.stringify(value, null, 2)
  } catch (error) {
    return String(value)
  }
}

async function load() {
  loading.value = true
  try {
    const data = await fetchProductDetail(props.code)
    detail.value = data
    notices.value = data.notices || {}
  } catch (error) {
    detail.value = null
  } finally {
    loading.value = false
  }
}

watch(() => props.code, load)
onMounted(load)
</script>
