<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAppStore } from '../stores/app';
import { call } from '../bridge/api';
import type { PcHudFrame } from '../types';

type Mood = 'idle' | 'talk' | 'alert' | 'think' | 'happy' | 'sleep';
type Tone = 'info' | 'gold' | 'warn' | 'ai';

const app = useAppStore();
const running = computed(() => app.status?.mode?.key === 'assistant');
const state = computed(() => running.value ? app.state : null);
const advice = computed(() => running.value ? app.advice : null);
const hud = computed(() => advice.value?.pc_hud);

const root = ref<HTMLElement>();
const mood = ref<Mood>('sleep');
const bubble = ref<{ text: string; tone: Tone } | null>(null);
const menu = ref<{ x: number; y: number } | null>(null);
const poked = ref(false);

const POKE_LINES = ['别戳我啦，我在看牌呢', '在的，进局点「启动助手」就行', '呜哇，吓我一跳', '拿不准就点我两下开面板'];
const MAX_SPOKEN = 60;

let bubbleTimer: ReturnType<typeof setTimeout> | undefined;
let revertTimer: ReturnType<typeof setTimeout> | undefined;
let pokeTimer: ReturnType<typeof setTimeout> | undefined;
let hitFrame = 0;
let lastSpokenAt = 0;
let suppressClickUntil = 0;
let press: { x: number; y: number; moved: boolean } | null = null;
const spokenAt = new Map<string, number>();
let observer: ResizeObserver | undefined;
let mutations: MutationObserver | undefined;
let retries: number[] = [];

function restMood(): Mood {
  if (!running.value) return 'sleep';
  return hud.value?.mode === 'roll_down_minimal' ? 'alert' : 'idle';
}

function shorten(text: string, limit: number): string {
  const clean = text.replace(/\s+/g, ' ').trim();
  return clean.length > limit ? clean.slice(0, limit - 1) + '…' : clean;
}

