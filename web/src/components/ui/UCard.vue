<script setup lang="ts">
withDefaults(defineProps<{
    title?: string;
    subtitle?: string;
    padded?: boolean;
}>(), { padded: true });
</script>
<template>
  <section class="u-card">
    <header v-if="title || $slots.actions">
      <div class="card-heading">
        <slot name="title-leading" />
        <div>
          <h2>{{ title }}</h2>
          <p v-if="subtitle">{{ subtitle }}</p>
        </div>
      </div>
      <div class="card-actions">
        <slot name="actions" />
      </div>
    </header>
    <div class="card-content" :class="{ 'card-body': padded }">
      <slot />
    </div>
  </section>
</template>
<style scoped>
.u-card {
  position: relative;
  min-width: 0;
  background: linear-gradient(180deg, var(--surface-raised), var(--surface));
  border: 1px solid var(--separator);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  overflow: hidden;
}
.u-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, var(--accent), rgba(242, 193, 78, .55) 40%, transparent 75%);
  opacity: .7;
  pointer-events: none;
  z-index: 1;
}
header {
  padding: 14px var(--space-5);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  border-bottom: 1px solid var(--separator);
}
.card-heading { display: flex; align-items: center; gap: var(--space-2); }
h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--font-sm);
  font-weight: 700;
  letter-spacing: .06em;
}
h2::before {
  content: '';
  width: 3px;
  height: 12px;
  flex-shrink: 0;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--accent), var(--gold));
}
p {
  color: var(--secondary);
  font-size: var(--font-xs);
  margin-top: var(--space-1);
}
.card-body {
  padding: var(--space-5);
}
.card-actions {
  display: flex;
  gap: var(--space-2);
  align-items: center;
}
</style>
