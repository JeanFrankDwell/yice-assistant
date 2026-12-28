<script setup lang="ts">
import Sidebar from './Sidebar.vue';
import Toolbar from './Toolbar.vue';
import StatusBar from './StatusBar.vue';
import StartupNotice from '../components/StartupNotice.vue';
import { onBeforeUnmount } from 'vue';
import { useAppStore } from '../stores/app';
const store = useAppStore();
store.initialize();
onBeforeUnmount(store.dispose);
</script>
<template>
  <div class="app-shell">
    <Sidebar />
    <div class="workspace">
      <Toolbar />
      <StartupNotice />
      <main class="workspace-content">
        <RouterView v-slot="{ Component, route }">
          <Transition name="page" mode="out-in">
            <component :is="Component" :key="route.path" />
          </Transition>
        </RouterView>
      </main>
      <StatusBar />
    </div>
  </div>
</template>
<style scoped>
.app-shell {
  height: 100%;
  width: 100%;
  display: flex;
  background: var(--window);
}
.workspace {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  background:
    radial-gradient(900px 520px at 82% -12%, var(--glow-a), transparent 65%),
    radial-gradient(720px 460px at -4% 104%, var(--glow-b), transparent 65%),
    var(--window);
}
.workspace::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(var(--grid-line) 1px, transparent 1px),
    linear-gradient(90deg, var(--grid-line) 1px, transparent 1px);
  background-size: 32px 32px;
  -webkit-mask-image: linear-gradient(180deg, rgba(0, 0, 0, .7), transparent 72%);
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, .7), transparent 72%);
}
.workspace > * {
  position: relative;
  z-index: 1;
}
.workspace-content {
  flex: 1;
  min-height: 0;
  position: relative;
  overflow: hidden;
}
.page-enter-active, .page-leave-active {
  transition: opacity var(--duration-page) var(--ease), transform var(--duration-page) var(--ease);
}
.page-enter-from {
  opacity: 0;
  transform: translateY(4px);
}
.page-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
