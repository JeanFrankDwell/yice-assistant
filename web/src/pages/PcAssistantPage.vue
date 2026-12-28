<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Lock, ScanEye } from '@lucide/vue';
import { call } from '../bridge/api';
import { useAppStore } from '../stores/app';
import { useWatchComps } from '../composables/watchComps';
import { rate, decimal } from '../composables/presentation';
import UButton from '../components/ui/UButton.vue';
import UEmpty from '../components/ui/UEmpty.vue';
import UBadge from '../components/ui/UBadge.vue';
import USheet from '../components/ui/USheet.vue';
import ItemAssignments from '../components/ItemAssignments.vue';
import MetricValue from '../components/MetricValue.vue';
import PcChatPanel from '../components/PcChatPanel.vue';

const app = useAppStore();
const { isWatched, toggleWatch, watching, watchIds } = useWatchComps();
const running = computed(() => app.status?.mode?.key === 'assistant');
const replaying = computed(() => app.status?.vision_backend === 'replay');
const state = computed(() => running.value ? app.state : null);
const body = ref<HTMLElement | null>(null);
const advice = computed(() => {
    const game = state.value, data = app.advice;
    if (!game || !data || game.stage !== data.stage || game.phase !== data.phase) return null;
    if (game.capture?.frame != null && data.pc_hud?.frame != null && game.capture.frame !== data.pc_hud.frame) return null;
    return data;
});
const intel = computed(() => advice.value?.live_intel);
const companion = location.hash === '#/pc-companion';
const hud = computed(() => companion ? advice.value?.pc_hud : undefined);
const wheel = computed(() => {
    const frame = advice.value?.pc_hud;
    return state.value?.phase === 'carousel' && state.value.stage === advice.value?.stage
        && frame?.mode === 'carousel' ? frame.panel : undefined;
});
const ranks = ['首选', '次选', '保底'];
const turn = computed(() => intel.value?.turn);
const itemSteps = computed(() => (advice.value?.item_plan ?? [])
    .filter(p => p.ready || p.action === '备料').sort((a,b) => Number(b.ready) - Number(a.ready)).slice(0, 3));
const augments = computed(() => {
    const offer = intel.value?.augment_offer;
    const choices = [...(advice.value?.augments ?? [])];
    if (choices.length !== 3 || !choices.some(c => c.best)) return choices;
    const score = (c: typeof choices[number]) => offer?.slots.find(s => s.index === c.index)?.score ?? c.score;
    return choices.sort((a,b) => Number(b.best) - Number(a.best) || score(b) - score(a) || a.index - b.index);
});
watch(() => [state.value?.stage, state.value?.phase].join('/'), () => {
    if (body.value && ['planning', 'augment', 'carousel'].includes(state.value?.phase ?? '')) body.value.scrollTop = 0;
}, { flush: 'post' });
const marks = computed(() => new Map((hud.value?.shop ?? [])
    .filter(mark => state.value?.shop[mark.slot]?.name === mark.name).map(mark => [mark.slot, mark])));
const purchases = computed(() => state.value?.shop_open && advice.value?.stage === state.value?.stage
    && advice.value?.phase === state.value?.phase
    ? (advice.value?.buys ?? []).filter(buy => state.value?.shop[buy.slot]?.name === buy.name)
    : []);
const shopHint = computed(() => {
    const game = state.value;
    if (!game?.shop_open || !game.shop.some(Boolean)) return '等待识别商店';
    if (game.stage !== advice.value?.stage || game.phase !== advice.value?.phase) return '正在更新本回合建议';
    if (game.gold == null) return '金币识别中，暂不建议购买';
    if (game.gold === 0) return '金币不足，先留钱';
    if (!advice.value?.target) return '等待可用阵容';
    const wanted = advice.value.comps[0]?.roster?.filter(h => !h.owned).map(h => h.name) ?? [];
    const hits = game.shop.filter(slot => slot && wanted.includes(slot.name));
    if (hits.length) return '目标卡 ' + hits.map(slot => slot?.name).join('、') + ' · 请检查金币和备战席空位';
    return '本次商店暂无优先买入项，先留钱';
});
const locks = { locked: '已死锁', flex: '可摇摆', unknown: '死锁度待确认' } as const;
const previewOpen = ref(false);
const preview = ref<{ image: string; regions: Record<string, [number, number, number, number]> } | null>(null);
const labelName = ref('');
const pendingLabel = ref<{ zone: 'board' | 'bench'; index: number; frame: number } | null>(null);
const heroNames = computed(() => Object.keys(app.status?.hero_costs || {}));
const phaseLabels: Record<string, string> = {
    planning: '备战', combat: '战斗', augment: '强化选择', carousel: '选秀', pve: '野怪', spectate: '查看对手',
};
const canAsk = computed(() => !!state.value?.stage && state.value.phase !== 'spectate' && !!intel.value
    && state.value.stage === advice.value?.stage);
