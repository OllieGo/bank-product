<template>
  <span v-if="!isEmpty">{{ display }}</span>
  <span v-else-if="fallback">{{ fallback }}</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  value: { default: null },
  suffix: { type: String, default: '' },
  // 可选：空值时的说明文字（如“全部机构（SWEEP）”）；不传则留空
  fallback: { type: String, default: null },
})

const isEmpty = computed(
  () => props.value === null || props.value === undefined || props.value === '',
)

const display = computed(() => `${props.value}${props.suffix}`)
</script>
