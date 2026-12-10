"""Press the WeChat login button so the client actually opens its databases.

The database key is only derived when WeChat touches db_storage, which happens
after the "进入微信 / Enter WeChat" button is clicked. When the client
auto-logs in this is a no-op; when it waits on the button, this module clicks it.

Every lookup is scoped to the WeChat window handle. Scanning the desktop root
would happily match some other application's "登录" button and click it, which
is exactly the kind of surprise this tool must not produce.

Strategy order:
  1. UI Automation exact label match inside the WeChat window
  2. UI Automation fuzzy scan over that window's buttons only
  3. fixed relative coordinates (opt-in, `--aggressive-click`)
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)

LOGIN_LABELS = (
    "进入微信", "Enter WeChat", "进入 WeChat", "登录", "Log In", "Log in",
    "Sign In", "Sign in", "进入", "Enter",
)
FUZZY_TOKENS = ("微信", "wechat", "登录", "log in", "login", "sign in", "进入", "enter")


def _rect_of(hwnd) -> tuple[int, int, int, int] | None:
    r = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    if r.right <= r.left or r.bottom <= r.top:
        return None
    return r.left, r.top, r.right, r.bottom


def click_at(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP


def focus_window(hwnd) -> None:
    try:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _window_control(hwnd):
    """UIA control for the given window handle, or None."""
    try:
        import uiautomation as auto
    except ImportError:
        return None
    try:
        ctrl = auto.ControlFromHandle(hwnd)
        if ctrl:
            return ctrl
    except Exception:
        pass
    return None


def _uia_exact(hwnd, verbose: bool, dry_run: bool):
    try:
        import uiautomation as auto  # noqa: F401
    except ImportError:
        return None
    win = _window_control(hwnd)
    if win is None:
        return None
    for label in LOGIN_LABELS:
        try:
            btn = win.ButtonControl(Name=label, searchDepth=16)
            if btn.Exists(0.2, 0.05):
                if verbose:
                    print(f"    [uia] found button {label!r}")
                if not dry_run:
                    btn.Click(simulateMove=True)
                return f"uia:{label}"
        except Exception:
            continue
    return None


def _uia_fuzzy(hwnd, verbose: bool, dry_run: bool, limit: int = 800):
    win = _window_control(hwnd)
    if win is None:
        return None
    seen = 0
    stack = [win]
    while stack and seen < limit:
        node = stack.pop()
        seen += 1
        try:
            if node.ControlTypeName == "ButtonControl":
                name = (node.Name or "").strip()
                if verbose and name:
                    print(f"    [uia] button: {name!r}")
                low = name.lower()
                if name and any(tok in low for tok in FUZZY_TOKENS):
                    if verbose:
                        print(f"    [uia] fuzzy match -> {name!r}")
                    if not dry_run:
                        node.Click(simulateMove=True)
                    return f"uia-fuzzy:{name}"
            kids = node.GetChildren()
        except Exception:
            kids = []
        stack.extend(kids)
    return None


def _coords(hwnd, ratio, dry_run: bool):
    rect = _rect_of(hwnd)
    if not rect:
        return None
    left, top, right, bottom = rect
    w, h = right - left, bottom - top
    if w < 80 or h < 80:
        return None
    x = left + int(w * ratio[0])
    y = top + int(h * ratio[1])
    if dry_run:
        return f"coords:({x},{y}) [dry-run]"
    click_at(x, y)
    return f"coords:({x},{y})"


def press_login(hwnd, pid: int, verbose: bool = False, dry_run: bool = False,
                ratio=(0.5, 0.72), allow_coords: bool = False) -> str | None:
    """Attempt one login press. Returns a short description of what was tried.

    `allow_coords` enables the blind coordinate fallback. It is off by default
    because a blind click on an already-logged-in window can hit the chat list.
    """
    if not hwnd:
        return None
    focus_window(hwnd)
    time.sleep(0.15)
    strategies = [
        lambda: _uia_exact(hwnd, verbose, dry_run),
        lambda: _uia_fuzzy(hwnd, verbose, dry_run),
    ]
    if allow_coords:
        strategies.append(lambda: _coords(hwnd, ratio, dry_run))
    for fn in strategies:
        try:
            hit = fn()
        except Exception as exc:
            if verbose:
                print(f"    [click] strategy error: {exc}")
            hit = None
        if hit:
            return hit
    return None


def dump_buttons(hwnd=None, limit: int = 200) -> None:
    """Debug helper: print the buttons of one window (or the desktop root)."""
    try:
        import uiautomation as auto
    except ImportError:
        print("uiautomation not installed; run: pip install uiautomation")
        return
    root = _window_control(hwnd) if hwnd else auto.GetRootControl()
    if root is None:
        print(f"cannot attach UIA to hwnd={hwnd}")
        return
    stack, seen = [root], 0
    while stack and seen < limit:
        node = stack.pop()
        seen += 1
        try:
            if node.ControlTypeName == "ButtonControl":
                r = node.BoundingRectangle
                print(f"  {node.Name!r:36s} {r.left},{r.top} {r.right - r.left}x{r.bottom - r.top}")
            stack.extend(node.GetChildren())
        except Exception:
            continue
