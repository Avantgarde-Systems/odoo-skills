---
name: odoo-db-health
description: Health check of an Odoo 17-20 database, read-only - size and biggest tables, dead rows and vacuum, unused and missing indexes, attachments in the database versus the filestore, the mail queue, overdue and failing scheduled actions, housekeeping tables (bus, logging, queue jobs, wizards), modules stuck in a pending state, long transactions and locks - with the cause and fix for each finding. Use when the user asks whether an Odoo database is healthy, why it grows, why mails or crons stop, before an upgrade or migration, or for a periodic maintenance check.
argument-hint: "[database name]"
---

# Odoo database health check

Read-only: every check is a SELECT in a read-only session. Fixes are proposed and applied only with the user's
go-ahead, on a copy first when they touch data.

## 1. Run the report

```bash
python3 scripts/db_health.py --psql "psql -d <db>"
python3 scripts/db_health.py --psql "docker compose exec -T db psql -U odoo -d <db>"
```

(`scripts/` is this skill's folder; any psql command that reaches the database works, the script adds its own
flags.) It talks to PostgreSQL only, in a read-only session, and never loads Odoo. That matters: loading the
registry (`odoo shell`, a server restart) carries out pending module installs and upgrades, so do not use
`odoo shell` for this check, and do not restart Odoo before reading the Modules section.

Also look at what the report cannot see: the Odoo log of the last day (see odoo-log-triage) and, with Docker,
whether `/var/lib/odoo` is on a named volume or bind mount (`docker compose config` shows mounts; it also prints
passwords from the environment, so read it without echoing secrets). Attachments counted in the database with no
filestore folder under `<data_dir>/filestore/<db>` means lost files.

The report prints these sections and a list of findings by level:

| Section | What it tells |
|---|---|
| Size | database size, PostgreSQL version, the 15 biggest tables with row estimates |
| Dead rows and vacuum | tables where autovacuum is behind |
| Indexes | big indexes never used, tables read by full scans, many2one columns on big tables without an index |
| Attachments | files in the filestore versus inside the database, the models that hold the most |
| Mail queue | failed (`exception`) and waiting (`outgoing`) e-mails |
| Scheduled actions | active crons overdue by over an hour, crons failing repeatedly (`failure_count`, 18+) |
| Housekeeping tables | `bus_bus`, `ir_logging`, `mail_tracking_value`, `queue_job`, big wizard tables |
| Modules | modules left in `to install` / `to upgrade` / `to remove` (crons skip the database meanwhile) |
| Long transactions and locks | sessions open for over 5 minutes, sessions waiting for locks |

Statistics (`idx_scan`, `seq_scan`, dead rows) count since the last statistics reset; a freshly restored database
has none yet, so say so instead of concluding.

## 2. Explain and fix

For each finding: what it means for the users, the likely cause, and the fix. Common ones:

- **Modules pending**: an interrupted install or update. While a module is `to install` / `to upgrade` /
  `to remove`, the cron runner skips the database (log: "Skipping database ... because of modules to
  install/upgrade/remove."); once the oldest due job is over 5 hours late, Odoo resets the states itself, and the
  next registry load (restart, `odoo shell`) carries out pending upgrades. Run
  `odoo -d <db> -u <module> --stop-after-init` for the module (on a copy first if it is an upgrade with
  migrations); never set the state by SQL without knowing why it stopped.
- **Overdue crons**: no cron worker (`max_cron_threads = 0`, or the database is excluded by `dbfilter` /
  `db_name` on the server running crons), a job holding the cron lock, or pending modules. The log shows which.
- **Failing crons / mails**: the log has the traceback; mail exceptions show the SMTP error on each mail.
- **Dead rows**: tune autovacuum for that table or run `VACUUM (ANALYZE) <table>` in a quiet hour; a long
  transaction (last section) often blocks vacuum.
- **Attachments in the database**: set `ir_attachment.location` to `file` and move them
  (`env["ir.attachment"].force_storage()` in odoo shell as an administrator, after a backup).
- **Full scans / missing indexes**: find the query (slow request log, `pg_stat_statements`) and add the index in
  the module (`index=True`), not by hand in production.
- **Housekeeping tables**: check that the cleaning crons run (`base.autovacuum_job`, bus cleanup, queue job
  cleanup) before deleting anything.

## 3. Report

One line on the overall state, then the findings by level with the evidence (numbers from the report), the cause
and the proposed fix, and what to watch next time. Offer to repeat the check after the fixes.
