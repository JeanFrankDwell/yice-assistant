<script setup lang="ts">
withDefaults(defineProps<{
    tone?: 'gray' | 'blue' | 'green' | 'orange' | 'red' | 'yellow' | 'purple';
}>(), { tone: 'gray' });
</script>
<template>
  <span class="u-badge" :class="tone">
    <slot />
  </span>
</template>
<style scoped>
.u-badge {
  position: relative;
  isolation: isolate;
  display: inline-flex;
  align-items: center;
  padding: 2px 7px;
  border-radius: 5px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: .03em;
  white-space: nowrap;
  color: var(--secondary);
}
.u-badge::before {
  content: '';
  inset: 0;
  position: absolute;
  border-radius: inherit;
  background: currentColor;
  opacity: .14;
  z-index: -1;
}
.blue {
  color: var(--blue-text);
}
.green {
  color: var(--green-text);
}
.orange {
  color: var(--orange-text);
}
.red {
  color: var(--red-text);
}
.yellow {
  color: var(--yellow-text);
}
.purple {
  color: var(--purple-text);
}
</style>
