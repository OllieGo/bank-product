<template>
  <span v-if="isEmpty" class="undisclosed">{{ emptyText }}</span>
  <span v-else>{{ display }}</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  value: { default: null },
  suffix: { type: String, default: '' },
  emptyText: { type: String, default: '未披露' },
})

const isEmpty = computed(
  () => props.value === null || props.value === undefined || props.value === '',
)

const display = computed(() => `${props.value}${props.suffix}`)
</script>