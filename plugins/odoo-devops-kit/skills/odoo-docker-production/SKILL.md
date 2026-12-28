---
name: odoo-docker-production
description: Build or review a docker compose deployment of Odoo 17-20 for production - published ports that bypass the firewall, missing or anonymous volumes for the filestore and the database, PostgreSQL 18's new data path, unpinned images, restart and health checks, log rotation, secrets, the mounted odoo.conf (master password, workers, proxy_mode, Odoo 20's http_interface) - with a stack (Odoo, PostgreSQL, nginx with TLS and websocket) that was started and probed. Use when the user deploys Odoo with Docker, asks to make a compose file production-ready, moves from a dev compose to a server, or Odoo in Docker loses files, gets 502 behind the proxy or breaks after a pull.
argument-hint: "[compose file or project folder]"
---

# Odoo on Docker in production

## 1. Check what exists

```bash
python3 scripts/compose_check.py                       # in the project folder
python3 scripts/compose_check.py -f docker-compose.yml -f docker-compose.prod.yml --project-dir /srv/odoo
```

(`scripts/` is this skill's folder.) It runs `docker compose config` itself and never prints environment values.
Do not run `docker compose config` yourself to show the user: it prints every password from `.env`.

The script finds the Odoo, PostgreSQL and proxy services and reports by level:

- **HIGH**: Odoo or PostgreSQL ports published on all interfaces (Docker's published ports bypass ufw and
  firewalld), `/var/lib/odoo` or the database without a volume of their own (after `down` + `up` they start
  empty), PostgreSQL 18 with the old volume path, `postgres` as Odoo's database user, `trust` authentication,
  missing or placeholder master password, Odoo 20 without `http_interface` behind a proxy container, PostgreSQL
  below the minimum for the Odoo version.
- **MEDIUM**: no restart policy, unpinned images, no odoo.conf mounted, weak or default passwords (never shown),
  `workers = 0`, `proxy_mode` off behind a proxy, anonymous volumes, root user.
- **LOW**: no log rotation, no health checks, `depends_on` without `service_healthy`, addons mounted read-write,
  passwords in plain environment variables, memory limits below what the workers may use.

When `odoo.conf` is a readable bind mount the script reads it; for a full audit of it and of the live server
use the odoo-server-audit skill.

## 2. Fix or build

`references/production-stack.md` is a complete stack (compose, odoo.conf, nginx with TLS and websocket) that was
started on Odoo 19 and 20 and probed. Start from it rather than from memory, and keep what the user already has:
service names, the volume names (renaming a volume means a new, empty volume), the database name.

Moving data that is at risk:

- Odoo files on an anonymous volume: find it (`docker inspect <container> --format '{{json .Mounts}}'`), copy
  its content into the new named volume before recreating the container, e.g.
  `docker run --rm -v <old>:/from -v <project>_odoo-data:/to alpine cp -a /from/. /to/`.
- The database: take a dump first (`docker compose exec -T db pg_dump -U <user> -Fc <db> > db.dump`), the same
  for a PostgreSQL major upgrade (dump and restore, or pg_upgrade); never point a new major at old data.
- Make backups before any change to volumes, and keep the old volumes until the new stack is verified.

Secrets: put passwords in files (`PASSWORD_FILE` for the Odoo image, `POSTGRES_PASSWORD_FILE` for postgres) or in
an untracked `.env`, never in the compose file under git. Compose copies file secrets into the container with the
host file's owner and mode: Odoo runs as uid 100, so the file must be readable for it, and the container must be
recreated after the file changes.

## 3. Verify on the running stack

```bash
docker compose up -d && docker compose ps            # every service healthy
python3 scripts/compose_check.py                      # no HIGH left
curl -sI https://<host>/web/login                     # 200 and Strict-Transport-Security
curl -s -o /dev/null -w '%{http_code}\n' http://<host>/   # 301 to https
```

Check the websocket route (`/websocket` answers 101 to an upgrade request through the proxy), that
`/web/database/manager` says the manager is disabled, and that `docker compose down && docker compose up -d`
keeps the data: log in again and open a record with an attachment.

## 4. Report

Findings before and after, what was changed and why, where the data lives now (volume names), and what the user
still has to do outside the compose file: DNS and certificates, firewall (only 80/443 and SSH open), backups and a
restore drill (odoo-backup-drill), monitoring.