async function lock(id: string) {
    try { await call('lock_comp_for_game', app.status?.lock?.id === id ? '' : id); }
    catch { /* call presents the error */ }
}
async function toggleHud() {
    try { await call('pc_hud', !app.status?.hud.overlay); }
    catch { /* call presents the error */ }
}
async function toggleRolldown(enabled: boolean) {
    try { await call('pc_rolldown', enabled); }
    catch { /* call presents the error */ }
}
async function setRankMode(event: Event) {
    const scoring_mode = (event.target as HTMLSelectElement).value;
    try { await call('pc_risk_mode', scoring_mode); }
    catch { /* call presents the error */ }
}
function positionStyle(x: number, y: number) {
    const inside = (value: number) => Math.min(95, Math.max(5, value * 100));
    return { left: `${inside((x - .181) / .715)}%`, top: `${inside((y - .234) / .555)}%` };
}
async function hideCompanion() {
    try { await call('pc_companion', false); }
    catch { /* call presents the error */ }
}
async function resetCompanion() {
    try { await call('pc_companion_reset'); }
    catch { /* call presents the error */ }
}
async function toggleKeys() {
    try { await call('pc_hotkeys', !app.status?.pc_hotkeys); }
    catch { /* call presents the error */ }
}

async function calibrate() {
    try {
        preview.value = await call<NonNullable<typeof preview.value>>('pc_calibrate_preview');
        previewOpen.value = true;
    }
    catch { /* call presents the error */ }
}

function previewClosed() {
    previewOpen.value = false;
    preview.value = null;
}

async function labelUnit() {
    const target = pendingLabel.value;
    if (!target || !labelName.value.trim()) return;
    try {
        await call('pc_label_unit', target.zone, target.index, target.frame, labelName.value.trim());
        pendingLabel.value = null;
        labelName.value = '';
    }
    catch { /* call presents the error */ }
}
async function selectLabel(zone: 'board' | 'bench', index: number, frame: number) {
    try {
        await call('pc_label_unit', zone, index, frame);
        pendingLabel.value = { zone, index, frame };
        labelName.value = '';
    }
    catch { /* call presents the error */ }
}
</script>

