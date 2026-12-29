<template>
  <div class="page-footer">
    <div>{{ text.source }}</div>
    <div>{{ text.benchmark }}</div>
    <div>{{ text.benchmark_mid_rule }}</div>
    <div v-if="lastFetchedAt">最后抓取时间：{{ lastFetchedAt }}（{{ text.timezone }}）</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const DEFAULTS = {
  sort: '按业绩比较基准中值排序，非实际收益，不代表未来表现',
  benchmark: '业绩比较基准不是预期收益率，不构成收益承诺',
  benchmark_mid_rule: '排序所用中值取该产品所有份额业绩比较基准中值的最大值',
  source: '数据来源：中国理财网信息披露平台公开披露页面，仅用于本地个人研究，不对外提供数据服务',
  timezone: '时间为服务器本地时间（Asia/Shanghai）',
}

const props = defineProps({
  notices: { type: Object, default: () => ({}) },
  lastFetchedAt: { type: String, default: '' },
})

const text = computed(() => ({ ...DEFAULTS, ...props.notices }))
</script>