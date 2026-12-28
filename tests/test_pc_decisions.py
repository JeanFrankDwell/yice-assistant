from conftest import make_state
from jccassistant.core.models import GameState, Phase, Unit
from jccassistant.engine.advisor import Advice, BuyAdvice
from jccassistant.engine.comps import CompMatcher
from jccassistant.engine.economy import EconDecision, EconAction
from jccassistant.engine.pc_decisions import turn_plan
from jccassistant.engine.pc_strategy import RoundPlan
from jccassistant.hud.protocol import _top_hint


def setup_turn(db):
    game = GameState.from_dict(make_state(gold=34, level=5))
    game.board = [Unit('奥恩')]
    game.bench = [Unit('绯红树怪', zone='bench')]
    game.board_count = (1, 5)
    advice = Advice(game.stage, game.phase, comps=CompMatcher([db.comp('104')]).match(game))
    advice.buys = [BuyAdvice(2, '远古巨龙', 5, '核心', 3.)]
    advice.round_plan = RoundPlan(stop_targets=('绯红树怪',))
    return game, advice


def test_budget_and_overlay_use_same_purchase_order(db, rules):
    game, a = setup_turn(db)
    a.econ = EconDecision(EconAction.LEVEL, '', keep_gold=20, xp_buys=3)
    result = turn_plan(game, a, rules, db)
    assert result['action'] == '买 2 次经验'
    assert '余 21 金' in result['detail']
    a.live_intel['turn'] = result
    assert _top_hint(game, a) == '先买第 3 格 远古巨龙'
    a.econ = EconDecision(EconAction.ROLL, '', keep_gold=20, roll_budget=14)
    assert '最多搜 4 次' in turn_plan(game, a, rules, db)['action']
    game.gold = 25
    assert '暂停搜牌' == turn_plan(game, a, rules, db)['action']
    game.gold = None
    a.buys = []
    assert '金币未确认' in turn_plan(game, a, rules, db)['warning']


def test_board_change_requires_reliable_own_board(db, rules):
    game, a = setup_turn(db)
    assert '上 绯红树怪' in turn_plan(game, a, rules, db)['board']
    game.units_stale = True
    assert '暂不换人' in turn_plan(game, a, rules, db)['board']
    game.phase = Phase.SPECTATE
    assert turn_plan(game, a, rules, db) is None


def test_board_swap_protects_traits_stars_and_items(db, rules):
    game, a = setup_turn(db)
    game.board_count = (2, 2)
    game.board.append(Unit('苍蓝哨戒'))
    game.bench[0].star = 2
    # Removing Ornn here would break the active two-unit Warden trait.
    assert '换下' not in turn_plan(game, a, rules, db)['board']
    game.board.pop()
    game.board_count = (1, 1)
    assert '换下 奥恩' in turn_plan(game, a, rules, db)['board']
    game.board[0].star = 2
    assert '换下' not in turn_plan(game, a, rules, db)['board']
    game.board[0].star = 1
    game.board[0].items = [{'name': '无尽之刃'}]
    assert '换下' not in turn_plan(game, a, rules, db)['board']
    game.board[0].items = []
    a.item_plan = [{'give_to': '奥恩', 'ready': True}]
    assert '换下' not in turn_plan(game, a, rules, db)['board']


def test_stop_after_shop_upgrade(db, rules):
    game, a = setup_turn(db)
    game.board.append(Unit('绯红树怪'))
    game.board_count = (2, 5)
    a.buys = [BuyAdvice(2, '绯红树怪', 1, '主C', 5.)]
    a.econ = EconDecision(EconAction.ROLL, '', keep_gold=20, roll_budget=14)
    turn = turn_plan(game, a, rules, db)
    assert turn['action'] == '暂停搜牌'
    assert '升星' in turn['detail']


def test_pair_is_not_an_upgrade(db, rules):
    game, a = setup_turn(db)
    a.buys = [BuyAdvice(2, '绯红树怪', 1, '主C', 5.)]
    a.econ = EconDecision(EconAction.ROLL, '', keep_gold=20, roll_budget=14)
    turn = turn_plan(game, a, rules, db)
    assert '上 绯红树怪' in turn['board']
    assert '最多搜' in turn['action']