function replyPreview(text: string): string {
  const plain = text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[*#`>_~|-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return shorten(plain, 110);
}

function rest(delay: number) {
  clearTimeout(revertTimer);
  revertTimer = setTimeout(() => {
    if (mood.value !== 'think') mood.value = restMood();
  }, delay);
}

function say(text: string, tone: Tone = 'info', hold?: number, next?: Mood) {
  const clean = text.trim();
  if (!clean) return;
  bubble.value = { text: clean, tone };
  const duration = hold ?? Math.min(14000, Math.max(3600, 1600 + clean.length * 100));
  clearTimeout(bubbleTimer);
  bubbleTimer = setTimeout(() => {
    bubble.value = null;
    if (mood.value !== 'think') mood.value = restMood();
  }, duration);
  mood.value = next ?? (tone === 'warn' ? 'alert' : tone === 'ai' ? 'happy' : 'talk');
  rest(duration + 80);
}

function hideBubble() {
  clearTimeout(bubbleTimer);
  bubble.value = null;
  if (mood.value !== 'think') mood.value = restMood();
}

/** 按 HUD 模式挑一句最有用的话；key 用于同类冷却，避免同一提示反复喊。 */
function adviceSpeech(frame: PcHudFrame): { key: string; text: string; tone: Tone; urgent: boolean } | null {
  const hint = (frame.top_hint ?? '').trim();
  if (frame.mode === 'roll_down_minimal') {
    const stop = frame.panel.stop_met;
    const text = frame.title || hint;
    return text ? { key: `roll:${text}`, text, tone: stop ? 'gold' : 'warn', urgent: true } : null;
  }
  if (frame.mode === 'carousel') {
    return hint ? { key: `carousel:${hint}`, text: `选秀：${hint}`, tone: 'gold', urgent: false } : null;
  }
  if (frame.mode === 'finals_positioning') {
    if (!hint) return null;
    const late = hint.includes('最后 5 秒');
    return { key: `finals:${hint}`, text: late ? '最后 5 秒，确认对手换边' : hint, tone: late ? 'warn' : 'info', urgent: late };
  }
  if (!hint) return null;
  const core = frame.shop.some(mark => mark.kind === 'gold_core');
  const deny = frame.shop.some(mark => mark.kind === 'red_deny');
  return { key: `econ:${hint}`, text: hint, tone: core ? 'gold' : deny ? 'warn' : 'info', urgent: false };
}

function pruneSpoken(now: number) {
  if (spokenAt.size < MAX_SPOKEN) return;
  for (const [key, at] of spokenAt) {
    if (now - at > 300_000) spokenAt.delete(key);
  }
}

watch(hud, frame => {
  if (!frame) return;
  const speech = adviceSpeech(frame);
  if (!speech) return;
  const now = Date.now();
  if (mood.value === 'think') return;
  const previous = spokenAt.get(speech.key) ?? 0;
  if (now - previous < (speech.urgent ? 12_000 : 30_000)) return;
  if (now - lastSpokenAt < (speech.urgent ? 3500 : 8000)) return;
  spokenAt.set(speech.key, now);
  pruneSpoken(now);
  lastSpokenAt = now;
  say(speech.text, speech.tone, speech.urgent ? 5200 : undefined, speech.urgent ? 'alert' : undefined);
});

// AI 对话：思考中 -> 气泡显示回答摘要；首次收到的历史记录不补喊。
let lastTurnId = '';
let lastTurnStatus = '';
const latestTurn = computed(() => app.pcChat?.turns.at(-1));
watch(latestTurn, turn => {
  if (!turn) { lastTurnId = ''; lastTurnStatus = ''; return; }
  if (!lastTurnId) { lastTurnId = turn.id; lastTurnStatus = turn.status; return; }
  if (turn.id !== lastTurnId) { lastTurnId = turn.id; lastTurnStatus = ''; }
  if (turn.status === lastTurnStatus) return;
  lastTurnStatus = turn.status;
  if (turn.status === 'streaming') {
    clearTimeout(bubbleTimer);
    bubble.value = { text: `思考中…「${shorten(turn.question, 16)}」`, tone: 'ai' };
    mood.value = 'think';
  } else if (turn.status === 'done') {
    const preview = replyPreview(turn.text);
    say(preview ? `AI：${preview}` : '我想好了，看右侧面板吧', 'ai', undefined, 'happy');
  } else if (turn.status === 'cancelled') {
    say('已停止回答', 'info', 2800, 'idle');
  } else if (turn.status === 'error') {
    say(shorten(turn.error ? `AI 没回上来：${turn.error}` : 'AI 没回上来，先按本地建议打', 70), 'warn', 4200);
  }
});

watch(running, value => {
  if (!value) {
    hideBubble();
    mood.value = 'sleep';
    return;
  }
  if (mood.value === 'sleep') say('开始盯牌啦，看到关键提示我会喊你', 'info', 3200);
});

watch(() => state.value?.stage, (stage, before) => {
  if (!stage || !before || stage === before || mood.value === 'think') return;
  const gold = state.value?.gold;
  say(`${stage} 回合${gold != null ? ` · ${gold} 金` : ''}`, 'info', 3200);
});

// ---- 交互 ----
function onPointerMove(event: PointerEvent) {
  if (!press || press.moved) return;
  if (Math.hypot(event.screenX - press.x, event.screenY - press.y) > 5) {
    press.moved = true;
    void call('pet_drag_start', { silent: true }).catch(() => {});
  }
}
function finishPress() {
  window.removeEventListener('pointermove', onPointerMove);
  window.removeEventListener('pointerup', finishPress);
  window.removeEventListener('pointercancel', finishPress);
  window.removeEventListener('blur', finishPress);
  const moved = press?.moved ?? false;
  press = null;
  if (moved) {
    suppressClickUntil = Date.now() + 320;
    void call('pet_drag_end', { silent: true }).catch(() => {});
  }
}
function onPointerDown(event: PointerEvent) {
  if (event.button !== 0) return;
  closeMenu();
  press = { x: event.screenX, y: event.screenY, moved: false };
  window.addEventListener('pointermove', onPointerMove);
  window.addEventListener('pointerup', finishPress);
  window.addEventListener('pointercancel', finishPress);
  window.addEventListener('blur', finishPress);
}

function poke() {
  if (Date.now() < suppressClickUntil) return;
  closeMenu();
  poked.value = true;
  clearTimeout(pokeTimer);
  pokeTimer = setTimeout(() => { poked.value = false; }, 340);
  if (mood.value === 'sleep') { say('醒啦醒啦，进局就叫我～', 'info', 3000); return; }
  if (!bubble.value) say(POKE_LINES[Math.floor(Math.random() * POKE_LINES.length)]!, 'info', 2600);
}
function onPetDoubleClick() {
  if (Date.now() < suppressClickUntil) return;
  void openMain();
}

function openMenu(event: MouseEvent) {
  event.preventDefault();
  const width = 140, height = 118;
  menu.value = {
    x: Math.max(4, Math.min(event.clientX, window.innerWidth - width - 4)),
    y: Math.max(4, Math.min(event.clientY, window.innerHeight - height - 4)),
  };
}
function closeMenu() { menu.value = null; }
async function openMain() {
  closeMenu();
  try { await call('pet_open_main', { silent: true }); } catch { /* 主窗口可能尚未就绪 */ }
}
async function resetPosition() {
  closeMenu();
  try { await call('pet_reset_position', { silent: true }); } catch { /* 忽略 */ }
}
async function hidePet() {
  closeMenu();
  try { await call('pc_pet', false, { silent: true }); } catch { /* 忽略 */ }
}
function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') closeMenu();
}

