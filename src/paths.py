"""Locate WeChat 4.x data directories (xwechat_files) and enumerate accounts."""
from __future__ import annotations

import glob
import json
import os
import string
import time

SKIP_DIRS = {
    "$recycle.bin", "system volume information", "windows", "program files",
    "program files (x86)", "programdata", "appdata", "node_modules", ".git",
    "winsxs", "recovery", "perflogs", "intel", "amd", "nvidia",
}


def _has_message_db(db_storage: str) -> bool:
    return os.path.isfile(os.path.join(db_storage, "message", "message_0.db"))


def accounts_in(root: str) -> list[str]:
    """Account dirs (wxid_xxx_yyyy) directly under root that carry a db_storage."""
    if not os.path.isdir(root):
        return []
    out = []
    for name in os.listdir(root):
        cand = os.path.join(root, name, "db_storage")
        if os.path.isdir(cand) and _has_message_db(cand):
            out.append(name)
    return sorted(out)


def _scan_drives(max_depth: int = 3) -> list[str]:
    """Look for a directory literally named xwechat_files on fixed drives."""
    found: list[str] = []
    for letter in string.ascii_uppercase:
        base = f"{letter}:\\"
        if not os.path.isdir(base):
            continue
        stack = [(base, 0)]
        while stack:
            cur, depth = stack.pop()
            if depth > max_depth:
                continue
            try:
                with os.scandir(cur) as it:
                    for e in it:
                        if not e.is_dir(follow_symlinks=False):
                            continue
                        low = e.name.lower()
                        if low == "xwechat_files":
                            found.append(e.path)
                            continue
                        if low in SKIP_DIRS or low.startswith("."):
                            continue
                        stack.append((e.path, depth + 1))
            except (PermissionError, OSError):
                continue
    return found


def _from_wechat_settings() -> list[str]:
    """Older clients record the data path in ini files; use as a hint only."""
    hints = []
    for pattern in (
        os.path.expandvars(r"%APPDATA%\Tencent\WeChat\All Users\config\*.ini"),
        os.path.expandvars(r"%APPDATA%\Tencent\xwechat\config\*.ini"),
    ):
        for ini in glob.glob(pattern):
            try:
                with open(ini, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        for token in ("FileSavePath", "SavePath", "XWeChatFilesPath"):
                            if line.startswith(token):
                                val = line.split("=", 1)[-1].strip()
                                if val and os.path.isdir(val):
                                    hints.append(val)
            except OSError:
                continue
    return hints


def candidates() -> list[str]:
    cands: list[str] = []
    home = os.path.expanduser("~")
    cands += [
        os.path.join(home, "Documents", "xwechat_files"),
        os.path.join(home, "OneDrive", "Documents", "xwechat_files"),
        os.path.join(home, "Documents", "WeChat Files"),
    ]
    cands += _from_wechat_settings()
    for c in cands:
        c = os.path.normpath(c)
        if os.path.isdir(c) and accounts_in(c):
            yield c
    for found in _scan_drives():
        if accounts_in(found):
            yield os.path.normpath(found)


def resolve_root(explicit: str | None = None, cached: str | None = None) -> str | None:
    """First账号-bearing candidate, honouring explicit path and cached value."""
    for p in (explicit, cached):
        if p and os.path.isdir(p):
            if accounts_in(p):
                return os.path.normpath(p)
    seen = set()
    for c in candidates():
        if c in seen:
            continue
        seen.add(c)
        return c
    return None


def db_storage_of(root: str, account: str) -> str:
    return os.path.join(root, account, "db_storage")


def newest_account(root: str) -> str | None:
    """Most recently written account = the one currently logged in."""
    best, best_ts = None, -1.0
    for acc in accounts_in(root):
        db = os.path.join(db_storage_of(root, acc), "message", "message_0.db")
        try:
            ts = os.path.getmtime(db)
        except OSError:
            continue
        if ts > best_ts:
            best, best_ts = acc, ts
    return best


class Config:
    """Tiny json-backed cache so the launcher remembers discovered paths."""

    def __init__(self, path: str):
        self.path = path
        self.data: dict = {}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except (OSError, ValueError):
                self.data = {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, **kw) -> None:
        self.data.update(kw)
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass


def human_time(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