<template>
  <div class="pc-coach" :class="{ companion }">
    <div ref="body" class="pc-body">
    <div v-if="companion && hud?.mode !== 'roll_down_minimal'" class="companion-title">
      <div class="companion-drag pywebview-drag-region" title="按住拖动面板">
        <span class="drag-grip" aria-hidden="true">⋮⋮</span>
        <strong>弈策伴随面板</strong>
      </div>
      <div class="companion-actions">
        <UButton v-if="state?.phase === 'planning'" size="sm" @click="toggleRolldown(true)">大 D</UButton>
        <UButton size="sm" title="恢复自动贴在游戏窗口旁" @click="resetCompanion">复位</UButton>
        <UButton size="sm" @click="hideCompanion">隐藏</UButton>
      </div>
    </div>
    <UEmpty v-if="!running" :icon="ScanEye" title="助手已停止" description="进局后点右上角「启动助手」，查看识别结果和本地建议。">
      <template #action><UButton size="sm" @click="calibrate">检查识别区域</UButton></template>
    </UEmpty>
    <UEmpty v-else-if="!state?.stage" :icon="ScanEye" title="等待对局画面"
            :description="state?.capture?.message || '保持游戏窗口可见。进入对局后会自动读回合和商店。'" />
    <template v-else>
      <section v-if="hud?.mode === 'roll_down_minimal'" class="coach-card rolldown" :class="{ 'stop-met': hud.panel.stop_met }">
        <div v-if="companion" class="companion-drag-row">
          <div class="companion-drag compact pywebview-drag-region" title="按住拖动面板">
            <span class="drag-grip" aria-hidden="true">⋮⋮</span>
            <span class="subtle">拖动面板</span>
          </div>
          <UButton size="sm" @click="resetCompanion">复位</UButton>
        </div>
        <h2>{{ hud.title }}</h2>
        <div class="roll-footer">
          <strong class="roll-gold"><MetricValue :value="hud.panel.gold" /> 金</strong>
          <span class="subtle">{{ Math.ceil(hud.panel.idle_remaining_ms / 1000) }} 秒后复位</span>
          <UButton size="sm" @click="toggleRolldown(false)">退出极简</UButton>
        </div>
        <div class="shop-legend"><span class="core-label">金 必拿</span><span class="flex-label">蓝 平替</span><span class="deny-label">红 卡三星</span></div>
      </section>
      <section v-else-if="wheel" class="coach-card priority">
        <h2>选秀 · 当前识别</h2>
        <p class="subtle">{{ state.hp != null ? '当前血量 ' + state.hp : '本轮血量未确认' }}</p>
        <article v-for="(choice, index) in wheel.choices" :key="choice.hero_id + ':' + choice.item_id" class="pick">
          <strong>{{ ranks[index] }} · {{ choice.item }}<template v-if="choice.hero"> ＋ {{ choice.hero }}</template></strong>
          <p>{{ choice.reason }}<span v-if="!choice.hero" class="subtle"> · 仅识别到装备</span></p>
        </article>
        <p v-if="!wheel.choices.length" class="subtle">暂未确认轮盘目标，请对照下方清单手动找装备。</p>
      </section>
      <template v-if="!wheel && hud?.mode !== 'roll_down_minimal'">
        <section v-if="state.phase === 'augment'" class="coach-card priority">
          <h2>强化符文</h2>
          <p v-if="advice?.augments.length" class="third-line">{{ intel?.augment_offer?.headline || advice?.headline }}</p>
          <p v-if="!advice?.augments.length" class="subtle">正在识别强化选项…</p>
          <div v-for="(choice, pos) in augments" :key="choice.index" class="augment-row">
            <strong>第 {{ choice.index + 1 }} 格 · {{ choice.name }}</strong>
            <UBadge v-if="!choice.best && augments.some(c => c.best) && !intel?.augment_offer?.reroll_order.includes(choice.index)">{{ ranks[pos] }}</UBadge>
            <UBadge v-if="intel?.augment_offer?.reroll_order.includes(choice.index)">建议刷新</UBadge>
            <UBadge v-else-if="choice.best" tone="blue">{{ intel?.augment_offer?.reroll_order.length ? '优先保留' : '首选' }}</UBadge>
            <p>{{ choice.reason }}</p>
            <details v-if="intel?.augment_stats.some(row => row.name === choice.name)">
              <summary>查看样本</summary>
            <p v-for="row in (intel?.augment_stats || []).filter(sample => sample.name === choice.name)"
               :key="row.source + row.stage + row.comp_id" class="subtle">
              {{ row.source === 'maomi' ? '猫咪 TFT' : 'DataJ' }} · {{ row.stage === 'all' ? '全阶段' : row.stage }}
              · {{ row.comp_id ? '阵容内' : row.cohort }} · {{ row.sample_count }} 样本
              · 均名 {{ decimal(row.avg_placement) }} · 前四 {{ rate(row.top4_rate) }} · 登顶 {{ rate(row.first_place_rate) }}
            </p>
            </details>
          </div>
        </section>
      <div class="round-summary">
        <strong>{{ state.stage }} · {{ phaseLabels[state.phase] || '识别中' }}</strong>
        <span>金币 <MetricValue :value="state.gold" /></span>
        <span>等级 <MetricValue :value="state.level" /></span>
        <span>血量 <MetricValue :value="state.hp" /></span>
        <span v-if="state.timer != null && state.phase === 'planning'" :class="{ urgent: state.timer <= 5 }">{{ state.timer }} 秒</span>
      </div>
      <section v-if="hud?.mode === 'finals_positioning'" class="coach-card finals">
        <h2>{{ hud.title }}</h2>
        <p>{{ hud.panel.position_hint }}<span v-if="hud.panel.mirror"> · 可能遇到镜像</span></p>
        <p v-if="hud.panel.deny.length" class="deny-label">卡三星 · {{ hud.panel.deny.join('、') }}</p>
        <details v-if="hud.panel.opponents.length"><summary>查看对手站位</summary>
        <article v-for="opponent in hud.panel.opponents" :key="opponent.key" class="opponent-row">
          <strong><span v-if="opponent.seat">{{ opponent.seat }} 号 · </span>{{ opponent.name }} <MetricValue :value="opponent.hp" /></strong>
          <span class="subtle">{{ opponent.candidate ? '下轮候选 · ' : '' }}{{ opponent.seen ? `${opponent.seen} 观察` : '待观察' }}</span>
          <div v-if="opponent.positions.length" class="position-preview" aria-label="最近识别的对手站位">
            <span v-for="(unit, index) in opponent.positions" :key="index" :style="positionStyle(unit.x, unit.y)"
                  :title="`${unit.name} ${unit.star}星`">{{ unit.name.slice(0, 2) }}</span>
          </div>
          <p v-if="opponent.board">{{ opponent.board }}</p>
          <p v-if="opponent.inference" class="subtle">AI 路线 · {{ opponent.inference.route }} · {{ locks[opponent.inference.lock] }}</p>
          <p v-if="opponent.inference?.evidence" class="subtle">{{ opponent.inference.evidence }}</p>
        </article>
        </details>
      </section>
      <section v-if="turn" class="coach-card priority">
        <div class="turn-heading"><span>本回合</span><strong>{{ advice?.locked ? '已锁定 · ' : '' }}{{ advice?.target?.name || '待选阵容' }}</strong></div>
        <strong class="turn-action">{{ turn.hint }}</strong>
        <p v-if="purchases.length">买完{{ purchases.length > 1 ? `这 ${purchases.length} 张` : '这张' }}后 · {{ turn.action }}</p>
        <p class="subtle">{{ turn.detail }}</p>
        <p v-if="advice?.selection?.notice" class="third-line">{{ advice.selection.notice }}</p>
        <p v-if="turn.warning" class="third-line">{{ turn.warning }}</p>
        <p v-if="advice?.switch_reason" class="third-line">转阵参考 · {{ advice.switch_reason }}</p>
        <p v-if="hud?.mode === 'normal_econ' && hud.panel.third_line" class="subtle">{{ hud.panel.third_line }}</p>
      </section>
      <p v-if="state.phase === 'spectate'" class="subtle">正在查看对手，已保留自己的阵容方向。</p>
      <section v-if="state.phase === 'planning' || state.phase === 'combat' || state.phase === 'pve'" class="coach-card">
        <h2>买棋建议 <span v-if="purchases.length" class="subtle">共 {{ purchases.reduce((sum, buy) => sum + buy.cost, 0) }} 金</span></h2>
        <template v-if="purchases.length">
          <div v-for="buy in purchases" :key="buy.slot" class="step">
            <b class="slot">第 {{ buy.slot + 1 }} 格</b>
            <div><strong>{{ buy.name }} · {{ buy.cost }} 金</strong><p class="subtle">{{ buy.reason }}</p></div>
          </div>
        </template>
        <p v-else class="subtle">{{ shopHint }}</p>
      </section>
      <section v-if="turn" class="coach-card">
        <h2>上阵与留牌</h2>
        <p>{{ turn.board }}</p>
      </section>
      <section v-if="state.phase === 'planning'" class="coach-card">
        <h2>装备安排</h2>
        <div v-for="step in itemSteps" :key="step.key" class="step">
          <UBadge :tone="step.ready ? 'green' : 'gray'">{{ step.action }}</UBadge>
          <div>
            <strong>{{ step.item }}</strong>
            <p v-if="step.ready">{{ step.action === '合成' ? step.components.join(' + ') + ' → ' : '' }}{{ step.current_unit?.label || step.give_to }}</p>
            <p v-else>留 {{ step.assets.map(a => a.name).join('、') }} · 缺 {{ step.missing.join('、') }}</p>
            <small v-if="step.final_to && step.final_to !== step.give_to" class="subtle">最终给 {{ step.final_to }}</small>
          </div>
        </div>
        <p v-if="!itemSteps.length" class="subtle">{{ advice?.item_plan[0]?.reason || '等待装备信息' }}</p>
        <details><summary>装备栏与完整方案</summary>
          <p v-if="state.item_bench.length">装备栏 · {{ state.item_bench.map(item => !item.name || item.name.startsWith('?') ? '未识别' : item.name).join('、') }}</p>
          <ItemAssignments :plans="advice?.item_plan ?? []" :recommendations="advice?.items ?? []"
                           :target-name="advice?.target?.name ?? ''" />
        </details>
      </section>
      </template>
      <section v-if="intel?.carousel_list?.length && hud?.mode !== 'roll_down_minimal'" class="coach-card">
        <h2>{{ wheel ? '抢装清单 · 以场上为准' : '下回合选秀 · 提前准备' }}</h2>
        <article v-for="(pick, index) in intel.carousel_list" :key="pick.item" class="pick">
          <strong>{{ ranks[index] }} · {{ pick.item }}</strong>
          <p class="subtle">{{ pick.reason }}</p>
        </article>
      </section>
      <template v-if="!wheel && hud?.mode !== 'roll_down_minimal'">
      <section v-if="state.phase !== 'spectate' && state.phase !== 'augment'" class="coach-card">
        <h2>入门变阵 · {{ intel?.builds?.[0]?.level || state.level || '待识别' }} 人口</h2>
        <p v-if="advice?.target">{{ advice.target.name }}</p>
        <p v-if="!intel?.builds?.length" class="subtle">{{ state.level ? '等待阵容建议' : '等待识别人口' }}</p>
        <article v-for="build in intel?.builds" :key="build.rank">
          <p>{{ build.units.join('、') }}</p>
          <p v-if="build.extras?.length" class="subtle">灵活补位 · {{ build.extras.join('、') }}</p>
          <p v-if="build.units.length < build.level" class="subtle">另有 {{ build.level - build.units.length }} 个自由位</p>
          <small class="subtle">{{ build.sample_count ? (build.sample_count < 50 ? '小样本参考' : 'DataJ') + ' · ' + build.sample_count + ' 局' : '按已有棋子和费用推算' }}
            · 已有 {{ build.owned.length }} 名<span v-if="build.avg_placement != null"> · 均名 {{ decimal(build.avg_placement) }}</span></small>
          <p v-if="build.units.some(n => !build.owned.includes(n))" class="subtle">待补 {{ build.units.filter(n => !build.owned.includes(n)).join('、') }}</p>
        </article>
      </section>
      <div class="coach-grid">
        <section class="coach-card">
          <h2>阵容</h2>
          <div v-for="comp in advice?.comps" :key="comp.id" class="comp-row">
            <details class="lineup">
              <summary><strong>{{ comp.name }}</strong> · 查看阵容</summary>
              <p class="subtle">{{ comp.traits?.join(' · ') }}</p>
              <div v-for="hero in comp.roster" :key="hero.name" class="member">
                <strong>{{ hero.role }} {{ hero.name }}</strong> · {{ hero.cost }} 费{{ hero.owned ? ' · 已有' : '' }}
                <p v-if="hero.items.length" class="subtle">{{ hero.items.join('、') }}</p>
              </div>
            </details>
            <p class="match-reasons">{{ comp.why.join(' · ') || '按当季均名参考' }}</p>
            <span class="subtle">均名 {{ decimal(comp.avg_placement) }} · 棋子羁绊 {{ (comp.fit * 100).toFixed(0) }}%</span>
            <UButton size="sm" :icon="Lock" @click="lock(comp.id)">{{ app.status?.lock?.id === comp.id ? '取消锁定' : '锁定' }}</UButton>
            <UButton size="sm" :disabled="watching || (!isWatched(comp.id) && watchIds.length >= 4)" @click="toggleWatch(comp.id)">
              {{ isWatched(comp.id) ? '取消关注' : '关注' }}
            </UButton>
          </div>
          <p v-if="!advice?.comps.length" class="subtle">等待当季阵容建议。</p>
        </section>
        <section class="coach-card">
          <h2>运营节奏</h2>
          <p v-if="state.xp">经验 {{ state.xp.join('/') }}</p>
          <p v-if="hud?.mode === 'normal_econ'">{{ hud.panel.vital }}</p>
          <details v-if="hud?.mode === 'normal_econ' && hud.panel.routes.length">
            <summary>比较当前可走路线</summary>
            <article v-for="route in hud.panel.routes" :key="route.label" class="opponent-row">
              <strong>{{ route.label }}</strong>
              <span v-if="route.cost != null" class="subtle">{{ route.cost }} 金</span>
              <p>{{ route.reason }}</p>
            </article>
          </details>
          <template v-if="companion">
            <p v-if="advice?.econ && !purchases.length && state.phase === 'planning'">{{ advice.econ.reason }}</p>
            <p v-for="note in advice?.notes" :key="note" class="subtle">{{ note }}</p>
          </template>
          <label class="rank-mode">名次效用
            <select class="control" :value="hud?.risk_mode ?? app.status?.scoring_mode ?? 'climb_master'" @change="setRankMode">
              <option value="climb_master">冲分</option>
              <option value="linear_avp">线性均名</option>
              <option value="tournament_top1">争取登顶</option>
            </select>
          </label>
          <article v-for="guide in intel?.tempo_profiles" :key="guide.source_id">
            <strong>{{ guide.name }}</strong>
            <p v-for="(line, label) in guide.notes" :key="label">{{ label }} · {{ line }}</p>
            <a :href="guide.source_url" target="_blank" rel="noreferrer">TapTap 攻略 · {{ guide.author }}</a>
          </article>
        </section>
      </div>
      <details v-if="state.shop_open" class="coach-card"><summary>商店与概率</summary>
      <p v-if="state.odds" class="subtle">商店档位概率 {{ state.odds.map(n=>`${n}%`).join(' · ') }}</p>
      <div v-if="state.shop_open" class="shop-row" aria-label="已识别商店">
        <span v-for="(slot, index) in state.shop" :key="index" :class="marks.get(index)?.kind">
          <small>{{ index + 1 }}</small>{{ slot?.name || '—' }}<small v-if="slot?.cost">{{ slot.cost }} 金</small>
          <small v-if="marks.has(index)" class="shop-mark">{{ marks.get(index)?.badge }}</small>
        </span>
      </div>
      </details>
      <section v-if="state.board.length || state.bench.length || state.board_presence?.length || state.inspecting_unit" class="coach-card">
        <h2>棋盘与备战席</h2>
        <div v-for="zone in (['board', 'bench'] as const)" :key="zone" class="shop-row">
          <small>{{ zone === 'board' ? '棋盘' : '备战席' }}</small>
          <template v-for="(unit, index) in state[zone]" :key="index">
            <span v-if="unit.known">{{ unit.name }} · {{ unit.star }} 星</span>
            <UButton v-else-if="state.phase === 'planning' && state.capture?.frame != null" size="sm"
                     @click="selectLabel(zone, index, state.capture.frame)">
              {{ index + 1 }} · 标注
            </UButton>
          </template>
        </div>
        <p v-if="state.board_presence?.length" class="subtle">
          专属羁绊确认上阵 · {{ [...new Set(state.board_presence.map(unit => unit.name))].join('、') }}
        </p>
        <p v-if="state.inspecting_unit" class="subtle">正在查看 {{ state.inspecting_unit }}</p>
        <form v-if="pendingLabel" class="ask" @submit.prevent="labelUnit">
          <input v-model="labelName" list="pc-unit-names" class="control" aria-label="确定的棋子名称" placeholder="选择你确认的棋子" />
          <datalist id="pc-unit-names"><option v-for="name in heroNames" :key="name" :value="name" /></datalist>
          <UButton type="submit">保存特征</UButton>
          <UButton type="button" @click="pendingLabel = null">取消</UButton>
        </form>
      </section>
      <details v-if="hud?.mode === 'normal_econ' && hud.panel.opponents.length" class="coach-card">
        <summary>对手 · {{ hud.panel.opponents.length }} 家</summary>
        <article v-for="opponent in hud.panel.opponents" :key="opponent.key" class="opponent-row">
          <strong><span v-if="opponent.seat">{{ opponent.seat }} 号 · </span>{{ opponent.name }} <MetricValue :value="opponent.hp" /></strong>
          <span class="subtle">{{ opponent.candidate ? '下轮候选 · ' : '' }}{{ opponent.seen ? `${opponent.seen} 观察` : '待观察' }}</span>
          <p v-if="opponent.board">{{ opponent.board }}</p>
          <p v-if="opponent.board_label" class="subtle">现阵 · {{ opponent.board_label }}</p>
          <p v-if="opponent.inference" class="subtle">AI 路线 · {{ opponent.inference.route }} · {{ locks[opponent.inference.lock] }}</p>
          <p v-else-if="opponent.seen" class="subtle">路线待推断</p>
          <p v-if="opponent.inference?.evidence" class="subtle">{{ opponent.inference.evidence }}</p>
          <p v-if="opponent.inference?.contested.length" class="subtle">争抢 {{ opponent.inference.contested.join('、') }}</p>
        </article>
      </details>
      <div class="round-summary tools">
        <span class="subtle">补丁 {{ intel?.patch ?? app.status?.game_version ?? '—' }}</span>
        <span v-if="replaying" class="subtle">局势回放</span>
        <template v-else>
          <UButton size="sm" :aria-pressed="app.status?.hud.overlay ?? false" @click="toggleHud">游戏 HUD</UButton>
          <UButton v-if="!companion" size="sm" title="F8 对话 · F9 HUD · F10 锁阵"
                   :aria-pressed="app.status?.pc_hotkeys ?? false" @click="toggleKeys">F8 / F9 / F10</UButton>
          <UButton v-if="!companion" size="sm" @click="calibrate">检查识别区域</UButton>
        </template>

      </div>
      <p v-if="state.capture?.ocr_ms != null" class="subtle telemetry">
        {{ state.capture.client?.join(' × ') }} · 取帧 {{ state.capture.capture_ms }} ms · OCR {{ state.capture.ocr_ms }} ms · 规则 {{ state.capture.advice_ms ?? '—' }} ms
        <span v-if="state.capture.performance"> · 助手进程 CPU {{ state.capture.performance.cpu_pct }}% · {{ state.capture.performance.rss_mib ?? '—' }} MiB</span>
      </p>
      </template>
    </template>
    </div>
    <PcChatPanel v-if="running && !replaying" :active="canAsk" :companion="companion"
                 :quiet="hud?.mode === 'roll_down_minimal'" :finals="hud?.mode === 'finals_positioning'" />
    <USheet :model-value="previewOpen" title="识别区域" :width="920" @update:model-value="previewClosed">
      <div v-if="preview" class="roi-preview">
        <img :src="preview.image" alt="当前游戏窗口和识别区域" />
        <span v-for="(region, key) in preview.regions" :key="key"
              :style="{left: region[0] * 100 + '%', top: region[1] * 100 + '%', width: region[2] * 100 + '%', height: region[3] * 100 + '%'}">
          {{ key }}
        </span>
      </div>
    </USheet>
  </div>