// 把宠物、状态牌与菜单的实际区域上报给后端做鼠标穿透判定（窗口内 0..1 坐标）。
function reportHitRegions() {
  hitFrame = 0;
  const width = window.innerWidth || 1, height = window.innerHeight || 1;
  const pad = 8;
  const regions: number[][] = [];
  for (const el of document.querySelectorAll<HTMLElement>('[data-pet-hit]')) {
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    regions.push([
      Math.max(0, (rect.left - pad) / width),
      Math.max(0, (rect.top - pad) / height),
      Math.min(1, (rect.right + pad) / width),
      Math.min(1, (rect.bottom + pad) / height),
    ]);
  }
  void call('pet_hit_regions', regions, { silent: true }).catch(() => {});
}
function scheduleReport() {
  if (hitFrame) return;
  hitFrame = requestAnimationFrame(reportHitRegions);
}

onMounted(() => {
  mood.value = restMood();
  window.addEventListener('keydown', onKey);
  if (root.value) {
    const bind = () => {
      observer?.disconnect();
      if (!root.value) return;
      observer?.observe(root.value);
      for (const el of root.value.querySelectorAll<HTMLElement>('[data-pet-hit]')) observer?.observe(el);
    };
    observer = new ResizeObserver(scheduleReport);
    mutations = new MutationObserver(() => { bind(); scheduleReport(); });
    bind();
    mutations.observe(root.value, { subtree: true, childList: true, attributes: true, characterData: true });
  }
  scheduleReport();
  retries = [120, 400, 900].map(delay => window.setTimeout(scheduleReport, delay));
});

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey);
  window.removeEventListener('pointermove', onPointerMove);
  window.removeEventListener('pointerup', finishPress);
  window.removeEventListener('pointercancel', finishPress);
  window.removeEventListener('blur', finishPress);
  clearTimeout(bubbleTimer);
  clearTimeout(revertTimer);
  clearTimeout(pokeTimer);
  for (const id of retries) clearTimeout(id);
  if (hitFrame) cancelAnimationFrame(hitFrame);
  observer?.disconnect();
  mutations?.disconnect();
});
</script>

