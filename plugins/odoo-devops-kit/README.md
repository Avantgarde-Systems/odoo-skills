# Odoo DevOps Kit

Skills for Claude Code and OpenAI Codex that look after Odoo 17-20 servers.

- `odoo-server-audit`: checks a production server: `odoo.conf` (workers, limits, database manager, master
  password, dbfilter, proxy mode), what the server shows over HTTP (database manager and list, version, HTTPS,
  headers), the reverse proxy and websocket route, PostgreSQL, backups and the host. Reports findings by level with
  the exact config change, and changes nothing without your go-ahead.

- `odoo-log-triage`: groups an Odoo log by cause with the custom-code frame that raised each error, finds worker
  kills, cron failures, database locks and the slowest requests, and explains the fixes in order of impact.

- `odoo-staging-copy`: copies a production database and filestore with Odoo's own commands, neutralizes the copy,
  then finds and fixes what neutralization misses: custom modules' API keys and endpoints, external file storage,
  inboxes, queue jobs, the base URL.

- `odoo-backup-drill`: restores the latest backup into a throwaway database and proves it: filestore present,
  how old the data is, record counts against production, restore time, and the exact steps for your runbook.

- `odoo-db-health`: a read-only health report straight from PostgreSQL: pending modules that stop the crons, size,
  vacuum, indexes, attachments, the mail queue, overdue and failing crons, housekeeping tables and locks.

- `odoo-docker-production`: make a docker compose deployment production-ready: ports, volumes for the filestore
  and the database, secrets, health checks, logs, odoo.conf, and a tested stack with nginx, TLS and websocket.

Install in Claude Code:

```
/plugin install odoo-devops-kit --marketplace Avantgarde-Systems/odoo-skills
```

Then ask "audit my Odoo server" or "why is Odoo slow? here is the log". For Codex and other agents see
https://github.com/Avantgarde-Systems/odoo-skills.

The helper scripts only read the files you point them at and send ordinary HTTP requests to the server you name.
Nothing is collected or sent anywhere else. Use them only on servers you run.

Made by Avantgarde Systems (https://avantgarde.systems). Our Odoo addons:
https://apps.odoo.com/apps/modules/browse?author=Avantgarde%20Systems. MIT licence. Odoo is a trademark of
Odoo S.A.; this project is not affiliated with or endorsed by Odoo S.A.
