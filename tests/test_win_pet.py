"""Windows 桌宠：定位/命中几何与设置持久化（不创建窗口，不依赖 WebView2）。"""
import sys

import pytest


def test_pet_settings_default_to_enabled_without_saved_position(tmp_path):
    from jccassistant.core.settings import Settings

    settings = Settings()
    assert settings.pet.enabled is True
    assert settings.pet.x is None and settings.pet.y is None
    settings.pet.enabled = False
    settings.pet.x, settings.pet.y = 120, 240
    path = tmp_path / 'settings.json'
    settings.save(path)
    loaded = Settings.load(path)
    assert loaded.pet.enabled is False
    assert (loaded.pet.x, loaded.pet.y) == (120, 240)


def test_old_settings_without_pet_section_keep_defaults(tmp_path):
    import json

    from jccassistant.core.settings import Settings

    path = tmp_path / 'settings.json'
    path.write_text(json.dumps({'data': {'season_id': '18_S19'}}), encoding='utf-8')
    loaded = Settings.load(path)
    assert loaded.pet.enabled is True and loaded.pet.x is None and loaded.pet.y is None


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows 桌宠定位')
def test_pet_default_position_sits_in_work_area_corner():
    from jccassistant.webui.win_pet import default_position

    assert default_position(280, 340, (0, 0, 1920, 1040)) == (1920 - 280 - 24, 1040 - 340 - 24)
    # 工作区比桌宠还小时仍贴住左上角，不产生负坐标。
    assert default_position(280, 340, (100, 50, 200, 120)) == (100, 50)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows 桌宠定位')
def test_pet_saved_position_is_clamped_into_virtual_screen():
    from jccassistant.webui.win_pet import clamp_position

    bounds = (0, 0, 1920, 1040)
    assert clamp_position(5000, -300, 280, 340, bounds) == (1920 - 280, 0)
    assert clamp_position(100, 200, 280, 340, bounds) == (100, 200)
    # 虚拟屏从负坐标开始（左侧副屏）时也允许停在负坐标。
    left_screen = (-1920, 0, 1920, 1080)
    assert clamp_position(-2500, 2000, 280, 340, left_screen) == (-1920, 1080 - 340)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows 桌宠定位')
def test_pet_hit_regions_are_normalized_and_sanitized():
    from jccassistant.webui.win_pet import DEFAULT_HIT, clean_regions, in_regions, normalize_cursor

    rect = (100, 50, 380, 390)
    assert normalize_cursor((240, 220), rect) == (0.5, 0.5)
    assert normalize_cursor((240, 340), (0, 0, 0, 0)) is None
    regions = clean_regions([[.2, .4, .2, .9], ['x', 0, .5, .5], [.25, .35, .75, 1.0], [.8, .9, .6, .7]])
    assert regions == ((.25, .35, .75, 1.0), (.6, .7, .8, .9))
    assert clean_regions([]) == DEFAULT_HIT
    assert clean_regions('bad') == DEFAULT_HIT
    assert in_regions(.5, .85, regions)
    assert not in_regions(.1, .05, regions)
