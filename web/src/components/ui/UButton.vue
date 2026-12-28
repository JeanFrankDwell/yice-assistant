<script setup lang="ts">
import type { Component } from 'vue';
import USpinner from './USpinner.vue';
withDefaults(defineProps<{
    variant?: 'primary' | 'secondary' | 'plain' | 'destructive';
    size?: 'sm' | 'md';
    loading?: boolean;
    disabled?: boolean;
    icon?: Component;
}>(), { variant: 'secondary', size: 'md', loading: false, disabled: false });
defineEmits<{
    click: [
        event: MouseEvent
    ];
}>();
</script>
<template>
  <button type="button" class="u-button" :class="[variant, size]" :disabled="disabled || loading" :aria-busy="loading" @click="$emit('click', $event)">
    <USpinner v-if="loading" :size="13" />
    <component :is="icon" v-else-if="icon" :size="15" />
    <slot />
  </button>
</template>
<style scoped>
.u-button {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  height: var(--control-height);
  padding: 0 var(--space-3);
  border: 1px solid var(--separator);
  border-radius: var(--radius-sm);
  white-space: nowrap;
  background: linear-gradient(180deg, var(--surface-raised), var(--surface));
  color: var(--text);
  box-shadow: var(--shadow-control);
  font-weight: 600;
  font-size: var(--font-sm);
  letter-spacing: .02em;
  transition: transform var(--duration-fast) var(--ease), opacity var(--duration-fast) var(--ease), border-color var(--duration-fast) var(--ease), box-shadow var(--duration-fast) var(--ease);
}
.u-button::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: var(--accent-soft);
  opacity: 0;
  transition: opacity var(--duration-fast) var(--ease);
  pointer-events: none;
}
.u-button:hover:not(:disabled) {
  border-color: var(--accent);
}
.u-button:hover::before {
  opacity: 1;
}
.u-button:active:not(:disabled) {
  transform: translateY(1px) scale(.985);
}
.u-button:disabled {
  opacity: .38;
}
.u-button:disabled::before {
  opacity: 0;
}
.primary {
  background: linear-gradient(135deg, var(--accent), var(--accent-strong));
  color: var(--on-accent);
  border-color: transparent;
  box-shadow: 0 4px 14px var(--accent-soft);
  font-weight: 700;
}
.primary::before {
  background: rgba(255, 255, 255, .16);
}
.primary:hover:not(:disabled) {
  border-color: transparent;
  box-shadow: 0 6px 18px var(--accent-soft);
}
.destructive {
  background: linear-gradient(135deg, #fb7185, #e11d48);
  color: #fff;
  border-color: transparent;
  box-shadow: 0 4px 14px rgba(244, 63, 94, .2);
}
.destructive::before {
  background: rgba(255, 255, 255, .14);
}
.destructive:hover:not(:disabled) {
  border-color: transparent;
}
.plain {
  background: var(--transparent);
  border-color: transparent;
  box-shadow: none;
}
.plain:hover:not(:disabled) {
  border-color: var(--separator);
}
.sm {
  height: var(--control-sm);
  padding: 0 10px;
  font-size: var(--font-xs);
  gap: 5px;
}
</style>