<template>
  <div ref="root" class="pet-root" :class="`mood-${mood}`" @contextmenu="openMenu">
    <div class="pet-stage" :class="{ poked }">
      <transition name="bubble">
        <div v-if="bubble" class="pet-bubble" :class="`tone-${bubble.tone}`" role="status" aria-live="polite">
          <span class="bubble-text">{{ bubble.text }}</span>
        </div>
      </transition>
      <div class="pet-figure" data-pet-hit @pointerdown="onPointerDown" @click="poke" @dblclick="onPetDoubleClick">
        <svg class="pet-sprite" viewBox="0 0 200 190" role="img" aria-label="弈策桌宠">
          <defs>
            <radialGradient id="pet-body-grad" cx="42%" cy="28%" r="82%">
              <stop offset="0" stop-color="#FFE9A8" />
              <stop offset=".55" stop-color="#FFC85C" />
              <stop offset="1" stop-color="#F59E2D" />
            </radialGradient>
            <linearGradient id="pet-gold-grad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stop-color="#FFE27A" />
              <stop offset="1" stop-color="#E9A21F" />
            </linearGradient>
            <filter id="pet-soft-shadow" x="-30%" y="-30%" width="160%" height="170%">
              <feDropShadow dx="0" dy="4" stdDeviation="3.5" flood-color="#7A3C00" flood-opacity=".26" />
            </filter>
          </defs>
          <ellipse class="pet-shadow" cx="100" cy="180" rx="56" ry="8" fill="rgba(20,12,0,.22)" />
          <g filter="url(#pet-soft-shadow)">
            <ellipse cx="76" cy="170" rx="17" ry="10" fill="#E58E26" />
            <ellipse cx="124" cy="170" rx="17" ry="10" fill="#E58E26" />
            <path d="M100 52 C138 52 164 82 164 118 C164 152 136 174 100 174 C64 174 36 152 36 118 C36 82 62 52 100 52 Z"
                  fill="url(#pet-body-grad)" stroke="#B96A12" stroke-width="4" />
            <ellipse cx="100" cy="140" rx="38" ry="27" fill="#FFF4D6" opacity=".88" />
            <ellipse cx="34" cy="124" rx="12" ry="16" fill="#F7AA3C" stroke="#B96A12" stroke-width="3.5"
                     transform="rotate(24 34 124)" />
            <g class="pet-spatula">
              <path d="M150 128 L166 66" stroke="#C98B2B" stroke-width="8" stroke-linecap="round" />
              <path d="M150 128 L166 66" stroke="#FFE9A8" stroke-width="2.5" stroke-linecap="round" opacity=".7" />
              <rect x="152" y="30" width="30" height="40" rx="9" fill="url(#pet-gold-grad)" stroke="#A97412"
                    stroke-width="3.5" transform="rotate(14 167 50)" />
              <rect x="160" y="38" width="4" height="20" rx="2" fill="#B07A16" transform="rotate(14 167 50)" />
              <rect x="168" y="38" width="4" height="20" rx="2" fill="#B07A16" transform="rotate(14 167 50)" />
              <rect x="176" y="38" width="4" height="20" rx="2" fill="#B07A16" transform="rotate(14 167 50)" />
              <circle class="pet-spark" cx="184" cy="24" r="4" fill="#FFF2B0" />
              <circle class="pet-spark pet-spark-b" cx="144" cy="18" r="2.6" fill="#FFF2B0" />
            </g>
            <ellipse cx="148" cy="126" rx="12" ry="13" fill="#F7AA3C" stroke="#B96A12" stroke-width="3.5" />
            <circle cx="100" cy="47" r="11" fill="url(#pet-gold-grad)" stroke="#A97412" stroke-width="3" />
            <path d="M100 41 v12 M95 44 h10 M95 50 h10" stroke="#A97412" stroke-width="2.4"
                  stroke-linecap="round" fill="none" />
            <ellipse cx="58" cy="132" rx="11" ry="6.5" fill="#FF8E8E" opacity=".55" />
            <ellipse cx="142" cy="132" rx="11" ry="6.5" fill="#FF8E8E" opacity=".55" />
            <g class="eyes-open">
              <ellipse cx="76" cy="106" rx="14" ry="16" fill="#fff" stroke="#8A4B12" stroke-width="2.5" />
              <ellipse cx="124" cy="106" rx="14" ry="16" fill="#fff" stroke="#8A4B12" stroke-width="2.5" />
              <g class="pupils">
                <circle cx="78" cy="109" r="7.5" fill="#3B2410" />
                <circle cx="126" cy="109" r="7.5" fill="#3B2410" />
                <circle cx="80.5" cy="106" r="2.6" fill="#fff" />
                <circle cx="128.5" cy="106" r="2.6" fill="#fff" />
              </g>
            </g>
            <g class="eyes-sleep">
              <path d="M62 108 q14 10 28 0" fill="none" stroke="#8A4B12" stroke-width="4.5" stroke-linecap="round" />
              <path d="M110 108 q14 10 28 0" fill="none" stroke="#8A4B12" stroke-width="4.5" stroke-linecap="round" />
            </g>
            <path class="mouth-closed" d="M89 133 q11 9 22 0" fill="none" stroke="#8A4B12" stroke-width="4"
                  stroke-linecap="round" />
            <ellipse class="mouth-open" cx="100" cy="137" rx="8" ry="7" fill="#7A3A12" />
            <ellipse class="mouth-open" cx="100" cy="140" rx="5" ry="3" fill="#FF8E8E" />
          </g>
        </svg>
        <div v-if="mood === 'sleep'" class="pet-zzz" aria-hidden="true"><i>z</i><i>z</i><i>Z</i></div>
        <div v-if="mood === 'think'" class="pet-dots" aria-hidden="true"><i /><i /><i /></div>
        <div v-if="mood === 'alert'" class="pet-bang" aria-hidden="true">!</div>
      </div>
      <div v-if="state?.stage" class="pet-chip" :class="{ danger: (state?.hp ?? 99) <= 20 }" data-pet-hit
           @pointerdown="onPointerDown" @click="poke" @dblclick="onPetDoubleClick">
        <span>{{ state?.stage }}</span>
        <span v-if="state?.gold != null">{{ state?.gold }} 金</span>
        <span v-if="state?.hp != null">{{ state?.hp }} 血</span>
      </div>
    </div>
    <div v-if="menu" class="pet-menu" data-pet-hit :style="{ left: `${menu.x}px`, top: `${menu.y}px` }"
         @contextmenu.prevent @pointerdown.stop @click.stop>
      <button type="button" @click="openMain">打开主面板</button>
      <button type="button" @click="resetPosition">回到默认位置</button>
      <button type="button" class="danger" @click="hidePet">隐藏桌宠</button>
    </div>
  </div>