</template>

<style scoped>
.pc-coach { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.pc-body { grid-auto-rows: max-content; grid-template-columns: minmax(0, 1fr); overflow: auto; min-height: 0; flex: 1 1 auto; padding: var(--space-5); display: grid; align-content: start; gap: var(--space-3); }
:global(.pc-companion-window #app) { height: 100vh; }
.companion .pc-body { padding: 8px; min-width: 0; gap: 8px; }
.companion .companion-title { position: sticky; top: -8px; z-index: 3; background: var(--surface); padding: 6px 0; }
.companion .round-summary { padding: 8px 10px; gap: 5px 10px; }
.companion .round-summary strong { font-size: var(--font-sm); }
.companion .coach-card { padding: 10px 12px; gap: 6px; font-size: var(--font-sm); }
.companion .companion-drag { font-size: var(--font-sm); }
.coach-card { overflow-wrap: anywhere; grid-template-columns: minmax(0, 1fr); }
.coach-card summary { cursor: pointer; color: var(--secondary); font-size: var(--font-sm); }
.turn-heading { display: flex; align-items: baseline; gap: 10px; color: var(--secondary); }
.turn-heading strong { color: var(--accent); }
.turn-action { font-size: var(--font-lg); color: var(--text); }
.round-summary .urgent { color: var(--red-text); font-weight: 700; }
.step { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 9px; align-items: start; }
.step + .step { border-top: 1px solid var(--separator); padding-top: 6px; }
.slot { color: var(--gold); background: var(--surface-raised); padding: 4px 8px; border-radius: var(--radius-sm); }
details.coach-card:not([open]) { display: block; }
.companion .coach-card :deep(.item-assignments) { padding: 6px 0; max-height: none; }

.companion .coach-grid { grid-template-columns: minmax(0, 1fr); }
.companion-title { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); padding-bottom: 2px; }
.companion-drag { display: flex; align-items: center; gap: var(--space-2); flex: 1 1 auto; min-width: 0; cursor: move; user-select: none; touch-action: none; }
.companion-drag.compact { width: auto; cursor: move; }
.companion-drag-row { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); cursor: move; }
.drag-grip { color: var(--accent); font-size: var(--font-xs); letter-spacing: -2px; }
.companion-actions { display: flex; align-items: center; gap: var(--space-1); flex: 0 0 auto; }
.round-summary, .shop-row, .ask, .comp-row { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-3); }
.round-summary {
  padding: 12px 14px;
  border: 1px solid var(--separator);
  border-radius: var(--radius-lg);
  background: linear-gradient(135deg, var(--accent-soft), transparent 55%), linear-gradient(180deg, var(--surface-raised), var(--surface));
  box-shadow: var(--shadow-card);
}
.round-summary strong { font-size: var(--font-lg); color: var(--text); letter-spacing: .04em; }
.round-summary > span { color: var(--secondary); font-size: var(--font-sm); }
.shop-row > span {
  flex: 1 0 92px;
  padding: 8px 10px;
  background: var(--surface-raised);
  border: 1px solid var(--separator);
  border-radius: var(--radius-sm);
  box-shadow: var(--shadow-control);
  display: flex;
  align-items: center;
  gap: var(--space-2);
  transition: border-color var(--duration-fast) var(--ease);
}
.shop-row > span:hover { border-color: var(--tertiary); }
.shop-row > span.gold_core { border-color: var(--gold); }
.shop-row > span.blue_flex { border-color: var(--blue-text); }
.shop-row > span.red_deny { border-color: var(--red); }
.shop-row > span .shop-mark { margin-inline-start: auto; }
.coach-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-3); }
.coach-card {
  position: relative;
  border: 1px solid var(--separator);
  border-radius: var(--radius-lg);
  background: linear-gradient(180deg, var(--surface-raised), var(--surface));
  padding: var(--space-4);
  display: grid;
  align-content: start;
  gap: var(--space-2);
  box-shadow: var(--shadow-card);
  overflow: hidden;
}
.coach-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, var(--accent), rgba(242, 193, 78, .45) 45%, transparent 80%);
  opacity: .6;
  pointer-events: none;
}
.pick { padding-block: var(--space-1); }
.pick:first-of-type strong { color: var(--gold); }
.pick + .pick { border-top: 1px solid var(--separator); }
.priority { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent-soft), var(--shadow-card); }
.rolldown { border-color: rgba(242, 193, 78, .55); }
.rolldown.stop-met { border-color: var(--green); }
.roll-footer, .shop-legend, .rank-mode { display: flex; align-items: center; gap: var(--space-3); flex-wrap: wrap; }
.roll-footer button { margin-inline-start: auto; }
.roll-gold { font-variant-numeric: tabular-nums; }
.shop-legend { font-size: var(--font-xs); }
.core-label, .third-line { color: var(--gold); }
.flex-label, .unlock-tip { color: var(--blue-text); }
.deny-label { color: var(--red-text); }
.opponent-row { display: grid; grid-template-columns: 1fr auto; gap: var(--space-1) var(--space-2); padding: var(--space-2) 0; border-top: 1px solid var(--separator); }
.opponent-row > p, .position-preview { grid-column: 1 / -1; }
.position-preview {
  position: relative;
  height: 96px;
  border: 1px solid var(--separator);
  border-radius: var(--radius-sm);
  background-color: var(--canvas);
  background-image: linear-gradient(var(--grid-line) 1px, transparent 1px), linear-gradient(90deg, var(--grid-line) 1px, transparent 1px);
  background-size: 16px 16px;
}
.position-preview span { position: absolute; transform: translate(-50%, -50%); padding: 1px 4px; border: 1px solid var(--accent); border-radius: 4px; background: var(--accent-soft); color: var(--text); font-size: 10px; }
.coach-card h2 {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--font-sm);
  font-weight: 700;
  letter-spacing: .06em;
}
.coach-card h2::before {
  content: '';
  width: 3px;
  height: 12px;
  flex-shrink: 0;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--accent), var(--gold));
}
.rolldown h2 { font-size: var(--font-lg); color: var(--gold); }
.rolldown.stop-met h2 { color: var(--green); }
.coach-card p, .coach-card ul { margin: 0; line-height: 1.55; }
.coach-card ul { padding-inline-start: var(--space-4); }
.lineup, .match-reasons { flex: 1 0 100%; overflow-wrap: anywhere; }
.lineup summary { cursor: pointer; color: var(--accent); padding-block: 4px; }
.member { padding-block: 4px; border-top: 1px solid var(--separator); }
.comp-row { gap: var(--space-2); }
.comp-row, .augment-row { padding: var(--space-2) 0; border-bottom: 1px solid var(--separator); }
.augment-row .u-badge { margin-inline-start: var(--space-2); }
.subtle, .shop-row small { color: var(--secondary); font-size: var(--font-xs); }
.ask input { flex: 1 1 220px; }
.telemetry { margin: 0; font-family: var(--font-mono); font-size: 10px; }
.companion .coach-card, .companion .round-summary { border-radius: var(--radius-md); }
.companion .coach-card { padding: 12px 14px; }
.roi-preview { position: relative; margin: var(--space-2); }
.roi-preview img { display: block; width: 100%; border-radius: var(--radius-sm); }
.roi-preview span { position: absolute; border: 1px solid #73d8ff; color: #abf0ff; text-shadow: 0 1px 2px #000; font-size: 10px; overflow: hidden; }
</style>
