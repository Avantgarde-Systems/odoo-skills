#!/usr/bin/env python3
"""Read-only health report of an Odoo 17-20 database, straight from PostgreSQL (standard library only).

    python3 db_health.py --psql "psql -d mydb"
    python3 db_health.py --psql "docker compose exec -T db psql -U odoo -d mydb"

It runs every query through the given psql command in a read-only session and never loads Odoo, so pending module
installs or upgrades stay untouched. Sections: modules, size and biggest tables, dead rows and vacuum, unused and
missing indexes, attachments, mail queue, scheduled actions, housekeeping tables, long transactions and locks.
Part of odoo-devops-kit by Avantgarde Systems (MIT).
"""
import argparse
import shlex
import subprocess
import sys

SEP = "\x1f"
findings = []
ap = argparse.ArgumentParser()
ap.add_argument("--psql", required=True, help="psql command that connects to the database")
PSQL = shlex.split(ap.parse_args().psql)


def conv(v):
    if v == "":
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def lit(v):
    return "'" + str(v).replace("'", "''") + "'"


def q(sql, params=None):
    for p in params or ():
        sql = sql.replace("%s", lit(p), 1)
    cmd = PSQL + ["-X", "-q", "-A", "-t", "-F", SEP, "-v", "ON_ERROR_STOP=1",
                  "-c", "SET default_transaction_read_only = on", "-c", sql]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"query failed: {r.stderr.strip()[-500:]}")
    return [tuple(conv(v) for v in line.split(SEP)) for line in r.stdout.splitlines() if line]


def has_table(name):
    return bool(q("SELECT 1 FROM information_schema.tables WHERE table_name = %s", [name]))


def has_column(table, column):
    return bool(q("SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
                  [table, column]))


def mb(n):
    return f"{(n or 0) / 1024 / 1024:,.0f} MB"


def flag(level, text):
    findings.append((level, text))


print("=== Modules")
pending = q("SELECT name, state FROM ir_module_module WHERE state IN ('to install', 'to upgrade', 'to remove')")
for name, state in pending:
    print(f"  {name}: {state}")
if pending:
    flag("HIGH", f"{len(pending)} modules stuck in a pending state: crons skip this database until it is fixed "
         "(run -u for them, or check why an install/upgrade stopped)")

print("\n=== Size")
total = q("SELECT pg_database_size(current_database())")[0][0]
print(f"database {q('SELECT current_database()')[0][0]}: {mb(total)}  (PostgreSQL {q('SHOW server_version')[0][0]})")
for name, size, rows in q("""
        SELECT c.relname, pg_total_relation_size(c.oid), c.reltuples::bigint
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind = 'r'
         ORDER BY 2 DESC LIMIT 15"""):
    print(f"  {name:40} {mb(size):>10}  ~{rows:,} rows")

print("\n=== Dead rows and vacuum (tables with over 10 000 dead rows)")
for name, live, dead, last_auto, last_vac in q("""
        SELECT relname, n_live_tup, n_dead_tup, last_autovacuum, last_vacuum FROM pg_stat_user_tables
         WHERE n_dead_tup > 10000 ORDER BY n_dead_tup DESC LIMIT 15"""):
    ratio = dead / max(live, 1)
    print(f"  {name:40} live {live:>12,}  dead {dead:>12,}  last autovacuum {last_auto or last_vac or 'never'}")
    if ratio > 0.2 and dead > 50000:
        flag("MEDIUM", f"{name}: {dead:,} dead rows ({ratio:.0%} of live): autovacuum is behind; check "
             "autovacuum settings or run VACUUM (ANALYZE) on it in a quiet hour")

print("\n=== Indexes")
unused = q("""
        SELECT s.relname, s.indexrelname, pg_relation_size(s.indexrelid)
          FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid = s.indexrelid
         WHERE s.idx_scan = 0 AND NOT i.indisunique AND NOT i.indisprimary
           AND pg_relation_size(s.indexrelid) > 50 * 1024 * 1024
         ORDER BY 3 DESC LIMIT 10""")
for table, index, size in unused:
    print(f"  unused since stats reset: {index} on {table} ({mb(size)})")
if unused:
    flag("INFO", f"{len(unused)} large indexes never used since the statistics were reset: check before dropping "
         "(statistics reset on restore; Odoo recreates its own indexes on update)")
seq = q("""
        SELECT relname, seq_scan, seq_tup_read, idx_scan, n_live_tup FROM pg_stat_user_tables
         WHERE n_live_tup > 100000 AND seq_scan > 1000 AND seq_tup_read / GREATEST(seq_scan, 1) > 50000
         ORDER BY seq_tup_read DESC LIMIT 10""")
for name, scans, read, idx, live in seq:
    print(f"  many full scans: {name}: {scans:,} sequential scans reading ~{read // max(scans, 1):,} rows each "
          f"({live:,} rows)")
    flag("MEDIUM", f"{name}: frequent full-table scans on {live:,} rows: a search or report filters on an "
         "unindexed column; find it with the slow request log or pg_stat_statements")
nofk = q("""
        SELECT c.conrelid::regclass::text, a.attname
          FROM pg_constraint c
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
          JOIN pg_class t ON t.oid = c.conrelid
         WHERE c.contype = 'f' AND array_length(c.conkey, 1) = 1 AND t.reltuples > 100000
           AND NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])
         ORDER BY t.reltuples DESC LIMIT 15""")