</template>

<style scoped>
.pet-root {
  position: relative;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  align-items: center;
  padding: 4px 8px 8px;
  font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif;
  color: #2b2118;
  background: transparent;
}
.pet-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  max-width: 100%;
}
.pet-figure {
  position: relative;
  display: grid;
  place-items: center;
  cursor: grab;
  touch-action: none;
}
.pet-figure:active { cursor: grabbing; }
.pet-sprite {
  display: block;
  width: 170px;
  height: 162px;
  overflow: visible;
  transform-origin: 50% 92%;
  will-change: transform;
}

/* ---- 状态动画 ---- */
.mood-idle .pet-sprite { animation: pet-breathe 3.4s ease-in-out infinite; }
.mood-talk .pet-sprite { animation: pet-talk .46s ease-in-out infinite alternate; }
.mood-alert .pet-sprite { animation: pet-alert .9s ease-in-out infinite alternate; filter: drop-shadow(0 0 9px rgba(255, 86, 86, .5)); }
.mood-think .pet-sprite { animation: pet-think 1.6s ease-in-out infinite; }
.mood-happy .pet-sprite { animation: pet-jump .52s cubic-bezier(.3, 1.4, .5, 1) infinite alternate; }
.mood-sleep .pet-sprite { animation: pet-doze 4.6s ease-in-out infinite; filter: saturate(.78) brightness(.97); }
.pet-stage.poked .pet-sprite, .pet-stage:active .pet-sprite { animation: pet-squash .34s ease-out; }

