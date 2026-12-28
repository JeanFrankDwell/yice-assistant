from dataclasses import replace

from conftest import make_state
from jccassistant.context import AppContext
from jccassistant.core.models import GameState
from jccassistant.core.rules import load_rules
from jccassistant.core.settings import Settings
from jccassistant.data.models import Augment
from jccassistant.engine.comps import CompMatcher
from jccassistant.engine.pc_intel import current_builds
from jccassistant.engine.tracker import CompTracker
from jccassistant.modes.base import ModeSink
from jccassistant.modes.pc_assistant import PcAssistantMode
from jccassistant.webui.serialize import advice


def pc_mode(db):
    ctx = AppContext(Settings())
    ctx.db = db
    ctx.rules = load_rules('Mode19_S20')
    return PcAssistantMode(ctx, ModeSink())


def test_live_equipment_reranks_same_round_and_respects_lock(db):
    comp = db.comp('104')
    carry = replace(comp.heroes[0], items=('无尽之刃',))
    geared = replace(comp, heroes=[carry], avg_placement=4.3)
    strong = replace(comp, id='strong', heroes=[replace(carry, items=())], avg_placement=3.8)
    matcher = CompMatcher([strong, geared], db)
    tracker = CompTracker(live=True)
    state = GameState.from_dict(make_state(stage='5-1'))
    assert tracker.select(state, matcher, '')[0].comp == strong
    state.item_bench = [{'name': '暴风大剑'}] * 2
    matches = tracker.select(state, matcher, '')
    assert [m.comp for m in matches] == [geared, strong]
    assert '装备契合：无尽之刃' in matches[0].why
    assert tracker.select(state, matcher, strong.id)[0].comp == strong
    assert tracker.select(state, matcher, '', [strong.id])[0].comp == strong


def test_build_fallback_small_samples_and_version(db, monkeypatch):
    state = GameState.from_dict(make_state(level=2))
    target = CompMatcher([db.comp('104')]).match(state)[0]
    row = dict(people=2, rank=1, sample_count=10, win_rate=None,
               heroes=[dict(name='奥恩'), dict(name='绯红树怪')], details=dict(version=target.comp.game_version))
    monkeypatch.setattr(db, 'comp_builds', lambda _: [row])
    assert current_builds(state, target, db)[0]['sample_count'] == 10
    row['details']['version'] = 'old'
    assert current_builds(state, target, db)[0]['sample_count'] == 0


def test_companion_serializes_buys_roster_and_build(db):
    mode = pc_mode(db)
    shop = dict(open=True, slots=[None, dict(name='绯红树怪', cost=1), None, None, None])
    for gold in (30, 0, None):
        mode.publish(GameState.from_dict(make_state(shop=shop, gold=gold)))
        result = advice(mode.snapshot[2])
        assert result['comps'][0]['roster'][0]['name'] == '绯红树怪'
        assert result['live_intel']['builds'][0]['units']
        assert [b['slot'] for b in result['buys']] == ([1] if gold else [])


def test_augment_offer_uses_current_hp_and_gold(db):
    extra = Augment('other', '额外收入', 2, '获得金币')
    db.augments[extra.id] = db.augments_by_name[extra.name] = extra
    offers = [dict(name=n, slot=i) for i, n in enumerate(['存心失利', '飞升', extra.name])]
    picks = []
    for hp in (90, 20):
        mode = pc_mode(db)
        mode.publish(GameState.from_dict(make_state(stage='2-1', phase='augment', gold=5, hp=hp, augments=offers)))
        frame = advice(mode.snapshot[2])
        picks.append(frame['live_intel']['augment_pick'])
    assert picks[0] in ('存心失利', extra.name)
    assert picks[1] == '飞升'


def test_carousel_preview_and_item_only_refresh(db):
    mode = pc_mode(db)
    mode.publish(GameState.from_dict(make_state(stage='3-3', item_bench=[dict(name='暴风大剑')])))
    preview = mode.snapshot[2].live_intel['carousel_list']
    assert preview[0]['item'] == '暴风大剑'
    for targets in ([dict(hero_id='', item_id='1001')], []):
        mode.publish(GameState.from_dict(make_state(stage='3-4', phase='carousel', carousel_targets=targets)))
        frame = advice(mode.snapshot[2])
        assert frame['live_intel']['carousel_list'] == preview
        assert frame['pc_hud']['mode'] == 'carousel'
        assert '暴风大剑' in frame['pc_hud']['top_hint']
        choices = frame['pc_hud']['panel']['choices']
        assert len(choices) == len(targets)
        if choices:
            assert choices[0]['hero'] == ''
    mode.publish(GameState.from_dict(make_state(stage='3-5')))
    assert 'carousel_list' not in mode.snapshot[2].live_intel


