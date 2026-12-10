"""Grab the WeChat 4.x raw database key by hooking the SHA-512 entry point.

Why this works: the SQLCipher key itself is protected (AES-NI round keys, secure
heap, wiped buffers), but the HMAC ipad block that PBKDF2 builds is plaintext
`key XOR 0x36`. Hook the SHA-512 block function, look at the 128-byte input, and
recover the key the moment the client derives it.

No key is ever printed by this module; only the caller sees the hex string.
"""
from __future__ import annotations

import glob
import hashlib
import os
import time

try:
    from Crypto.Cipher import AES
except ImportError:  # pragma: no cover
    AES = None

PAGE_SIZE = 4096
RESERVE = 80
SALT_SIZE = 16

HOOK_JS = r"""
var m = Process.findModuleByName("Weixin.dll");
if (!m) { send("ERRNO: Weixin.dll not loaded"); }
// 1) SHA-512 round constant K[0] = 0x428a2f98d728ae22 (little endian)
var kh = Memory.scanSync(m.base, m.size, "22 ae 28 d7 98 2f 8a 42");
if (!kh.length) { send("ERRNO: SHA512 K-table not found"); throw 0; }
var Ktab = kh[0].address;
// 2) find the lea reg,[rip+disp] whose target is the K-table
var lea = null;
["48 8d", "4c 8d"].forEach(function (op) {
  ["05", "0d", "15", "1d", "25", "2d", "35", "3d"].forEach(function (mr) {
    if (lea) return;
    try {
      Memory.scanSync(m.base, m.size, op + " " + mr).forEach(function (r) {
        if (lea) return;
        var ins = r.address, disp = ins.add(3).readS32();
        if (ins.add(7).add(disp).equals(Ktab)) lea = ins;
      });
    } catch (e) {}
  });
});
if (!lea) { send("ERRNO: K-table xref not found"); throw 0; }
// 3) function entry = first instruction after the 0xCC padding before the lea
var entry = null;
for (var b = 0; b < 8192; b++) {
  var a = lea.sub(b);
  try { if (new Uint8Array(a.sub(1).readByteArray(1))[0] === 0xCC) { entry = a; break; } } catch (e) {}
}
if (!entry) { send("ERRNO: sha512 entry not found"); throw 0; }
send("INFO: sha512 entry @ " + entry + " (rva " + entry.sub(m.base) + ")");

// 4) hook it: rdx points at the 128-byte block; HMAC ipad = key XOR 0x36 || 0x36*96
function ipadKey(ptr, pad) {
  try {
    var buf = new Uint8Array(ptr.readByteArray(128));
    for (var i = 32; i < 128; i++) if (buf[i] !== pad) return null;
    var s = "";
    for (var k = 0; k < 32; k++) s += ("0" + (buf[k] ^ pad).toString(16)).slice(-2);
    return s;
  } catch (e) { return null; }
}
var seen = {};
Interceptor.attach(entry, {
  onEnter: function () {
    var k = ipadKey(this.context.rdx, 0x36);
    if (k && !seen[k]) { seen[k] = 1; send("KEY:" + k); }
  }
});
send("INFO: hooked, waiting for PBKDF2 (raw key)");
"""


class HookError(RuntimeError):
    pass


def _page1(db_path: str) -> tuple[bytes, bytes, bytes]:
    with open(db_path, "rb") as f:
        page = f.read(PAGE_SIZE)
    if len(page) < PAGE_SIZE:
        raise HookError(f"db page too short: {db_path}")
    salt = page[:SALT_SIZE]
    iv = page[PAGE_SIZE - RESERVE: PAGE_SIZE - RESERVE + 16]
    ct = page[SALT_SIZE:SALT_SIZE + 16]
    return salt, iv, ct


def _header_ok(block: bytes) -> bool:
    return (len(block) >= 8 and block[0] == 0x10 and block[1] == 0x00
            and block[4] == 0x50 and block[5] == 0x40 and block[7] == 0x20)


