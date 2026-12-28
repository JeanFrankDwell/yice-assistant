"""Windows 桌面宠物窗口：无边框、透明、置顶，只有宠物/气泡/菜单区域接收鼠标。

渲染复用 WebView2 页面（#/pet），状态来自共享事件总线；命中检测在主线程之外
轮询光标位置并切换 WS_EX_TRANSPARENT，鼠标在透明区域时直接穿透到游戏。
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes

import webview

from jccassistant.actuator.win_window import _physical_pixels

log = logging.getLogger(__name__)

PET_WIDTH, PET_HEIGHT = 280, 340
MARGIN = 24
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x20, 0x80, 0x08000000
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40
SW_RESTORE = 9
VK_LBUTTON, VK_MENU = 0x01, 0x12
KEYEVENTF_KEYUP = 0x2
SPI_GETWORKAREA = 0x0030
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
# 前端尚未上报命中区域时的兜底：宠物身体所在的窗口下半部分。
DEFAULT_HIT = ((.15, .30, .85, 1.0),)

_user32 = ctypes.WinDLL('user32', use_last_error=True)


def _bind(name, result, *args):
    function = getattr(_user32, name)
    function.restype, function.argtypes = result, args
    return function


_get_style = _bind('GetWindowLongPtrW' if hasattr(_user32, 'GetWindowLongPtrW') else 'GetWindowLongW',
                   ctypes.c_ssize_t, wintypes.HWND, ctypes.c_int)
_set_style = _bind('SetWindowLongPtrW' if hasattr(_user32, 'SetWindowLongPtrW') else 'SetWindowLongW',
                   ctypes.c_ssize_t, wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
_get_cursor = _bind('GetCursorPos', wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
_get_rect = _bind('GetWindowRect', wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_set_pos = _bind('SetWindowPos', wintypes.BOOL, wintypes.HWND, wintypes.HWND,
                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
_show_window = _bind('ShowWindow', wintypes.BOOL, wintypes.HWND, ctypes.c_int)
_is_visible = _bind('IsWindowVisible', wintypes.BOOL, wintypes.HWND)
_set_foreground = _bind('SetForegroundWindow', wintypes.BOOL, wintypes.HWND)
_key_state = _bind('GetAsyncKeyState', ctypes.c_short, ctypes.c_int)
_metrics = _bind('GetSystemMetrics', ctypes.c_int, ctypes.c_int)
_spi = _bind('SystemParametersInfoW', wintypes.BOOL, wintypes.UINT, wintypes.UINT,
             ctypes.c_void_p, wintypes.UINT)
_keybd = _bind('keybd_event', None, wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t)


def default_position(width, height, work, margin=MARGIN):
    """默认停在主屏工作区右下角（任务栏与停靠栏之上）。"""
    left, top, right, bottom = work
    return max(left, right - width - margin), max(top, bottom - height - margin)


def clamp_position(x, y, width, height, bounds):
    """把记住的位置拉回可见范围，避免换分辨率/拔显示器后桌宠消失。"""
    left, top, right, bottom = bounds
    return (min(max(x, left), max(left, right - width)),
            min(max(y, top), max(top, bottom - height)))


def normalize_cursor(point, rect):
    """把物理像素光标位置换算为窗口内 0..1 坐标；窗口尺寸无效时返回 None。"""
    left, top, right, bottom = rect
    if right <= left or bottom <= top:
        return None
    return (point[0] - left) / (right - left), (point[1] - top) / (bottom - top)


def in_regions(nx, ny, regions):
    return any(x0 <= nx <= x1 and y0 <= ny <= y1 for x0, y0, x1, y1 in regions)


def clean_regions(regions):
    """校验前端上报的归一化命中区域；无有效项时退回 DEFAULT_HIT。"""
    cleaned = []
    if isinstance(regions, (list, tuple)):
        for region in list(regions)[:12]:
            if (isinstance(region, (list, tuple)) and len(region) == 4
                    and all(isinstance(value, (int, float)) and not isinstance(value, bool)
                            and 0 <= value <= 1 for value in region)):
                x0, y0, x1, y1 = (float(value) for value in region)
                if x1 != x0 and y1 != y0:
                    cleaned.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
    return tuple(cleaned) or DEFAULT_HIT


def activate_window(hwnd):
    """把主窗口拉回前台；系统限制后台进程抢焦点时先模拟一次 Alt 按键。"""
    _show_window(hwnd, SW_RESTORE)
    if not _set_foreground(hwnd):
        _keybd(VK_MENU, 0, 0, 0)
        _keybd(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        _set_foreground(hwnd)


def _work_area():
    rect = wintypes.RECT()
    if not _spi(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return rect.left, rect.top, rect.right, rect.bottom


def _virtual_screen():
    left, top = _metrics(SM_XVIRTUALSCREEN), _metrics(SM_YVIRTUALSCREEN)
    return (left, top, left + max(1, _metrics(SM_CXVIRTUALSCREEN)),
            top + max(1, _metrics(SM_CYVIRTUALSCREEN)))


def _window_rect(hwnd):
    rect = wintypes.RECT()
    if not _get_rect(hwnd, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


def _saved_xy(settings):
    x, y = settings.x, settings.y
    if all(isinstance(value, int) and not isinstance(value, bool) for value in (x, y)):
        return x, y
    return None


class WinPet:
    """独立桌宠窗口；所有 Win32 计算都在物理像素坐标系中进行。"""

    def __init__(self, bus, url, api, settings, save):
        self.bus, self._settings, self._save = bus, settings, save
        self.enabled = bool(settings.enabled)
        self.hwnd = None
        self._shown = False
        self._pos = None
        self._over = False
        self._regions = DEFAULT_HIT
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._drag_stop = threading.Event()
        self._drag_origin = None
        self._drag_thread = None
        self.window = webview.create_window(
            # 不能用 '#/pet'：pywebview 经 os.path.relpath 解析本地路径时会把片段里的斜杠变成反斜杠。
            '弈策桌宠', url + '#pet', js_api=api, width=PET_WIDTH, height=PET_HEIGHT,
            min_size=(220, 260), frameless=True, transparent=True, on_top=True, resizable=False,
            easy_drag=False, hidden=True, focus=False, text_select=False)
        self.window.events.loaded += self._loaded
        self.window.events.closed += self._closed

    # ---- 生命周期 ----
    def _loaded(self):
        self.hwnd = self.window.native.Handle.ToInt64()
        self.bus.attach(self.window.evaluate_js, 'pet')
        with _physical_pixels():
            style = _get_style(self.hwnd, GWL_EXSTYLE)
            _set_style(self.hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT)
            self._place_initial()
        if self.enabled:
            self._show()
        log.debug('桌宠窗口就绪 hwnd=%s shown=%s visible=%s pos=%s',
                  self.hwnd, self._shown, _is_visible(self.hwnd), self._pos)
        threading.Thread(target=self._watch_cursor, name='pc-pet-cursor', daemon=True).start()

    def _place_initial(self):
        width, height = self._size()
        saved = _saved_xy(self._settings)
        if saved is None:
            x, y = default_position(width, height, _work_area())
        else:
            x, y = clamp_position(saved[0], saved[1], width, height, _virtual_screen())
        self._move(x, y, width, height)

    def _size(self):
        rect = _window_rect(self.hwnd) if self.hwnd else None
        if rect and rect[2] > rect[0] and rect[3] > rect[1]:
            return rect[2] - rect[0], rect[3] - rect[1]
        return PET_WIDTH, PET_HEIGHT

    def _move(self, x, y, width, height, show=False):
        flags = SWP_NOACTIVATE | (SWP_SHOWWINDOW if show else 0)
        if not _set_pos(self.hwnd, HWND_TOPMOST, x, y, width, height, flags):
            raise ctypes.WinError(ctypes.get_last_error())
        self._pos = (x, y)

    def _set_form_visible(self, visible):
        """把 Show/Hide 交给 WinForms 消息循环；窗口句柄尚未就绪时短暂重试。"""
        from System import Action, InvalidOperationException

        form = self.window.native
        method = form.Show if visible else form.Hide
        for _ in range(20):
            if self._stop.is_set():
                return
            try:
                form.Invoke(Action(method))
                return
            except InvalidOperationException:
                # 启动早期（或窗口正在关闭）Invoke 可能因句柄/消息循环未就绪而失败；
                # 透明窗口的导航事件通常已经 Show 过一次，这里重试即可，不能放弃。
                self._stop.wait(.05)
        log.warning('桌宠窗口 %s 调用失败', 'Show' if visible else 'Hide')

    def _show(self):
        hwnd = self.hwnd
        if hwnd is None or self._stop.is_set():
            return
        if not _is_visible(hwnd):
            self._set_form_visible(True)
        self._shown = bool(_is_visible(hwnd))
        if not self._shown:
            return
        with _physical_pixels():
            width, height = self._size()
            x, y = self._pos or default_position(width, height, _work_area())
            self._move(x, y, width, height, show=True)

    def _hide(self):
        if self.hwnd is None:
            self._shown = False
            return
        self._set_form_visible(False)
        self._shown = bool(_is_visible(self.hwnd))

    def _persist(self):
        try:
            self._save()
        except OSError:
            log.exception('保存桌宠设置失败')

    def set_enabled(self, enabled):
        enabled = bool(enabled)
        self.enabled = enabled
        if self._settings.enabled != enabled:
            self._settings.enabled = enabled
            self._persist()
        if enabled:
            with _physical_pixels():
                self._show()
        else:
            self._drag_stop.set()
            self._hide()

    # ---- 鼠标命中：透明处穿透 ----
    def _watch_cursor(self):
        log.debug('桌宠命中检测线程启动')
        with _physical_pixels():
            ticks = 0
            while not self._stop.wait(.04):
                hwnd = self.hwnd
                if hwnd is None or not self.enabled or not _is_visible(hwnd):
                    self._over = False
                    continue
                ticks += 1
                try:
                    if ticks % 40 == 0:
                        # 定期回到置顶层，避免被其他置顶窗口压住。
                        _set_pos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
                    point, rect = wintypes.POINT(), _window_rect(hwnd)
                    cursor = (normalize_cursor((point.x, point.y), rect)
                              if rect and _get_cursor(ctypes.byref(point)) else None)
                except OSError:
                    log.exception('桌宠命中检测失败')
                    self._stop.wait(.5)
                    continue
                with self._lock:
                    regions = self._regions
                over = cursor is not None and in_regions(cursor[0], cursor[1], regions)
                if over != self._over:
                    self._over = over
                    style = _get_style(hwnd, GWL_EXSTYLE)
                    _set_style(hwnd, GWL_EXSTYLE,
                               style & ~WS_EX_TRANSPARENT if over else style | WS_EX_TRANSPARENT)
                    log.debug('桌宠命中状态 -> %s cursor=%s regions=%s', over, cursor, regions)

    def set_hit_regions(self, regions):
        cleaned = clean_regions(regions)
        with self._lock:
            self._regions = cleaned

    # ---- 拖动 ----
    def drag_start(self):
        hwnd = self.hwnd
        if hwnd is None or not self.enabled or not _is_visible(hwnd):
            return False
        with _physical_pixels():
            point, rect = wintypes.POINT(), _window_rect(hwnd)
            if rect is None or not _get_cursor(ctypes.byref(point)):
                return False
        with self._lock:
            self._drag_origin = (point.x, point.y, rect[0], rect[1])
            self._drag_stop.clear()
            if self._drag_thread is None or not self._drag_thread.is_alive():
                self._drag_thread = threading.Thread(target=self._drag_loop, name='pc-pet-drag', daemon=True)
                self._drag_thread.start()
        return True

    def _drag_loop(self):
        with _physical_pixels():
            while not self._stop.is_set() and not self._drag_stop.is_set():
                origin, hwnd = self._drag_origin, self.hwnd
                if origin is None or hwnd is None:
                    break
                if not (_key_state(VK_LBUTTON) & 0x8000):
                    # 松开鼠标（或页面丢失 mouseup）后立即落盘，避免桌宠被拖跑。
                    self._drag_stop.set()
                    self._save_position()
                    break
                point = wintypes.POINT()
                if _get_cursor(ctypes.byref(point)):
                    x = origin[2] + point.x - origin[0]
                    y = origin[3] + point.y - origin[1]
                    if (x, y) != self._pos:
                        _set_pos(hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
                        self._pos = (x, y)
                self._drag_stop.wait(.01)

    def drag_end(self):
        self._drag_stop.set()
        thread = self._drag_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=.3)
        self._save_position()

    def _save_position(self):
        hwnd = self.hwnd
        if hwnd is None:
            return
        with _physical_pixels():
            rect = _window_rect(hwnd)
        if rect is None:
            return
        if self._settings.x != rect[0] or self._settings.y != rect[1]:
            self._settings.x, self._settings.y = rect[0], rect[1]
            self._persist()

    def reset_position(self):
        self._settings.x = self._settings.y = None
        self._persist()
        hwnd = self.hwnd
        if hwnd is None:
            return
        with _physical_pixels():
            width, height = self._size()
            x, y = default_position(width, height, _work_area())
            self._move(x, y, width, height, show=bool(_is_visible(hwnd)))

    # ---- 退出 ----
    def _closed(self):
        self.bus.detach('pet')
        self._stop.set()
        self._drag_stop.set()

    def close(self):
        if not self._stop.is_set():
            self._closed()
            # 与伴随面板一致：启动中断时窗口从未 shown，直接销毁会阻塞。
            if self.window.events.shown.is_set():
                self.window.destroy()
