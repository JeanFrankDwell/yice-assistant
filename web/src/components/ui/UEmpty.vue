<script setup lang="ts">
import { Inbox } from '@lucide/vue';
import type { Component } from 'vue';
defineProps<{
    title: string;
    description?: string;
    icon?: Component;
}>();
</script>
<template>
  <div class="u-empty">
    <div class="empty-icon">
      <component :is="icon ?? Inbox" :size="30" />
    </div>
    <h2>{{ title }}</h2>
    <p v-if="description">{{ description }}</p>
    <div v-if="$slots.action" class="empty-action">
      <slot name="action" />
    </div>
  </div>
</template>
<style scoped>
.u-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: var(--space-10) var(--space-6);
}
.empty-icon {
  display: grid;
  place-items: center;
  width: 68px;
  height: 68px;
  border: 1px solid var(--accent-soft);
  border-radius: 18px 18px 18px 4px;
  background: radial-gradient(circle at 30% 25%, var(--accent-soft), var(--surface));
  color: var(--accent);
  box-shadow: var(--shadow-card), 0 0 24px var(--accent-soft);
  margin-bottom: var(--space-5);
}
h2 {
  font-size: var(--font-xl);
  font-weight: 650;
  letter-spacing: .03em;
}
p {
  color: var(--secondary);
  font-size: var(--font-sm);
  margin-top: var(--space-2);
  max-width: 340px;
  line-height: 1.8;
}
.empty-action {
  margin-top: var(--space-5);
}
</style>
