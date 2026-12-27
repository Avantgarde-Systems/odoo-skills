#!/usr/bin/env python3
"""Summarise an Odoo 17-20 server log: grouped errors and warnings with their tracebacks, worker restarts and
timeouts, cron failures, database problems and the slowest requests.

Usage:
    log_triage.py odoo.log [more.log ...] [--since "2026-12-27 10:00"] [--db NAME] [--top 15] [--json]
    docker compose logs --no-color odoo | log_triage.py -
    journalctl -u odoo --since today -o cat | log_triage.py -

Reads the files only. Part of odoo-devops-kit by Avantgarde Systems (MIT).
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict

LINE = re.compile(r"^(?:\S+\s+\|\s+)?(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (\d+) (DEBUG|INFO|WARNING|ERROR|CRITICAL) "
                  r"(\S+) ([\w.]+): (.*)$")
HTTP = re.compile(r'"(\w+) (\S+) HTTP/[\d.]+" (\d{3}) \S+ (\d+) ([\d.]+) ([\d.]+)')
PREFIX = re.compile(r"^\S+\s+\|\s?")   # docker compose "service-1  | "
NUM = re.compile(r"\b\d+\b|0x[0-9a-f]+|'[^']{0,80}'|\"[^\"]{0,80}\"")

WORKER = [
    ("memory limit", re.compile(r"virtual memory limit|Virtual memory limit|Server memory limit")),
    ("cpu limit", re.compile(r"CPU time limit")),
    ("real time limit", re.compile(r"virtual real time limit|timeout after \d+s")),
    ("max requests (normal recycling)", re.compile(r"[Mm]ax request")),
    ("cron worker max age", re.compile(r"[Mm]ax age")),
]
DB = re.compile(r"OperationalError|could not serialize|deadlock detected|SerializationFailure|"
                r"too many connections|remaining connection slots|PoolError|connection pool is full|"
                r"server closed the connection|canceling statement due to|LockNotAvailable")
CRON = re.compile(r"Exception in cron|server action .* failed|Call from cron|Job .* timed out|"
                  r"has been disabled", re.I)


EXC = re.compile(r"^([A-Za-z_][\w.]*(Error|Exception|Warning|Exit|Fault|Interrupt)\b|(ERROR|FATAL):)")
CORE = re.compile(r"/(site|dist)-packages/odoo/(?!addons/(?!base/|web/|mail/|bus/))|/odoo/odoo/|/usr/lib/python3[\d.]*/")
NOISE = re.compile(r"Skipping database \S+ as its base version is not|Skipping database \S+ because of modules")


def signature(logger, msg, tb):
    last = next((l.strip() for l in reversed(tb) if EXC.match(l.strip())),
                next((l.strip() for l in reversed(tb) if l.strip()), ""))
    head = NUM.sub("#", msg)[:160]
    return f"{logger}: {head}" + (f" | {NUM.sub('#', last)[:160]}" if last else "")


def where(tb):
    """The deepest frame outside Odoo core and the Python library, else the deepest frame."""
    frames = re.findall(r'File "([^"]+)", line (\d+), in (\S+)', "\n".join(tb))
    for path, line, func in reversed(frames):
        if not CORE.search(path):
            return f"{path}:{line} in {func}"
    return f"{frames[-1][0]}:{frames[-1][1]} in {frames[-1][2]}" if frames else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--since")
    ap.add_argument("--db")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    groups = {}
    levels = Counter()
    workers = Counter()
    cron, dbp, noise = [], Counter(), Counter()
    slow, statuses = [], Counter()
    first = last = None
    current = None

    def lines():
        for f in a.files:
            stream = sys.stdin if f == "-" else open(f, encoding="utf-8", errors="replace")
            for raw in stream:
                yield PREFIX.sub("", raw.rstrip("\n"), count=1) if not LINE.match(raw) else raw.rstrip("\n")

    for line in lines():
        m = LINE.match(line)
        if not m:
            if current is not None:
                current["tb"].append(line)
            continue
        ts, pid, level, db, logger, msg = m.groups()
        current = None
        if a.since and ts < a.since or a.db and db != a.db:
            continue
        first = first or ts
        last = ts
        levels[level] += 1
        for name, rx in WORKER:
            if rx.search(msg):
                workers[name] += 1
        h = HTTP.search(msg) if logger == "werkzeug" else None
        if h:
            method, path, status, qc, qt, rt = h.groups()
            statuses[status[0] + "xx"] += 1
            slow.append((float(qt) + float(rt), int(qc), float(qt), method, path.split("?")[0], status, ts, db))
            continue
        if DB.search(msg):
            dbp[NUM.sub("#", msg)[:140]] += 1
        if level in ("WARNING", "ERROR", "CRITICAL"):
            rec = {"ts": ts, "db": db, "logger": logger, "level": level, "msg": msg, "tb": []}
            current = rec
            if NOISE.search(msg):
                noise[NUM.sub("#", msg)[:120]] += 1
                continue
            if CRON.search(msg):
                cron.append(rec)
            groups.setdefault(id(rec), rec)

    # group after tracebacks are complete
    grouped = defaultdict(lambda: {"count": 0, "first": None, "last": None, "dbs": set()})
    for rec in groups.values():
        if any(DB.search(l) for l in rec["tb"]):
            dbp[NUM.sub("#", next(l for l in rec["tb"] if DB.search(l)).strip())[:140]] += 1
        key = (rec["level"], signature(rec["logger"], rec["msg"], rec["tb"]))
        g = grouped[key]
        g["count"] += 1
        g["first"] = g["first"] or rec["ts"]
        g["last"] = rec["ts"]
        g["dbs"].add(rec["db"])
        g.setdefault("example", rec)
    order = {"CRITICAL": 0, "ERROR": 1, "WARNING": 2}
    ranked = sorted(grouped.items(), key=lambda kv: (order[kv[0][0]], -kv[1]["count"]))
    slow.sort(reverse=True)
    by_path = defaultdict(list)
    for total, qc, qt, method, path, status, ts, db in slow:
        by_path[f"{method} {path}"].append(total)

    if a.json:
        print(json.dumps({
            "period": [first, last], "levels": levels, "http_status": statuses, "workers": workers,
            "database": dbp, "ignored": noise, "cron": [{k: r[k] for k in ("ts", "db", "msg")} for r in cron[: a.top]],
            "groups": [{"level": k[0], "signature": k[1], "count": g["count"], "first": g["first"],
                        "last": g["last"], "dbs": sorted(g["dbs"]), "where": where(g["example"]["tb"]),
                        "traceback": g["example"]["tb"][-25:]} for k, g in ranked[: a.top * 2]],
            "slowest": [{"seconds": round(s[0], 3), "queries": s[1], "sql_seconds": s[2], "request": f"{s[3]} {s[4]}",
                         "status": s[5], "ts": s[6], "db": s[7]} for s in slow[: a.top]],
        }, default=sorted, indent=1))
        return

    print(f"Period: {first} .. {last}")
    print("Lines by level: " + ", ".join(f"{k} {v}" for k, v in sorted(levels.items())))
    if statuses:
        print("HTTP: " + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    if workers:
        print("\nWorker events: " + ", ".join(f"{k}: {v}" for k, v in workers.most_common()))
    if dbp:
        print("\nDatabase problems:")
        for k, v in dbp.most_common(a.top):
            print(f"  {v:5}x {k}")
    if cron:
        print(f"\nCron problems ({len(cron)}):")
        for r in cron[-a.top:]:
            exc = next((l.strip() for l in reversed(r["tb"]) if EXC.match(l.strip())), "")
            print(f"  {r['ts']} [{r['db']}] {r['msg'][:120]}{(' -> ' + exc[:160]) if exc else ''}")
    if noise:
        print("\nIgnored (normal when several Odoo versions share one PostgreSQL server):")
        for k, v in noise.most_common(3):
            print(f"  {v:5}x {k}")
    print(f"\nError and warning groups ({len(ranked)}):")
    for (level, sig), g in ranked[: a.top * 2]:
        ex = g["example"]
        print(f"\n{level} x{g['count']}  {g['first']} .. {g['last']}  db: {', '.join(sorted(g['dbs']))[:80]}")
        print(f"  {sig[:300]}")
        w = where(ex["tb"])
        if w:
            print(f"  at {w}")
        if ex["tb"]:
            for l in ex["tb"][-6:]:
                print(f"    {l[:200]}")
    if slow:
        print(f"\nSlowest requests (seconds total = SQL + Python; queries):")
        for total, qc, qt, method, path, status, ts, db in slow[: a.top]:
            print(f"  {total:8.2f}s  sql {qt:7.2f}s  {qc:6} q  {status} {method} {path[:90]}  {ts} [{db}]")
        avg = sorted(((sum(v) / len(v), len(v), k) for k, v in by_path.items() if len(v) >= 3), reverse=True)
        if avg:
            print("\nSlowest endpoints by average (at least 3 calls):")
        for mean, n, k in avg[: a.top]:
            print(f"  {mean:8.2f}s avg  {n:6} calls  {k[:100]}")


if __name__ == "__main__":
    main()
