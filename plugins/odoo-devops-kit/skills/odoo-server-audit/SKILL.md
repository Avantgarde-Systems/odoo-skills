---
name: odoo-server-audit
description: Audit an Odoo 17-20 production server - odoo.conf (workers, memory and time limits, database manager, master password, dbfilter, proxy mode), what the server exposes over HTTP (database manager and list, version, HTTPS redirect, headers), the reverse proxy (nginx/Caddy/Traefik, websocket on 8072), PostgreSQL, backups, logs and the host. Use when the user asks to check, harden or tune an Odoo server or deployment, prepare it for production, or find why it is slow or unstable, or shares an odoo.conf, docker-compose or nginx config.
argument-hint: "[path to odoo.conf or server URL]"
---

# Audit an Odoo server

Read-only by default: collect, check, report, and change nothing until the user agrees to each change. Work only
on servers the user runs; the HTTP probe sends ordinary requests to public endpoints and no attacks.

## 1. Collect

Ask for what is missing, or read it when Claude runs on the server:

- `odoo.conf` (often `/etc/odoo/odoo.conf`, or the `-c`/environment of the container) and how Odoo is started
  (systemd unit, `docker-compose.yml`, command line flags override the file).
- The public URL.
- The reverse proxy config (`/etc/nginx/sites-enabled/*`, Caddyfile, Traefik labels).
- Server size (`nproc`, `free -g`, `df -h`), Odoo version (`odoo --version`), PostgreSQL version and where it runs.
- How backups are made and where they go.

Never print passwords or keys back to the user: say "set" or "trivial", not the value.

## 2. Run the checks

```bash
python3 scripts/config_audit.py /etc/odoo/odoo.conf --cpus 4 --ram-gb 8 --behind-proxy yes
python3 scripts/http_probe.py https://erp.example.com
```

(`scripts/` is this skill's folder.) `config_audit.py` reports findings by level and a suggested performance block;
`http_probe.py` checks what anyone on the internet can see. Command line flags in the service file override
`odoo.conf`: read them too before trusting the file.

Then go through `references/production-checklist.md` for what the scripts cannot see: the proxy config, the
websocket route, PostgreSQL settings, backups, logs, updates, firewall, the filestore.

## 3. Report

- Verdict in one line (for example "exposed: the database manager is public").
- Findings by level: **High** (data loss or takeover possible now), **Medium**, **Low**, each with the evidence
  (file and line, or the URL and answer) and the exact change: the config line, the nginx block, the command.
- A suggested `odoo.conf` performance block for this server's CPU and RAM, with the reasoning.
- What you could not check.

Offer to apply the changes one by one. Before editing a config: back it up (`cp odoo.conf odoo.conf.bak-<date>`),
show the diff, and say what needs a restart. Never restart a production service or drop anything without the
user's explicit go-ahead.
