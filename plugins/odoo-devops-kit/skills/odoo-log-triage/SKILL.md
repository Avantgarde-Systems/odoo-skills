---
name: odoo-log-triage
description: Triage Odoo 17-20 server logs - group errors and warnings by cause with their tracebacks and the custom-code frame that raised them, spot worker restarts (memory, CPU, real-time limits), cron failures, database problems (locks, serialization, connections) and the slowest requests, then explain the likely cause and the fix. Use when the user shares or points to an Odoo log, journalctl or docker logs output, or asks why Odoo is slow, crashing, showing "Internal Server Error", restarting workers or failing scheduled actions.
argument-hint: "[log file, container or service name]"
---

# Triage Odoo logs

## 1. Get the log

- A file the user gives (`/var/log/odoo/odoo-server.log`, `logfile` in `odoo.conf`), or
- `docker compose logs --no-color --since 24h odoo > /tmp/odoo.log`, or
- `journalctl -u odoo --since "-24h" -o cat > /tmp/odoo.log`.

Ask for the time of the problem when the user knows it, and narrow to it with `--since`. Logs hold personal data
(e-mails, names, IPs): keep them local and quote only the lines that matter.

## 2. Summarise

```bash
python3 scripts/log_triage.py /tmp/odoo.log [--since "2026-12-27 09:00"] [--db prod] [--top 15]
```

(`scripts/` is this skill's folder; `-` reads stdin; `--json` for machine output.) It prints:

- counts by level and HTTP status;
- **worker events**: memory, CPU and real-time limits reached (recycling by "max request" is normal);
- **database problems**: lock timeouts, serialization failures, closed connections, pool exhaustion;
- **cron problems** with the exception behind each;
- **error and warning groups**: one line per distinct cause with its count, period, databases, the deepest frame
  outside Odoo core (usually the custom module to look at) and the end of one traceback;
- **slowest requests**: total seconds split into SQL time and query count, then the slowest endpoints on average.

Lines like "Skipping database X as its base version is not ..." are reported apart as ignored: they come from
several Odoo versions sharing one PostgreSQL server.

## 3. Investigate the top causes

Work from the most frequent and most recent ERROR groups down. For each:

1. Open the frame the script points at and read the code around it.
2. Match the pattern with `references/error-patterns.md` (memory kills, timeouts, `bad query`, serialization,
   access errors, missing modules, assets, mail, crons).
3. Check whether it is new: the first-seen time against deployments and module updates.
4. For slow requests: the query count and SQL share tell an N+1 loop (thousands of queries) from one heavy query
   (few queries, high SQL time) from Python work (low SQL time). Name the model and method from the URL
   (`/web/dataset/call_kw/<model>/<method>`).

Reproduce on a copy, never on production: a staging database (odoo-staging-copy skill) or a local one.

## 4. Report

- One line on the overall health (for example "one custom compute crashes the sale list 40 times an hour; workers
  hit the memory limit during the nightly report").
- The causes ranked by impact, each with the evidence (count, time range, the log line), the code location, the
  explanation, and the fix (code, config value or operation).
- What looks like noise and can be ignored.
- What to log or measure next if the cause is not clear (for example `--log-handler odoo.sql_db:DEBUG` on a
  staging copy, or `log_level = debug_sql` briefly).

Change nothing on the server without the user's go-ahead.
