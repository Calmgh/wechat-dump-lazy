"""Post-decrypt statistics: message counts, time span, chat breakdown."""
from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import sqlite3


def _ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _msg_tables(con: sqlite3.Connection) -> list[str]:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'"
    ).fetchall()
    return [r[0] for r in rows]


def analyze(db_storage: str) -> dict:
    msg_dir = os.path.join(db_storage, "message")
    shards = sorted(glob.glob(os.path.join(msg_dir, "message_[0-9]*.db")))
    total = 0
    lo = hi = None
    per_shard = []

    for shard in shards:
        con = _ro(shard)
        try:
            n = 0
            s_min = s_max = None
            for table in _msg_tables(con):
                row = con.execute(
                    f'SELECT COUNT(*), MIN(create_time), MAX(create_time) FROM "{table}"'
                ).fetchone()
                n += row[0]
                if row[1] and (s_min is None or row[1] < s_min):
                    s_min = row[1]
                if row[2] and (s_max is None or row[2] > s_max):
                    s_max = row[2]
            total += n
            if s_min and (lo is None or s_min < lo):
                lo = s_min
            if s_max and (hi is None or s_max > hi):
                hi = s_max
            per_shard.append({
                "file": os.path.basename(shard),
                "messages": n,
                "tables": len(_msg_tables(con)),
                "start": _date(s_min),
                "end": _date(s_max),
            })
        finally:
            con.close()

    chats = {"total": 0, "groups": 0, "private": 0, "with_messages": 0}
    names: set[str] = set()
    present: set[str] = set()
    for shard in shards:
        con = _ro(shard)
        try:
            try:
                for (u,) in con.execute("SELECT user_name FROM Name2Id"):
                    if u:
                        names.add(u)
            except sqlite3.Error:
                pass
            present |= set(_msg_tables(con))
        finally:
            con.close()
    if names:
        chats["total"] = len(names)
        chats["groups"] = sum(1 for x in names if x.endswith("@chatroom"))
        chats["private"] = chats["total"] - chats["groups"]
    chats["with_messages"] = len(present)

    return {
        "generated_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "db_storage": db_storage,
        "messages": {
            "total": total,
            "start": _date(lo),
            "end": _date(hi),
            "span_days": ((hi - lo) // 86400) if (lo and hi) else None,
            "shards": per_shard,
        },
        "chats": chats,
    }


def _date(ts: float | None) -> str | None:
    if not ts:
        return None
    return _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def to_markdown(stat: dict) -> str:
    m = stat["messages"]
    c = stat["chats"]
    lines = [
        "# WeChat dump report",
        "",
        f"- generated: {stat['generated_at']}",
        f"- source: `{stat['db_storage']}`",
        f"- messages: **{m['total']:,}**",
        f"- span: {m['start']} .. {m['end']}"
        + (f" ({m['span_days']} days)" if m.get("span_days") else ""),
        f"- chats: {c['total']:,} total / {c['groups']:,} groups / "
        f"{c['private']:,} private / {c['with_messages']:,} with messages",
        "",
        "| shard | messages | tables | range |",
        "|---|---:|---:|---|",
    ]
    for s in m["shards"]:
        lines.append(f"| {s['file']} | {s['messages']:,} | {s['tables']} | {s['start']} .. {s['end']} |")
    lines.append("")
    return "\n".join(lines)


def write(stat: dict, out_dir: str) -> tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    md_path = os.path.join(out_dir, "report.md")
    json_path = os.path.join(out_dir, "report.json")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(to_markdown(stat))
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(stat, f, ensure_ascii=False, indent=2)
    return md_path, json_path
