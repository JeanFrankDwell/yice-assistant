"""Visible carousel targets and a separate shopping list for incomplete observations."""
from __future__ import annotations

from collections import Counter

from jccassistant.engine.items import equipment_catalog_matches, equipment_item, held
from jccassistant.engine.scout import round_index


def recent_plan(state, previous):
    if previous:
        current, last = round_index(state.stage), round_index(previous[0].stage)
        if current and last and 0 <= current - last <= 1:
            return previous
    return None


def _needs(db, previous, hp=None):
    """Rank specific items by id. Only the planner can confirm a one-part completion."""
    scores = {}

    def add(item_id, score, reason):
        if item_id in db.items and (item_id not in scores or score > scores[item_id][0]):
            scores[item_id] = score, reason

    if previous:
        own, advice = previous
        hp = own.hp if hp is None else hp
        danger = hp is not None and hp < 40
        for plan in advice.item_plan:
            profile = db.equipment_profiles.get(plan.get('item_id'))
            if plan['action'] == '备料' and profile and profile.patch == db.game_version:
                for part in plan['missing_ids']:
                    if part in profile.recipe_ids:
                        add(part, 110 if danger else 90, f"补齐{plan['item']}的配方")
        target = getattr(advice, 'target', None)
        if target:
            inventory = held(own, db)
            completed = Counter(inventory.completed)
            by_name = {item.name: item for item in db.items.values()}
            # Each alternative is evaluated independently against unequipped parts.
            available = Counter(item.id for entry in own.item_bench
                                if (item := equipment_item(entry, db, by_name)) and not item.recipe
                                and equipment_catalog_matches(own, db))
            for hero in sorted(target.comp.heroes, key=lambda h: -h.weight):
                for name in hero.items:
                    if completed[name]:
                        completed[name] -= 1
                        continue
                    item = by_name.get(name)
                    if not item:
                        continue
                    score = 40 + hero.weight * 5
                    missing = Counter(item.recipe) - available
                    if item.recipe and not missing:
                        continue
                    add(item.id, score + (65 if danger else 25), f'{hero.name}的目标成装')
                    for part in missing:
                        if len(item.recipe) == 2 and sum(missing.values()) == 1:
                            add(part, score + 25, f'可改合{name}给{hero.name}')
                        else:
                            add(part, score, f'为{hero.name}准备{name}')
            for item in db.items.values():
                if item.trait_name and item.trait_name in target.comp.traits[:3]:
                    add(item.id, 62, f'补{item.trait_name}羁绊')
    return scores


def carousel_list(db, previous, hp=None):
    """Pre-round shopping list, never evidence that an item is on the wheel."""
    scores = _needs(db, previous, hp)
    basics = {item.id for item in db.items.values() if item.kind in ('基础装备', '基础', '散件', 'component', 'basic')}
    usage = Counter(part for profile in db.equipment_profiles.values() if profile.patch == db.game_version
                    for part in dict.fromkeys(profile.recipe_ids) if part in basics)
    for part, count in usage.most_common():
        scores.setdefault(part, (1, f'通用备选，可合成 {count} 种装备'))
    ranked = sorted(scores, key=lambda key: -scores[key][0])
    return [{'item': db.items[key].name, 'reason': scores[key][1]} for key in ranked if key in basics][:3]


def carousel_choices(state, db, previous):
    if not equipment_catalog_matches(state, db):
        return []
    previous = recent_plan(state, previous)
    hp = state.hp if state.hp is not None else previous[0].hp if previous else None
    danger = hp is not None and hp < 40
    scores = _needs(db, previous, hp)
    owned, core, deny = {}, set(), {}
    if previous:
        own, advice = previous
        if not own.units_stale:
            owned = own.owned_copies()
        if advice.round_plan:
            core.update(advice.round_plan.core)
            deny = advice.round_plan.deny
        if getattr(advice, 'target', None):
            core.update(h.name for h in advice.target.comp.heroes if h.is_core or h.is_carry or h.is_subcarry)

    ranked = {}
    for target in state.carousel_targets:
        hero = db.heroes.get(target.hero_id)
        item = db.items.get(target.item_id)
        if not item or (target.hero_id and (not hero or not hero.in_pool)):
            continue
        name = hero.name if hero else ''
        upgrade = name in core and owned.get(name) in (2, 5, 8)
        score, reason = scores.get(item.id, (0, '备选装备，按需拿取'))
        priority = '装优先' if score else '备选'
        if danger and len(item.recipe) == 2:
            score += 45
            reason = '低血量优先成装' + ('，' + reason if priority == '装优先' else '')
            priority = '装优先'
        if upgrade:
            score += 100
            reason = '核心差一张升星' + ('，' + reason if score > 100 else '')
            if priority == '备选':
                priority = '人优先'
        elif name in core:
            score += 35
            if priority == '备选':
                priority, reason = '人优先', '当前阵容核心'
        elif name in deny:
            score += 10
            priority = '卡对手'
            reason = deny[name] + ('，' + reason if score > 10 else '')
        if hero and not score:
            reason = f'{hero.cost} 费棋子，可卖出回收金币'
        row = dict(priority=priority, hero_id=target.hero_id, item_id=item.id,
                   hero=name, item=item.name, reason=reason)
        ranked[target.hero_id, item.id] = (score, hero.cost if hero else 0, row)
    return [row for _, _, row in sorted(ranked.values(), key=lambda r: (-r[0], -r[1], r[2]['item_id'],
                                                                         r[2]['hero_id']))[:3]]
