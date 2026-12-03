"""Remove a preserved set of sessions from the live Kilo session store (privacy-incident cleanup).

DESTRUCTIVE to the Kilo store. Owner-only tool: agents never run it with --apply. Generalised from an
incident-cleanup script of the source harness.

Sessions are taken from a preserved record folder (``sessions/<id>.jsonl`` file names), so no identifier or
content passes through a model. Child sessions are included. Every table that references a session is cleaned
(event log, sequences, parts, messages, todos, context, inputs, shares), then the session row. Prints counts only.

Kilo must be closed: the script refuses while a Kilo process runs or a session was updated in the last
10 minutes, unless --force.

usage: python privacy/kilo_session_purge.py RECORD_DIR [--apply] [--force] [--db PATH]
       (default is a dry run; default store ~/.local/share/kilo/kilo.db)
"""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_DB = Path.home() / ".local/share/kilo/kilo.db"


def session_tables(con) -> list[tuple[str, str]]:
    out = []
    for (name,) in con.execute("select name from sqlite_master where type='table'"):
        if name == "session":
            continue
        cols = {r[1] for r in con.execute(f'pragma table_info("{name}")')}
        for col in ("session_id", "root_session_id", "aggregate_id"):
            if col in cols:
                out.append((name, col))
                break
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    record = Path(argv[0])
    apply, force = "--apply" in argv, "--force" in argv
    db = Path(argv[argv.index("--db") + 1]) if "--db" in argv else DEFAULT_DB
    ids = {p.stem for p in (record / "sessions").glob("*.jsonl")}
    if not ids:
        print("no preserved sessions found; nothing to do")
        return 1
    con = sqlite3.connect(str(db), timeout=5)
    con.execute("pragma foreign_keys=off")
    frontier = set(ids)
    while frontier:  # children (sub-agent sessions)
        q = ",".join("?" * len(frontier))
        kids = {r[0] for r in con.execute(f"select id from session where parent_id in ({q})", tuple(frontier))}
        frontier = kids - ids
        ids |= kids
    present = {r[0] for r in con.execute(f"select id from session where id in ({','.join('?' * len(ids))})",
                                         tuple(ids))}
    recent = con.execute("select count(*) from session where time_updated > ?",
                         (int((time.time() - 600) * 1000),)).fetchone()[0]
    print(f"preserved sessions {len(ids)}; present in live store {len(present)}; "
          f"sessions updated in last 10 min {recent}")
    plan = []
    for table, col in session_tables(con):
        n = con.execute(f'select count(*) from "{table}" where "{col}" in ({",".join("?" * len(present))})',
                        tuple(present)).fetchone()[0] if present else 0
        plan.append((table, col, n))
        print(f"  {table}.{col}: {n} rows")
    if not apply:
        print("dry run; pass --apply to delete")
        return 0
    running = "kilo.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq kilo.exe"], capture_output=True,
                                           text=True, errors="replace").stdout.lower()
    if (recent or running) and not force:
        print(f"REFUSED: Kilo appears active (process running {running}); close every Kilo session first")
        return 2
    print(f"disk free {shutil.disk_usage(db.parent).free // 2**20} MB")
    with con:
        for table, col, n in plan:
            if n:
                con.execute(f'delete from "{table}" where "{col}" in ({",".join("?" * len(present))})',
                            tuple(present))
        con.execute(f"delete from session where id in ({','.join('?' * len(present))})", tuple(present))
    con.execute("pragma wal_checkpoint(TRUNCATE)")
    con.execute("vacuum")  # deleted pages are not left readable in the file
    ok = con.execute("pragma integrity_check").fetchone()[0]
    left = con.execute(f"select count(*) from session where id in ({','.join('?' * len(present))})",
                       tuple(present)).fetchone()[0]
    print(f"deleted; sessions left {left}; integrity {ok}")
    con.close()
    return 0 if ok == "ok" and left == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