def test_carousel_reorders_after_pick_and_ignores_stale_board(db):
    from jccassistant.core.models import Unit, CarouselTarget, Phase
    from jccassistant.engine.pc_carousel import carousel_choices
    from jccassistant.engine.advisor import Advice
    from jccassistant.engine.pc_strategy import RoundPlan

    own = GameState(stage='3-3', board=[Unit('奥恩'), Unit('奥恩')])
    prior = Advice('3-3', Phase.PLANNING, round_plan=RoundPlan(core={'奥恩': '必拿'}))
    targets = tuple(CarouselTarget(db.hero(n).id, '1001') for n in ('远古巨龙', '奥恩'))
    wheel = GameState(stage='3-4', phase=Phase.CAROUSEL, carousel_targets=targets)
    assert carousel_choices(wheel, db, (own, prior))[0]['hero'] == '奥恩'
    assert carousel_choices(wheel, db, (replace(own, stage='2-3'), prior))[0]['hero'] == '远古巨龙'
    assert carousel_choices(replace(wheel, carousel_targets=targets[:1]), db, (own, prior))[0]['hero'] == '远古巨龙'


def test_live_route_survives_wheel_and_spectate(db):
    comp = db.comp('104')
    hero = replace(comp.heroes[0], items=('无尽之刃',))
    equipped = replace(comp, heroes=[hero], avg_placement=4.3)
    other = replace(comp, id='other', heroes=[replace(hero, items=())], avg_placement=3.8)
    tracker = CompTracker(live=True)
    matcher = CompMatcher([equipped, other], db)
    for game in [make_state(stage='3-3', item_bench=[dict(name='无尽之刃')]),
                 make_state(stage='3-4', phase='carousel'),
                 make_state(stage='3-5', phase='spectate', viewing={'name': '对手'})]:
        assert tracker.select(GameState.from_dict(game), matcher, '')[0].comp == equipped


def test_locked_comp_allows_only_supported_transition(db, monkeypatch):
    mode = pc_mode(db)
    mode.ctx.game_lock_id = '104'
    row = dict(people=2, rank=1, sample_count=90, win_rate=None,
               heroes=[dict(name='奥恩'), dict(name='绯红树怪')], details=dict(version=db.comp('104').game_version))
    monkeypatch.setattr(db, 'comp_builds', lambda _: [row])
    shop = dict(open=True, slots=[dict(name='奥恩', cost=1), dict(name='厄斐琉斯', cost=4)])
    for samples, expected in [(90, ['奥恩']), (15, [])]:
        row['sample_count'] = samples
        mode.publish(GameState.from_dict(make_state(level=2, gold=75, shop=shop, units_stale=True)))
        assert [buy.name for buy in mode.snapshot[2].buys] == expected


def test_inferred_build_fills_level_without_duplicates(db):
    state = GameState.from_dict(make_state(level=6))
    target = CompMatcher([db.comp('104')]).match(state)[0]
    row = current_builds(state, target, db)[0]
    assert len(set(row['units'])) == 6
    assert len(row['extras']) == 1


def test_live_carousel_hp_and_distinct_recipes(db):
    from jccassistant.core.models import CarouselTarget, Phase
    from jccassistant.engine.pc_carousel import carousel_choices, carousel_list
    from jccassistant.engine.advisor import Advice

    own = GameState(stage='3-3', hp=60)
    prior = Advice('3-3', Phase.PLANNING)
    previous = own, prior
    wheel = GameState(stage='3-4', phase=Phase.CAROUSEL, hp=20, carousel_targets=(CarouselTarget('', '2010'),))
    assert '低血量' in carousel_choices(wheel, db, previous)[0]['reason']
    assert '低血量' not in carousel_choices(replace(wheel, hp=70), db, previous)[0]['reason']
    assert '1 种装备' in carousel_list(db, None)[0]['reason']


def test_reroll_only_has_no_pick_badge(db, monkeypatch):
    from jccassistant.engine.augment_strategy import AugmentOffer, OfferSlot

    extra = Augment('other', '额外收入', 2, '获得金币')
    db.augments[extra.id] = db.augments_by_name[extra.name] = extra
    names = ['存心失利', '飞升', extra.name]
    slots = tuple(OfferSlot(i, name, 1., 'reroll_below_pool' if i == 0 else 'hold', '') for i, name in enumerate(names))
    offer = AugmentOffer(0, (0,), True, slots, 4., 0, 0, 0, 0, None, '三项偏弱，建议刷新第 1 格')
    monkeypatch.setattr('jccassistant.engine.pc_intel.evaluate_offer', lambda *args, **kwargs: offer)
    mode = pc_mode(db)
    offers = [dict(name=n, slot=i) for i, n in enumerate(names)]
    mode.publish(GameState.from_dict(make_state(stage='2-1', phase='augment', augments=offers)))
    result = advice(mode.snapshot[2])
    assert result['live_intel']['augment_pick'] is None
    assert not any(choice['best'] for choice in result['augments'])
    assert '刷' in result['pc_hud']['top_hint']