@keyframes pet-breathe {
  0%, 100% { transform: translateY(0) scale(1, 1); }
  50% { transform: translateY(2px) scale(1.015, .985); }
}
@keyframes pet-talk {
  from { transform: translateY(0) rotate(-2deg) scale(1, 1); }
  to { transform: translateY(-6px) rotate(2deg) scale(1.03, .97); }
}
@keyframes pet-alert {
  from { transform: translateY(0) rotate(-1.5deg) scale(1, 1); }
  to { transform: translateY(-4px) rotate(1.5deg) scale(1.02, .98); }
}
@keyframes pet-think {
  0%, 100% { transform: rotate(-3deg) translateY(0); }
  50% { transform: rotate(-5deg) translateY(-2px); }
}
@keyframes pet-jump {
  from { transform: translateY(0) scale(1.04, .94); }
  to { transform: translateY(-12px) scale(.98, 1.04); }
}
@keyframes pet-doze {
  0%, 100% { transform: translateY(3px) scale(1.02, .97) rotate(-2deg); }
  50% { transform: translateY(6px) scale(1.03, .96) rotate(1deg); }
}
@keyframes pet-squash {
  0% { transform: scale(1, 1); }
  40% { transform: scale(1.12, .86); }
  100% { transform: scale(1, 1); }
}
@keyframes pet-blink {
  0%, 92%, 100% { transform: scaleY(1); }
  95% { transform: scaleY(.08); }
}
@keyframes spark-twinkle {
  0%, 100% { opacity: .2; transform: scale(.7); }
  50% { opacity: 1; transform: scale(1.3); }
}

.pet-sprite .eyes-sleep, .pet-sprite .mouth-open { display: none; }
.pet-sprite .eyes-open { animation: pet-blink 4.8s infinite; transform-box: fill-box; transform-origin: center; }
.pet-sprite .pupils { transform-box: fill-box; transform-origin: center; }
.mood-sleep .pet-sprite .eyes-open { display: none; }
.mood-sleep .pet-sprite .eyes-sleep { display: inline; }
.mood-sleep .pet-sprite .mouth-open { display: none; }
.mood-talk .pet-sprite .mouth-closed, .mood-happy .pet-sprite .mouth-closed { display: none; }
.mood-talk .pet-sprite .mouth-open, .mood-happy .pet-sprite .mouth-open { display: inline; }
.mood-alert .pet-sprite .pupils { transform: translateY(-2px) scale(.82); }
.mood-think .pet-sprite .pupils { transform: translate(4px, -5px); }
.pet-spark { transform-box: fill-box; transform-origin: center; animation: spark-twinkle 1.9s ease-in-out infinite; }
.pet-spark-b { animation-delay: .9s; }

/* ---- 状态小挂件 ---- */
.pet-zzz {
  position: absolute;
  top: -2px;
  right: 4px;
  display: flex;
  align-items: flex-end;
  gap: 1px;
  color: #5b6b82;
  font-weight: 800;
  pointer-events: none;
  text-shadow: 0 1px 0 #fff, 0 0 6px rgba(255, 255, 255, .9);
}
.pet-zzz i { font-style: normal; font-size: 11px; animation: zzz-float 2.2s ease-in-out infinite; }
.pet-zzz i:nth-child(2) { font-size: 14px; animation-delay: .35s; }
.pet-zzz i:nth-child(3) { font-size: 18px; animation-delay: .7s; }
@keyframes zzz-float {
  0%, 100% { opacity: .25; transform: translateY(2px); }
  50% { opacity: .95; transform: translateY(-3px); }
}
.pet-dots {
  position: absolute;
  top: 0;
  right: 0;
  display: flex;
  gap: 3px;
  padding: 5px 7px;
  border-radius: 999px;
  background: #eef6ff;
  border: 1.5px solid #93c5fd;
  box-shadow: 0 3px 10px rgba(30, 64, 175, .18);
  pointer-events: none;
}
.pet-dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #3b82f6;
  animation: dot-pulse 1s ease-in-out infinite;
}
.pet-dots i:nth-child(2) { animation-delay: .16s; }
.pet-dots i:nth-child(3) { animation-delay: .32s; }
@keyframes dot-pulse {
  0%, 100% { opacity: .25; transform: translateY(0); }
  50% { opacity: 1; transform: translateY(-3px); }
}
.pet-bang {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #f43f5e;
  color: #fff;
  font-weight: 900;
  font-size: 15px;
  box-shadow: 0 3px 10px rgba(244, 63, 94, .45);
  animation: bang-pop .5s ease-in-out infinite alternate;
  pointer-events: none;
}
@keyframes bang-pop {
  from { transform: scale(.9) rotate(-6deg); }
  to { transform: scale(1.1) rotate(6deg); }
}

