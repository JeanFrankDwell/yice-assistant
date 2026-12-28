"""Turn-by-turn guidance for the PC panel. No game input is generated."""
from __future__ import annotations

from collections import Counter

from jccassistant.core.models import Phase
from jccassistant.engine.economy import EconAction


def _board_move(state, advice, db):
    """Suggest at most one change. Refresh after the user moves a piece."""
    if not state.board_count or state.board_count[0] != len(state.board):
        return '棋盘人数未确认，暂不换人'
    if any(not u.known or not db.hero(u.name) for u in state.units):
        return '有未识别棋子，暂不换人'
    if state.units_stale:
        return '等待棋盘更新，暂不换人'
    size, capacity = state.board_count
    if size > capacity or not capacity:
        return '等待确认上场人数'
    lineup = {u.name for u in state.board}
    current = {h.name: h.weight for h in advice.target.comp.heroes} if advice.target else {}
    builds = advice.live_intel.get('builds', [])
    transition = set(builds[0]['units']) if builds and builds[0]['sample_count'] >= 50 else set()
    protected = set(current) | transition | {p.get('give_to') for p in advice.item_plan if p.get('ready')}
    if advice.round_plan:
        protected.update(advice.round_plan.flex)
    on_hold = list(dict.fromkeys(u.name for u in state.bench if u.name in protected))

    def traits(names):
        return Counter(t for name in names for t in set(db.hero(name).traits))

    base = traits(lineup)
    before = base.copy()
    # Preserve visible extra trait counts from emblems and other bonuses.
    for t in state.traits:
        if t.count is not None:
            before[t.name] = max(before[t.name], t.count)
    changes = []
    for unit in state.bench:
        if unit.name in lineup:
            continue
        for old in ([None] if size < capacity else state.board):
            if old and (old.items or old.star >= 2 or old.name in protected or
                        unit.name not in protected or unit.star < old.star):
                continue
            names = {u.name for u in state.board if u is not old} | {unit.name}
            after = before.copy()
            after.subtract(base)
            after.update(traits(names))
            delta = {name: trait.tier_of(count) - trait.tier_of(before[name])
                     for name, count in after.items() if (trait := db.trait(name))}
            if any(d < 0 for d in delta.values()):
                continue
            activated = sorted(f'{after[name]}{name}' for name, d in delta.items() if d > 0)
            if old and not activated and unit.star == old.star and db.hero(unit.name).cost <= db.hero(old.name).cost:
                continue
            weight = current.get(unit.name, 0)
            rank = (len(activated), unit.star, weight, unit.name in transition, db.hero(unit.name).cost)
            action = f'上 {unit.name}' + (f'，换下 {old.name}' if old else '，补空位')
            reason = '、'.join(activated) if activated else ('目标阵容' if weight else '过渡补强')
            changes.append((rank, action + ' · ' + reason))
    if changes:
        return max(changes)[1]
    if size < capacity:
        return f'还有 {capacity - size} 个空位，优先补上场人数'
    return '保留当前阵容' + (' · 留 ' + '、'.join(on_hold[:3]) if on_hold else '，暂不换人')


def _upgrades(state, advice):
    if state.units_stale:
        return set()
    singles = Counter(u.name for u in state.units if u.known and u.star == 1)
    purchases = Counter(b.name for b in advice.buys)
    return {name for name, n in purchases.items() if singles[name] + n >= 3}


def _budget(state, advice, rules, upgrades):
    econ = advice.econ
    if state.gold is None or not econ:
        return '等待金币或阵容确认', ''
    spent = sum(b.cost for b in advice.buys)
    left = max(0, state.gold - spent)
    prefix = f'买棋后余 {left} 金' if spent else f'当前 {left} 金'
    free = max(0, left - econ.keep_gold)
    if econ.action == EconAction.LEVEL:
        cost = state.xp_cost or rules.xp_cost
        count = min(econ.xp_buys, free // cost)
        if count:
            return f'买 {count} 次经验', f'{prefix} · 花 {count * cost} 金，余 {left - count * cost} 金'
        return '暂缓升级', f'{prefix} · 留钱目标 {econ.keep_gold} 金'
    if econ.action in (EconAction.ROLL, EconAction.ALL_IN):
        cost = state.refresh_cost if state.refresh_cost is not None else rules.refresh_cost
        stops = advice.round_plan.stop_targets if advice.round_plan else ()
        if stops and upgrades:
            hit = next((name for name in stops if name in upgrades), None)
            if hit:
                return '暂停搜牌', f'{prefix} · 确认{hit}升星后再评估'
        if cost == 0:
            return '先用免费刷新', prefix + ' · 刷新后重算'
        count = min(free, econ.roll_budget) // cost
        if not count:
            return '暂停搜牌', f'{prefix} · 留钱目标 {econ.keep_gold} 金'
        goal = ' · ' + '、'.join(stops[:2]) + ('任一二星就停' if len(stops) > 1 else '二星就停') if stops else ''
        return f'最多搜 {count} 次 · 留 {econ.keep_gold} 金', prefix + goal
    if econ.action == EconAction.SAVE:
        goal = min(50, (left // 10 + 1) * 10)
        return '先存钱', prefix + (f' · 再存 {goal - left} 金多 1 利息' if left < goal else ' · 保持满利息')
    return '先看当前商店', econ.reason


def turn_plan(state, advice, rules, db):
    if state.phase != Phase.PLANNING or state.viewing:
        return None
    upgrades = _upgrades(state, advice)
    action, detail = _budget(state, advice, rules, upgrades)
    first = advice.buys[0] if advice.buys else None
    warning = []
    if state.hp is None:
        warning.append('血量未确认')
    if state.gold is None:
        warning.append('金币未确认')
    if not state.level:
        warning.append('等级未确认')
    if any(not i.get('name') or i['name'].startswith('?') for i in state.item_bench):
        warning.append('部分装备未识别')
    board = _board_move(state, advice, db)
    if not advice.target:
        board = '等待阵容确认'
    if upgrades and board.startswith('上 '):
        board = '先买棋，确认合成和备战席后再换人'
    return {'action': action, 'detail': detail, 'board': board,
            'hint': f'先买第 {first.slot + 1} 格 {first.name}' if first else action,
            'warning': ' · '.join(warning)}
