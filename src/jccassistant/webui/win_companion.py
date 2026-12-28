"""Scrollable Windows companion that shares the assistant's live event feed."""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

import webview

from jccassistant.actuator.win_window import _physical_pixels
from jccassistant.hud.protocol import SHOP_TOP
from jccassistant.vision.eye.image import load_regions
from jccassistant.vision.eye.pc_reader import PROFILE
from jccassistant.webui.win_hud import HWND_TOPMOST, SWP_NOACTIVATE, user32


class MonitorInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                ('work', wintypes.RECT), ('flags', wintypes.DWORD)]


user32.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromPoint.argtypes = (wintypes.POINT, wintypes.DWORD)
user32.MonitorFromPoint.restype = wintypes.HANDLE
user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
user32.GetDpiForWindow.restype = wintypes.UINT
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short

VK_LBUTTON = 0x01
DRAG_TOLERANCE = 8


def companion_bounds(game, work, dpi, *, compact=False):
    width = min(round(320 * dpi / 96), work.right - work.left, round(game.width * .43))
    top = max(round(game.y), work.top)
    right = round(game.x + game.width)
    bottom = min(round(game.y + game.height), work.bottom)
    if right + width + 6 <= work.right:
        x = right + 6
    else:
        players = load_regions(str(PROFILE))['players']
        clearance = max(round(115 * game.width / 1920), round((1 - players.x) * game.width) + 10)
        x = min(right - clearance, work.right) - width
        top = max(top, round(game.y + 64 * game.height / 1080))
        bottom = min(bottom, round(game.y + game.height * SHOP_TOP) - 8)
    height = bottom - top
    if compact:
        height = min(height, round(115 * dpi / 96))
    if height <= 0:
        return None
    return max(work.left, x), top, width, height


class WinCompanion:
    def __init__(self, locator, bus, url, api, running):
        self.locator, self.bus, self.running = locator, bus, running
        self.enabled = True
        self.compact = False
        self.hwnd = None
        self.geometry = None
        self._last_set = None
        # 用户拖动后记住窗口位置；None 表示继续自动贴在游戏窗口右侧。
        self.manual: tuple[int, int] | None = None
        self._stop = threading.Event()
        self._focus_request = threading.Event()
        self._worker = None
        self.window = webview.create_window('弈策伴随面板', url + '#pc-companion', js_api=api,
                                             width=320, height=780, min_size=(270, 108),
                                             hidden=True, focus=False, frameless=True, easy_drag=False)
        self.window.events.loaded += self._loaded
        self.window.events.closed += self._closed

    def _loaded(self):
        self.hwnd = self.window.native.Handle.ToInt64()
        self.bus.attach(self.window.evaluate_js, 'pc-companion')
        if self._worker is None:
            self._worker = threading.Thread(target=self._follow, name='pc-companion', daemon=True)
            self._worker.start()

    def _hide(self):
        if self.geometry is not None:
            self._set_visible(False)
            self.geometry = None
            self._last_set = None

    def _window_rect(self):
        rect = wintypes.RECT()
        if not self.hwnd or not user32.GetWindowRect(self.hwnd, ctypes.byref(rect)):
            return None
        return rect.left, rect.top, rect.right, rect.bottom

    def _manual_bounds(self, bounds, work, manual):
        """拖动后的窗口保持人工选定的左上角，宽高仍跟随对局布局。"""
        x, y = manual
        _, _, width, height = bounds
        point = wintypes.POINT(int(x), int(y))
        monitor = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        shell = user32.MonitorFromPoint(point, 2)
        if shell and user32.GetMonitorInfoW(shell, ctypes.byref(monitor)):
            work = monitor.work
        width = min(width, work.right - work.left)
        height = min(height, work.bottom - work.top)
        x = min(max(int(x), work.left), work.right - width)
        y = min(max(int(y), work.top), work.bottom - height)
        return int(x), int(y), int(width), int(height)

    def reset_position(self):
        """清除人工拖动位置，恢复自动贴在游戏窗口旁。"""
        self.manual = None
        self._last_set = None

    def _set_visible(self, visible):
        from System import Action, InvalidOperationException

        # WinForms must propagate visibility to the WebView2 child. Its public
        # show wrapper also activates the window, which would interrupt play.
        form = self.window.native
        try:
            form.Invoke(Action(form.Show if visible else form.Hide))
        except InvalidOperationException:
            if not self._stop.is_set():
                raise

    def _follow_focus(self):
        if self.geometry and self._focus_request.is_set():
            from System import Action

            self._focus_request.clear()
            form = self.window.native
            form.Invoke(Action(lambda: form.Activate()))
            self.bus.emit('pc_chat_focus', {'window': 'pc-companion'})

    def _follow(self):
        with _physical_pixels():
            while not self._stop.wait(.18):
                game = self.locator.find(.16) if self.enabled and self.running() else None
                foreground = user32.GetForegroundWindow()
                if game is None or foreground not in (game.window_id, self.hwnd):
                    self._hide()
                    continue
                monitor = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
                shell = user32.MonitorFromWindow(game.window_id, 2)
                if not user32.GetMonitorInfoW(shell, ctypes.byref(monitor)):
                    continue
                bounds = companion_bounds(game, monitor.work, user32.GetDpiForWindow(game.window_id),
                                          compact=self.compact)
                if not bounds:
                    continue
                if self.geometry is not None and self._last_set is not None:
                    actual = self._window_rect()
                    dragging = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
                    if actual and self.manual is None:
                        # 只有用户拖动（或其它进程移动窗口）才会偏离我们上一次设置的位置。
                        if (abs(actual[0] - self._last_set[0]) > DRAG_TOLERANCE
                                or abs(actual[1] - self._last_set[1]) > DRAG_TOLERANCE):
                            self.manual = (actual[0], actual[1])
                    if self.manual is not None and dragging and actual:
                        # 拖动过程中由 pywebview 移动窗口，跟随线程不再抢位置。
                        self.manual = (actual[0], actual[1])
                        self._last_set = actual
                        self._follow_focus()
                        continue
                if self.manual is not None:
                    geometry = self._manual_bounds(bounds, monitor.work, self.manual)
                else:
                    geometry = bounds
                if geometry != self.geometry:
                    if not user32.SetWindowPos(self.hwnd, HWND_TOPMOST, *geometry, SWP_NOACTIVATE):
                        raise ctypes.WinError(ctypes.get_last_error())
                    if self.geometry is None:
                        self._set_visible(True)
                    self.geometry = geometry
                    # 以系统实际矩形校准，避免 DPI 取整导致下一帧误判为人工拖动。
                    self._last_set = self._window_rect() or geometry
                self._follow_focus()

    def focus_chat(self):
        game = self.locator.find(.2)
        if game is None or user32.GetForegroundWindow() not in (game.window_id, self.hwnd):
            return False
        self.enabled = True
        self._focus_request.set()
        return True

    def _closed(self):
        self.bus.detach('pc-companion')
        self._stop.set()

    def close(self):
        if not self._stop.is_set():
            self._closed()
            # pywebview 的 destroy 会等待 shown，启动中断时应保留原始异常。
            if self.window.events.shown.is_set():
                self.window.destroy()
