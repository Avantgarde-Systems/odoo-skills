# Odoo production checklist (17-20)

## Odoo process

- `workers` > 0. Starting point: `2 x CPUs + 1`, lowered if RAM is short (roughly 1 worker per 150 MB for light
  requests and per 1 GB for heavy ones, keep 20 % of RAM free). `max_cron_threads` 1-2.
- Workers mode serves long polling / websocket on `gevent_port` (default 8072) in a separate gevent process; the
  proxy must send `/websocket` there. In threaded mode (`workers = 0`) everything is on 8069.
- `limit_memory_soft` (default 2 GB) < `limit_memory_hard` (default 2.5 GB); `limit_time_cpu` 60,
  `limit_time_real` 120 by default; raise only for known heavy reports or imports, or use
  `limit_time_real_cron` for long crons.
- `db_maxconn` (default 64) x (workers + cron workers + 1) must stay under PostgreSQL `max_connections`.
- `list_db = False`, a strong hashed `admin_passwd`, `dbfilter` (or `db_name`), `proxy_mode = True` behind a proxy,
  `http_interface = 127.0.0.1` when the proxy is on the same host.
- No `--dev` flags, `log_level = info` (or `warn`). Demo data: 17-18 load it into new databases unless
  `without_demo = all`; 19-20 load it only with `with_demo = True`, which must not be set on production.
- Odoo runs as its own unprivileged user, not root; the addons folders are not writable by that user unless needed.
- `http_interface` defaults to all interfaces on 17-19 and to 127.0.0.1 on 20.

## Reverse proxy (nginx example)

```nginx
upstream odoo { server 127.0.0.1:8069; }
upstream odoochat { server 127.0.0.1:8072; }
map $http_upgrade $connection_upgrade { default upgrade; '' close; }

server {
    listen 443 ssl http2;
    server_name erp.example.com;
    # ssl_certificate ...; ssl_certificate_key ...;
    proxy_read_timeout 720s; proxy_connect_timeout 720s; proxy_send_timeout 720s;
    client_max_body_size 100m;
    server_tokens off;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;

    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;

    location /websocket {
        proxy_pass http://odoochat;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
    }
    location /web/database { deny all; }   # or allow only an office/VPN address
    location / { proxy_pass http://odoo; proxy_redirect off; }
    gzip on; gzip_types text/css text/plain application/json application/javascript;
}
server { listen 80; server_name erp.example.com; return 301 https://$host$request_uri; }
```

Checks: HTTP redirects to HTTPS; the websocket location exists (otherwise Discuss and live updates fall back or
fail); `/web/database` is blocked; upload size fits the largest attachment; timeouts are not shorter than
`limit_time_real`.

## PostgreSQL

- Odoo connects with its own role, not `postgres`, and that role is not a superuser (it needs `CREATEDB` only if
  databases are created from Odoo).
- Port 5432 is not open to the internet (`ss -ltnp`, firewall); remote databases use `sslmode=require` or better.
- Memory: `shared_buffers` about 25 % of the RAM PostgreSQL may use, `effective_cache_size` about 50-75 %,
  `work_mem` 16-64 MB, `maintenance_work_mem` 256 MB-1 GB. `max_connections` above the Odoo total (see above).
- Autovacuum on (default). Check long-running transactions: `SELECT pid, now() - xact_start, state, query FROM
  pg_stat_activity WHERE xact_start < now() - interval '5 minutes';`
- The PostgreSQL major version is one the Odoo version accepts: 19 refuses below 13 and 20 below 16
  (`MIN_PG_VERSION` in `odoo/release.py`); use 12+ for 17-18. Plan the PostgreSQL upgrade before moving to 20.

## Backups

- Database **and** filestore (`<data_dir>/filestore/<db>`), together; a dump without the filestore loses every
  attachment.
- Automatic, daily at least, copied off the server, with retention, and **restored at least once** to prove they
  work (see the odoo-backup-drill skill).
- Backups are not in a web-served folder.

## Host

- Only 80/443 (and SSH) open from outside; 8069/8072 only on localhost or the private network. With Docker,
  publish them as `127.0.0.1:8069:8069` and do not publish PostgreSQL at all: Docker's published ports bypass
  ufw/firewalld rules.
- Docker: named volumes (or bind mounts) for `/var/lib/postgresql/data` and `/var/lib/odoo`, `restart` on both
  services, a pinned image tag or digest, log rotation (`logging.options.max-size`).
- SSH with keys, no root password login; OS security updates on.
- Disk: free space for at least two backups and log growth; `data_dir` and the database on persistent storage
  (for Docker: named volumes or bind mounts, never the container layer).
- Time synchronised (NTP): wrong time breaks TOTP 2FA and OAuth.
- Logs kept and rotated (journald, docker log options `max-size`, or logrotate for `logfile`).
- Outgoing e-mail configured with SPF/DKIM for the sending domain, otherwise mail lands in spam.

## Odoo itself

- Admin account: not `admin`/`admin`, 2FA on for administrators.
- Scheduled actions that fail repeatedly (Settings > Technical > Scheduled Actions, `failure_count` on 18+).
- Unused apps uninstalled; custom modules on a version branch, not a working copy with local changes.
- Odoo source updated regularly (security fixes land in the stable branches).
