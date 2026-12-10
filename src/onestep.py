#!/usr/bin/env python3
"""One-step WeChat 4.x dump: kill -> relaunch -> hook -> press login -> decrypt -> report.

Run `python src/onestep.py --help` for the full option list.
Nothing is uploaded anywhere; every artifact stays on this machine.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ctypes  # noqa: E402

import paths  # noqa: E402
import winproc  # noqa: E402


def enable_dpi_awareness() -> None:
    """Make GetWindowRect and UI Automation agree on pixel coordinates.

    Without this, scaled displays report control rects ~25% larger than the
    window rect, and any coordinate fallback lands in the wrong place.
    """
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


REQUIRED = {"frida": "frida", "Crypto": "pycryptodome"}
OPTIONAL = {"uiautomation": "uiautomation"}

CONFIG_PATH = os.path.join(ROOT, "config.json")
CACHE_DIR = os.path.join(ROOT, ".cache")
KEY_PATH = os.path.join(CACHE_DIR, "key.txt")


# --------------------------------------------------------------------------- #
# logging / deps
# --------------------------------------------------------------------------- #
def log(msg: str = "") -> None:
    print(msg, flush=True)


def step(n: int, total: int, msg: str) -> None:
    log(f"\n[{n}/{total}] {msg}")


def ensure_deps(auto: bool = True) -> None:
    missing = []
    for module, package in REQUIRED.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if missing:
        if not auto:
            raise SystemExit(f"missing dependencies: {', '.join(missing)}\n"
                             f"install with: pip install {' '.join(missing)}")
        log(f"   installing: {' '.join(missing)}")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *missing], check=False)
        for module in REQUIRED:
            try:
                __import__(module)
            except ImportError as exc:
                raise SystemExit(f"dependency install failed for {module}: {exc}") from exc
    for module, package in OPTIONAL.items():
        try:
            __import__(module)
        except ImportError:
            if auto:
                log(f"   installing optional: {package} (login button automation)")
                subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", package], check=False)


# --------------------------------------------------------------------------- #
# key handling
# --------------------------------------------------------------------------- #
def load_cached_key() -> str | None:
    try:
        with open(KEY_PATH, "r", encoding="ascii") as f:
            key = f.read().strip()
        return key if len(key) == 64 else None
    except OSError:
        return None


def save_key(key: str) -> None:
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(KEY_PATH, "w", encoding="ascii") as f:
        f.write(key + "\n")
    try:
        os.chmod(KEY_PATH, 0o600)
    except OSError:
        pass


def mask(key: str) -> str:
    return f"{key[:4]}…{key[-4:]} ({len(key)} hex)"


# --------------------------------------------------------------------------- #
# extraction
# --------------------------------------------------------------------------- #
def acquire_key(args, data_root: str, account: str) -> str:
    import hook

    verify_db = hook.pick_verify_db(data_root, account)
    log(f"   verify against: {verify_db}")

    cached = load_cached_key()
    if cached and not args.force_key:
        if hook.verify_key(bytes.fromhex(cached), verify_db):
            log(f"   cached key still valid: {mask(cached)}")
            return cached
        log("   cached key no longer works, re-extracting")

    exe = args.wechat_exe or winproc.find_wechat_exe()
    if not exe:
        raise SystemExit("cannot find Weixin.exe; pass --wechat-exe")

    if not args.no_kill:
        if not args.yes:
            log("   WeChat will be closed and restarted. Press Enter to continue, Ctrl+C to abort.")
            try:
                input()
            except EOFError:
                pass
        killed = winproc.kill_all()
        log(f"   closed: {', '.join(killed) if killed else 'nothing running'}")
        winproc.wait_until_gone()
        log(f"   relaunching: {exe}")
        winproc.launch(exe)
    else:
        log("   --no-kill: attaching to the running client")

    pid = None
    deadline = time.time() + args.startup_timeout
    while time.time() < deadline:
        pid = winproc.main_pid()
        if pid:
            break
        time.sleep(0.04)
    if not pid:
        raise SystemExit("WeChat did not start; launch it manually and retry")
    log(f"   attached pid {pid}")

    state = {"clicks": 0, "last": 0.0, "start": time.time(), "methods": set()}

    def on_tick() -> None:
        import clicker
        if args.no_click:
            return
        waited = time.time() - state["start"]
        if waited < args.click_after:
            return
        if state["clicks"] >= args.max_clicks:
            return
        if time.time() - state["last"] < 2.5:
            return
        pids = winproc.find_pids()
        win = winproc.find_wechat_window(pids)
        if not win:
            return
        state["last"] = time.time()
        state["clicks"] += 1
        desc = clicker.press_login(win["hwnd"], win["pid"], verbose=args.verbose,
                                   dry_run=args.dry_run, allow_coords=args.aggressive_click)
        if desc:
            state["methods"].add(desc)
            log(f"   pressed login button via {desc} (#{state['clicks']})")

    log("   hooking SHA-512, waiting for PBKDF2 key material...")
    try:
        key = hook.hook_pid(pid, verify_db, timeout=args.key_timeout,
                            on_tick=on_tick, verbose=args.verbose)
    except hook.HookError as exc:
        hint = ""
        if "timed out" in str(exc):
            hint = ("\n  hints:\n"
                    "   - make sure WeChat is logged in on this machine\n"
                    "   - if the client sits on the login screen, add --aggressive-click\n"
                    "   - try a longer window: --key-timeout 300")
        raise SystemExit(f"key extraction failed: {exc}{hint}") from exc

    save_key(key)
    log(f"   key captured: {mask(key)}  (saved to .cache/key.txt)")
    return key


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="onestep",
        description="One-step WeChat 4.x chat dump (local only).",
    )
    p.add_argument("--data-root", help="directory containing xwechat_files")
    p.add_argument("--account", help="account dir, e.g. wxid_xxx_abcd (default: newest)")
    p.add_argument("--out", default=os.path.join(ROOT, "dump"), help="output directory")
    p.add_argument("--wechat-exe", help="path to Weixin.exe")
    p.add_argument("--key-timeout", type=float, default=180.0, help="seconds to wait for the key")
    p.add_argument("--startup-timeout", type=float, default=60.0, help="seconds to wait for WeChat to start")
    p.add_argument("--force-key", action="store_true", help="ignore cached key")
    p.add_argument("--no-kill", action="store_true", help="attach to the running client")
    p.add_argument("--no-click", action="store_true", help="never touch the mouse")
    p.add_argument("--aggressive-click", action="store_true",
                   help="allow blind coordinate clicks if no button is found")
    p.add_argument("--click-after", type=float, default=8.0,
                   help="seconds to wait before trying the login button")
    p.add_argument("--max-clicks", type=int, default=10, help="login button attempts")
    p.add_argument("--no-decrypt", action="store_true", help="extract the key only")
    p.add_argument("--resume", action="store_true", help="skip already-decrypted databases")
    p.add_argument("--no-install", action="store_true", help="do not auto-install dependencies")
    p.add_argument("--list", action="store_true", help="list detected accounts and exit")
    p.add_argument("--list-buttons", action="store_true", help="debug: dump UIA buttons")
    p.add_argument("--dry-run", action="store_true", help="never click, only report")
    p.add_argument("-y", "--yes", action="store_true", help="do not prompt")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    args = build_parser().parse_args(argv)
    enable_dpi_awareness()
    cfg = paths.Config(CONFIG_PATH)

    if args.list_buttons:
        import clicker
        win = winproc.find_wechat_window(winproc.find_pids())
        if not win:
            print("no visible WeChat window found")
            return 1
        print(f"WeChat window: {win['title']!r} rect={win['rect']}")
        clicker.dump_buttons(hwnd=win["hwnd"])
        return 0

    log("=" * 62)
    log("  WeChat one-step dump  ·  everything stays on this machine")
    log("=" * 62)

    step(1, 5, "dependencies")
    ensure_deps(auto=not args.no_install)
    log("   ok")

    step(2, 5, "locating WeChat data")
    data_root = paths.resolve_root(args.data_root, cfg.get("data_root"))
    if not data_root:
        raise SystemExit("cannot find xwechat_files; pass --data-root <path>")
    accounts = paths.accounts_in(data_root)
    if not accounts:
        raise SystemExit(f"no account with db_storage under {data_root}")
    account = args.account or cfg.get("account") or paths.newest_account(data_root)
    if account not in accounts:
        raise SystemExit(f"account {account} not in {accounts}")
    cfg.set(data_root=data_root, account=account)
    log(f"   root: {data_root}")
    log(f"   account: {account}")
    log(f"   accounts found: {', '.join(accounts)}")
    if args.list:
        for acc in accounts:
            db = paths.db_storage_of(data_root, acc)
            n = len([f for f in os.listdir(os.path.join(db, "message"))
                     if f.endswith(".db")]) if os.path.isdir(os.path.join(db, "message")) else 0
            log(f"     - {acc}  ({n} message dbs)")
        return 0

    db_storage = paths.db_storage_of(data_root, account)

    step(3, 5, "extracting the raw key")
    if args.dry_run and not load_cached_key():
        log("   dry-run with no cached key: stopping here")
        return 0
    key = acquire_key(args, data_root, account)

    if args.no_decrypt:
        log("\n--no-decrypt: key only, done.")
        return 0

    step(4, 5, "decrypting databases")
    import decrypt
    out_root = os.path.abspath(args.out)
    target = os.path.join(out_root, "decrypted")
    result = decrypt.decrypt_tree(key, db_storage, target,
                                 resume=args.resume, verbose=args.verbose)
    log(f"   {result['decrypted']}/{result['total']} decrypted, "
        f"{result['skipped']} skipped"
        + (f", {result['resumed']} already present" if result["resumed"] else ""))
    if result["decrypted"] == 0:
        raise SystemExit("nothing decrypted - wrong key or unsupported client version")

    step(5, 5, "building the report")
    import report
    stat = report.analyze(target)
    md_path, json_path = report.write(stat, out_root)
    m = stat["messages"]
    c = stat["chats"]
    log(f"   messages: {m['total']:,}  ({m['start']} .. {m['end']})")
    log(f"   chats: {c['total']:,} total / {c['groups']:,} groups / {c['private']:,} private")
    log(f"   report: {md_path}")

    log("\n" + "=" * 62)
    log("  done")
    log(f"  plaintext store : {target}")
    log(f"  report          : {md_path}")
    log(f"  raw key cache   : {KEY_PATH}  (do not share)")
    log("=" * 62)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