def verify_key(key: bytes, db_path: str) -> bool:
    """True when the key decrypts page 1 of the given database."""
    if AES is None:
        raise HookError("pycryptodome missing: pip install pycryptodome")
    salt, iv, ct = _page1(db_path)
    enc = hashlib.pbkdf2_hmac("sha512", key, salt, 256000, 32)
    try:
        return _header_ok(AES.new(enc, AES.MODE_CBC, iv).decrypt(ct))
    except Exception:
        return False


def pick_verify_db(data_root: str, account: str | None = None) -> str:
    """message_0.db of the most recently written account (the logged-in one)."""
    pattern = os.path.join(data_root, "*", "db_storage", "message", "message_0.db")
    hits = glob.glob(pattern)
    if account:
        hits = [h for h in hits if os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(h)))) == account]
    if not hits:
        raise HookError(f"no message_0.db under {data_root}")
    hits.sort(key=os.path.getmtime, reverse=True)
    return hits[0]


def hook_pid(pid: int, verify_db: str, timeout: float = 180.0,
             on_tick=None, verbose: bool = False) -> str:
    """Attach to `pid`, hook SHA-512, return the verified 64-char raw key."""
    try:
        import frida
    except ImportError as exc:  # pragma: no cover
        raise HookError("frida missing: pip install frida") from exc

    salt, iv, ct = _page1(verify_db)

    def check(candidate_hex: str) -> str | None:
        try:
            key = bytes.fromhex(candidate_hex)
        except ValueError:
            return None
        if len(key) != 32:
            return None
        enc = hashlib.pbkdf2_hmac("sha512", key, salt, 256000, 32)
        try:
            if _header_ok(AES.new(enc, AES.MODE_CBC, iv).decrypt(ct)):
                return candidate_hex
        except Exception:
            return None
        return None

    device = frida.get_local_device()
    session = None
    for attempt in range(40):  # the process may still be initialising
        try:
            session = device.attach(pid)
            break
        except Exception as exc:
            if verbose:
                print(f"    [hook] attach retry {attempt + 1}: {exc}")
            time.sleep(0.25)
    if session is None:
        raise HookError(f"cannot attach to pid {pid}")

    state = {"key": None, "error": None, "ready": False}

    def on_message(message, data):
        if message.get("type") == "error":
            state["error"] = message.get("stack") or message.get("description")
            if verbose:
                print(f"    [hook] script error: {state['error']}")
            return
        if message.get("type") != "send":
            return
        payload = message.get("payload", "")
        if not isinstance(payload, str):
            return
        if payload.startswith("KEY:"):
            ok = check(payload[4:])
            if ok:
                state["key"] = ok
        elif payload.startswith("ERRNO:"):
            state["error"] = payload[6:]
            if verbose:
                print(f"    [hook] {payload}")
        elif verbose:
            print(f"    [hook] {payload}")

    script = session.create_script(HOOK_JS)
    script.on("message", on_message)
    try:
        script.load()
    except Exception as exc:
        try:
            session.detach()
        except Exception:
            pass
        raise HookError(f"frida script failed: {exc}") from exc

    deadline = time.time() + timeout
    last_tick = 0.0
    try:
        while time.time() < deadline:
            if state["key"]:
                return state["key"]
            if state["error"] and "hooked" not in (state["error"] or ""):
                # a hard script error means no point waiting
                if state["error"].startswith(("Weixin.dll", "SHA512", "K-table", "sha512")):
                    raise HookError(state["error"])
            now = time.time()
            if on_tick and now - last_tick >= 1.5:
                last_tick = now
                try:
                    on_tick()
                except Exception as exc:
                    if verbose:
                        print(f"    [hook] on_tick error: {exc}")
            time.sleep(0.05)
    finally:
        try:
            session.detach()
        except Exception:
            pass

    if state["error"]:
        raise HookError(state["error"])
    raise HookError("timed out waiting for the raw key (was WeChat logged in?)")
