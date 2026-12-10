"""Windows process / window helpers (stdlib only, no extra deps)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import time

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

WECHAT_EXE_NAMES = ("Weixin.exe", "WeChat.exe")


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


def list_processes() -> dict[str, list[int]]:
    """Map lower-case exe name -> list of pids."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return {}
    out: dict[str, list[int]] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            name = entry.szExeFile.lower()
            out.setdefault(name, []).append(int(entry.th32ProcessID))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return out


def find_pids(names: tuple[str, ...] = WECHAT_EXE_NAMES) -> list[int]:
    procs = list_processes()
    pids: list[int] = []
    for n in names:
        pids.extend(procs.get(n.lower(), []))
    return pids


def pid_alive(pid: int) -> bool:
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = wt.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def list_windows() -> list[dict]:
    """Visible top-level windows: pid, hwnd, title, rect."""
    rows: list[dict] = []

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        rows.append({
            "hwnd": hwnd,
            "pid": int(pid.value),
            "title": title,
            "rect": (rect.left, rect.top, rect.right, rect.bottom),
        })
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return rows


def find_wechat_window(pids: list[int]) -> dict | None:
    """Best visible window belonging to one of the given pids."""
    if not pids:
        return None
    pidset = set(pids)
    hits = [w for w in list_windows() if w["pid"] in pidset and w["title"].strip()]
    if not hits:
        return None
    hits.sort(key=lambda w: (w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1]), reverse=True)
    return hits[0]


def main_pid(names: tuple[str, ...] = WECHAT_EXE_NAMES) -> int | None:
    """Prefer the process that owns a visible titled window, else the first pid."""
    pids = find_pids(names)
    if not pids:
        return None
    win = find_wechat_window(pids)
    if win:
        return win["pid"]
    return pids[0]


def kill_all(names: tuple[str, ...] = WECHAT_EXE_NAMES) -> list[str]:
    """Force-kill every matching process. Returns killed exe names."""
    killed = []
    for n in names:
        r = subprocess.run(["taskkill", "/F", "/IM", n],
                           capture_output=True, text=True, errors="ignore")
        if r.returncode == 0:
            killed.append(n)
    return killed


def wait_until_gone(names: tuple[str, ...] = WECHAT_EXE_NAMES, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not find_pids(names):
            return True
        time.sleep(0.1)
    return not find_pids(names)


def find_wechat_exe() -> str | None:
    """Locate the WeChat executable from a running process or common install paths."""
    pids = find_pids()
    if pids:
        for pid in pids:
            try:
                import ctypes.wintypes as _wt
                handle = kernel32.OpenProcess(0x1000, False, pid)
                if not handle:
                    continue
                try:
                    buf = ctypes.create_unicode_buffer(32768)
                    size = wt.DWORD(len(buf))
                    if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                        path = buf.value
                        if os.path.isfile(path):
                            return path
                finally:
                    kernel32.CloseHandle(handle)
            except Exception:
                continue
    guesses = [
        r"C:\Program Files\Tencent\Weixin\Weixin.exe",
        r"C:\Program Files (x86)\Tencent\WeChat\WeChat.exe",
    ]
    for g in guesses:
        if os.path.isfile(g):
            return g
    return None


def launch(exe: str) -> None:
    workdir = os.path.dirname(exe) or None
    subprocess.Popen([exe], cwd=workdir, close_fds=True,
                     creationflags=0x00000008)  # DETACHED_PROCESS
