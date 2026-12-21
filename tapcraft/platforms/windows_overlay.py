"""Native window settings for TapCraft's click-through overlay."""

import ctypes as ct
from ctypes import wintypes as wt

from tapcraft.platforms.trackpad_input import _api, user32

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
LWA_ALPHA = 0x02
GA_ROOT = 2
MONITOR_DEFAULTTONEAREST = 2
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020


class MonitorInfo(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("monitor", wt.RECT),
        ("work", wt.RECT), ("flags", wt.DWORD),
    ]


get_ancestor = _api(user32, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
get_style = _api(user32, "GetWindowLongW", wt.LONG, wt.HWND, ct.c_int)
set_style = _api(user32, "SetWindowLongW", wt.LONG, wt.HWND, ct.c_int, wt.LONG)
set_alpha = _api(user32, "SetLayeredWindowAttributes", wt.BOOL,
                 wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD)
get_rect = _api(user32, "GetWindowRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
monitor_from_window = _api(user32, "MonitorFromWindow", wt.HMONITOR, wt.HWND, wt.DWORD)
monitor_from_rect = _api(user32, "MonitorFromRect", wt.HMONITOR, ct.POINTER(wt.RECT), wt.DWORD)
get_monitor_info = _api(user32, "GetMonitorInfoW", wt.BOOL, wt.HMONITOR, ct.POINTER(MonitorInfo))
set_position = _api(user32, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND,
                    ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT)


def configure_overlay(hwnd, *, click_through, opacity=224):
    flags = WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_NOACTIVATE
    if click_through:
        flags |= WS_EX_TRANSPARENT
    styles = (get_style(hwnd, GWL_EXSTYLE) & ~(WS_EX_APPWINDOW | WS_EX_TRANSPARENT)) | flags
    ct.set_last_error(0)
    previous = set_style(hwnd, GWL_EXSTYLE, styles)
    if not previous and ct.get_last_error():
        raise ct.WinError(ct.get_last_error())
    if not set_alpha(hwnd, 0, opacity, LWA_ALPHA):
        raise ct.WinError(ct.get_last_error())
    if not set_position(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_FRAMECHANGED):
        raise ct.WinError(ct.get_last_error())


def _work_area(monitor):
    info = MonitorInfo(size=ct.sizeof(MonitorInfo))
    if not get_monitor_info(monitor, ct.byref(info)):
        raise ct.WinError(ct.get_last_error())
    return info.work


def bounds(hwnd):
    rect = wt.RECT()
    if not get_rect(hwnd, ct.byref(rect)):
        raise ct.WinError(ct.get_last_error())
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def place(hwnd, x, y, width, height):
    rect = wt.RECT(x, y, x + width, y + height)
    work = _work_area(monitor_from_rect(ct.byref(rect), MONITOR_DEFAULTTONEAREST))
    width = min(width, work.right - work.left)
    height = min(height, work.bottom - work.top)
    x = max(work.left, min(x, work.right - width))
    y = max(work.top, min(y, work.bottom - height))
    position(hwnd, x, y, width, height)


def position(hwnd, x, y, width, height):
    if not set_position(hwnd, HWND_TOPMOST, x, y, width, height, SWP_NOACTIVATE):
        raise ct.WinError(ct.get_last_error())


def show_overlay(window, owner, layout=None):
    """Place a Tk toplevel above the chosen monitor's taskbar without taking focus."""
    window.update_idletasks()
    hwnd = get_ancestor(window.winfo_id(), GA_ROOT)
    configure_overlay(hwnd, click_through=True)
    window.deiconify()
    window.update_idletasks()
    if layout is None:
        work = _work_area(monitor_from_window(owner.winfo_id(), MONITOR_DEFAULTTONEAREST))
        _, _, width, height = bounds(hwnd)
        layout = (work.right - width - 16, work.bottom - height - 16, width, height)
    place(hwnd, *layout)
    return hwnd