/* ---- 气泡 ---- */
.pet-bubble {
  --bubble-bg: #fffdf8;
  --bubble-border: rgba(120, 80, 20, .28);
  position: relative;
  max-width: 236px;
  margin-bottom: 8px;
  padding: 8px 11px;
  border-radius: 14px;
  background: var(--bubble-bg);
  border: 1.5px solid var(--bubble-border);
  box-shadow: 0 6px 18px rgba(40, 24, 0, .22), 0 1px 2px rgba(40, 24, 0, .12);
  font-size: 12.5px;
  line-height: 1.55;
  text-align: left;
  overflow-wrap: anywhere;
  pointer-events: none;
}
.pet-bubble::after {
  content: '';
  position: absolute;
  left: 50%;
  bottom: -7px;
  width: 12px;
  height: 12px;
  background: var(--bubble-bg);
  border-right: 1.5px solid var(--bubble-border);
  border-bottom: 1.5px solid var(--bubble-border);
  border-radius: 0 0 3px 0;
  transform: translateX(-50%) rotate(45deg);
}
.pet-bubble.tone-gold { --bubble-bg: #fff8e1; --bubble-border: #f0b429; color: #5b3a00; }
.pet-bubble.tone-warn { --bubble-bg: #fff1f1; --bubble-border: #f43f5e; color: #7f1d1d; }
.pet-bubble.tone-ai { --bubble-bg: #eef6ff; --bubble-border: #60a5fa; color: #172554; }
.bubble-text {
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.bubble-enter-active, .bubble-leave-active { transition: opacity .18s ease, transform .22s cubic-bezier(.25, 1.4, .4, 1); }
.bubble-enter-from, .bubble-leave-to { opacity: 0; transform: translateY(8px) scale(.94); }

/* ---- 状态牌 ---- */
.pet-chip {
  display: inline-flex;
  gap: 6px;
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(28, 20, 10, .72);
  color: #ffe9b0;
  font-size: 11px;
  line-height: 1.6;
  font-variant-numeric: tabular-nums;
  letter-spacing: .2px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, .25);
  cursor: grab;
}
.pet-chip.danger { background: rgba(190, 18, 60, .9); color: #fff; }

/* ---- 右键菜单 ---- */
.pet-menu {
  position: fixed;
  z-index: 20;
  min-width: 132px;
  padding: 4px;
  display: grid;
  gap: 1px;
  background: #fffdf8;
  border: 1px solid rgba(120, 80, 20, .25);
  border-radius: 10px;
  box-shadow: 0 10px 28px rgba(30, 18, 0, .3);
}
.pet-menu button {
  appearance: none;
  border: 0;
  background: transparent;
  text-align: left;
  font: inherit;
  font-size: 12.5px;
  color: #2b2118;
  padding: 7px 10px;
  border-radius: 7px;
  cursor: pointer;
  white-space: nowrap;
}
.pet-menu button:hover { background: rgba(245, 158, 11, .16); }
.pet-menu button.danger { color: #be123c; }
.pet-menu button.danger:hover { background: rgba(244, 63, 94, .12); }

@media (prefers-reduced-motion: reduce) {
  .pet-sprite, .pet-zzz i, .pet-dots i, .pet-bang, .pet-spark, .eyes-open { animation: none !important; }
}
</style>