for table, col in nofk:
    print(f"  foreign key without index on a big table: {table}.{col}")
if nofk:
    flag("LOW", f"{len(nofk)} many2one columns on big tables without an index: deleting the referenced record "
         "or reading the one2many scans the table; add index=True on the field if it is used")

print("\n=== Attachments")
in_db = q("SELECT count(*), coalesce(sum(file_size), 0) FROM ir_attachment WHERE db_datas IS NOT NULL")[0]
in_fs = q("SELECT count(*), coalesce(sum(file_size), 0) FROM ir_attachment WHERE store_fname IS NOT NULL")[0]
print(f"  in the filestore: {in_fs[0]:,} files, {mb(in_fs[1])};  inside the database: {in_db[0]:,}, {mb(in_db[1])}")
if in_db[1] > 200 * 1024 * 1024:
    flag("MEDIUM", f"{mb(in_db[1])} of attachments stored inside the database (ir_attachment.location = db?): "
         "backups and the database grow; move them to the filestore")
for model, n, size in q("""
        SELECT coalesce(res_model, '(none)'), count(*), coalesce(sum(file_size), 0) FROM ir_attachment
         GROUP BY 1 ORDER BY 3 DESC LIMIT 8"""):
    print(f"  {model:40} {n:>9,} files {mb(size):>10}")

print("\n=== Mail queue")
if has_table("mail_mail"):
    for state, n, oldest in q("SELECT state, count(*), min(create_date) FROM mail_mail GROUP BY state ORDER BY 2 DESC"):
        print(f"  {state:12} {n:>9,}  oldest {oldest}")
        if state == "exception" and n > 0:
            flag("MEDIUM", f"{n} e-mails failed (state exception): see Settings > Technical > Emails; check the "
                 "outgoing server")
        if state == "outgoing" and n > 500:
            flag("MEDIUM", f"{n} e-mails waiting to be sent since {oldest}: the mail queue cron is stuck or slow")

print("\n=== Scheduled actions")
fail_col = has_column("ir_cron", "failure_count")
rows = q(f"""
        SELECT c.id, coalesce(c.cron_name::text, ''), c.nextcall, {'c.failure_count' if fail_col else '0'},
               c.nextcall < (now() at time zone 'UTC') - interval '1 hour'
          FROM ir_cron c WHERE c.active ORDER BY c.nextcall LIMIT 200""")
late = [r[:4] for r in rows if r[4] == "t"]
rows = [r[:4] for r in rows]
for cid, name, nextcall, fails in late[:10]:
    print(f"  overdue: #{cid} {name[:60]} next call {nextcall}")
if late:
    flag("MEDIUM", f"{len(late)} active scheduled actions overdue by more than an hour: no cron worker "
         "(max_cron_threads = 0?), a stuck job, or the database is skipped by dbfilter/db_name")
failing = [r for r in rows if r[3]]
for cid, name, nextcall, fails in failing[:10]:
    print(f"  failing: #{cid} {name[:60]} failed {fails} times in a row")
if failing:
    flag("MEDIUM", f"{len(failing)} scheduled actions failing repeatedly (18+ deactivates them after 5 failures "
         "over time); the log has the traceback")

print("\n=== Housekeeping tables")
for table, limit, hint in (("bus_bus", 200000, "bus messages are cleaned by a cron; check it runs"),
                           ("ir_logging", 500000, "ir_logging grows with server actions that log; clean old rows"),
                           ("mail_tracking_value", 5000000, "large chatter history; archive or keep"),
                           ("queue_job", 200000, "queue_job keeps done jobs; set its auto-cleanup")):
    if has_table(table):
        n = q(f'SELECT count(*) FROM "{table}"')[0][0]
        print(f"  {table:24} {n:>12,} rows")
        if n > limit:
            flag("LOW", f"{table}: {n:,} rows: {hint}")
transient = q("""
        SELECT m.model, c.reltuples::bigint FROM ir_model m
          JOIN pg_class c ON c.relname = replace(m.model, '.', '_')
         WHERE m.transient AND c.reltuples > 50000 ORDER BY 2 DESC LIMIT 5""")
for model, n in transient:
    print(f"  wizard table {model}: ~{n:,} rows")
    flag("LOW", f"wizard model {model} holds ~{n:,} rows: the autovacuum cron (base.autovacuum_job) cleans them; "
         "check it is active")

print("\n=== Long transactions and locks")
for pid, age, state, query in q("""
        SELECT pid, date_trunc('second', now() - xact_start), state, regexp_replace(left(query, 120), '[[:space:]]+', ' ', 'g') FROM pg_stat_activity
         WHERE datname = current_database() AND xact_start < now() - interval '5 minutes'
           AND pid <> pg_backend_pid() ORDER BY xact_start LIMIT 10"""):
    print(f"  pid {pid} open for {age} ({state}): {query}")
    flag("MEDIUM", f"transaction open for {age} (pid {pid}): it holds locks and blocks vacuum")
blocked = q("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'")[0][0]
if blocked:
    flag("MEDIUM", f"{blocked} sessions waiting for a lock right now")

order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
print("\n=== Findings")
for level, text in sorted(findings, key=lambda f: order[f[0]]):
    print(f"{level:6} {text}")
print(f"{len(findings)} findings")
