<script setup lang="ts">
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { Settings, Swords } from '@lucide/vue';
import { navigation } from '../navigation';
import { openSettings } from '../composables/settings';
import { vWindowDrag } from '../composables/windowDrag';
import { isWindows } from '../platform';
const route = useRoute();
const router = useRouter();
const groups = computed(() => ['对局', '功能控制', '资料'].map(title => ({ title, items: navigation.filter(item => item.group === title) })).filter(group => group.items.length));
</script>
<template>
  <aside class="sidebar">
    <div v-window-drag="'main'" class="brand">
      <div class="brand-mark" aria-hidden="true"><Swords :size="18" /></div>
      <div class="brand-copy">
        <strong>弈策助手</strong>
        <span>LOCAL TACTICAL DECK</span>
      </div>
    </div>
    <div class="sidebar-navigation">
      <section v-for="group in groups" :key="group.title">
        <div class="sidebar-heading">{{ group.title }}</div>
        <nav :aria-label="group.title">
          <button v-for="item in group.items" :key="item.path" type="button" :data-nav="item.path" :aria-current="route.path === item.path ? 'page' : undefined" @click="router.push(item.path)">
            <component :is="item.icon" :size="17" /><span>{{ item.title }}</span>
          </button>
        </nav>
      </section>
    </div>
    <div class="sidebar-bottom">
      <button type="button" class="settings-button" @click="openSettings()">
        <Settings :size="16" />
        <span>通用设置</span>
      </button>
      <div class="app-signature">
        本地运行 · 数据离线
        <span v-if="!isWindows">对局辅助工作台</span>
      </div>
    </div>
  </aside>
</template>
<style scoped>
.sidebar {
  --side-text: #dbe7f5;
  --side-muted: #8295ad;
  --side-dim: #4f637d;
  --side-line: rgba(125, 211, 252, .12);
  --side-accent: #2dd4bf;
  --side-gold: #f2c14e;
  position: relative;
  width: var(--sidebar-width);
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  color: var(--side-text);
  border-right: 1px solid var(--side-line);
  background:
    radial-gradient(240px 190px at 0 0, rgba(45, 212, 191, .16), transparent 70%),
    linear-gradient(180deg, #0a1322 0%, #08101d 100%);
  overflow: hidden;
}
.sidebar::after {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 1px;
  background: linear-gradient(180deg, transparent, rgba(242, 193, 78, .38), transparent);
  pointer-events: none;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  height: var(--toolbar-height);
  padding: 0 16px;
  flex-shrink: 0;
  border-bottom: 1px solid var(--side-line);
}
.brand-mark {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  color: #07131f;
  border-radius: 10px 10px 10px 3px;
  background: linear-gradient(135deg, var(--side-gold), var(--side-accent));
  box-shadow: 0 0 0 1px rgba(255, 255, 255, .18), 0 6px 16px rgba(45, 212, 191, .25);
}
.brand-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.2;
}
.brand-copy strong {
  color: #f2f7ff;
  font-size: 13px;
  font-weight: 650;
  letter-spacing: .04em;
  white-space: nowrap;
}
.brand-copy span {
  margin-top: 4px;
  font-family: var(--font-mono);
  font-size: 8px;
  letter-spacing: .16em;
  color: var(--side-muted);
  white-space: nowrap;
}
.sidebar-navigation {
  overflow-y: auto;
  min-height: 0;
  padding: 8px 0 4px;
}
section + section {
  margin-top: 6px;
}
.sidebar-heading {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--side-dim);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: .18em;
  padding: 10px 16px 6px;
}
.sidebar-heading::after {
  content: '';
  height: 1px;
  flex: 1;
  background: linear-gradient(90deg, var(--side-line), transparent);
}
nav {
  position: relative;
  margin: 0 10px;
  isolation: isolate;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
nav button {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  width: 100%;
  height: var(--nav-height);
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: var(--transparent);
  color: var(--side-muted);
  font-size: var(--font-md);
  letter-spacing: .02em;
  text-align: left;
  transition: color var(--duration-fast) var(--ease), background var(--duration-fast) var(--ease), border-color var(--duration-fast) var(--ease);
}
nav button::before {
  position: absolute;
  content: '';
  inset: 0;
  background: rgba(125, 211, 252, .08);
  border-radius: inherit;
  opacity: 0;
  transition: opacity var(--duration-fast) var(--ease);
  z-index: -1;
}
nav button:hover {
  color: var(--side-text);
}
nav button:hover::before {
  opacity: 1;
}
nav button[aria-current] {
  color: #ecfffb;
  background: linear-gradient(90deg, rgba(45, 212, 191, .22), rgba(45, 212, 191, .04));
  border-color: rgba(45, 212, 191, .3);
  box-shadow: inset 3px 0 0 var(--side-accent);
  font-weight: 600;
}
nav button[aria-current]::before {
  opacity: 0;
}
nav button[aria-current]::after {
  content: '';
  width: 5px;
  height: 5px;
  margin-left: auto;
  border-radius: 50%;
  background: var(--side-gold);
  box-shadow: 0 0 8px rgba(242, 193, 78, .8);
}
nav button[aria-current] svg {
  color: var(--side-accent);
}
kbd {
  font: inherit;
  font-size: var(--font-xs);
  margin-left: auto;
  opacity: .45;
}
.sidebar-bottom {
  margin-top: auto;
  padding: 10px;
  border-top: 1px solid var(--side-line);
}
.settings-button {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 10px;
  background: var(--transparent);
  border: 1px solid transparent;
  border-radius: 9px;
  color: var(--side-muted);
  font-size: var(--font-sm);
  text-align: left;
  transition: color var(--duration-fast) var(--ease), background var(--duration-fast) var(--ease), border-color var(--duration-fast) var(--ease);
}
.settings-button:hover {
  color: var(--side-text);
  background: rgba(125, 211, 252, .08);
  border-color: var(--side-line);
}
.app-signature {
  margin: 14px 10px 4px;
  color: var(--side-muted);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: .06em;
}
.app-signature span {
  display: block;
  color: var(--side-dim);
  font-weight: 400;
  margin-top: 3px;
}
.settings-placeholder {
  padding: var(--space-8) 0;
  text-align: center;
  color: var(--secondary);
}
</style>
