# A production stack that was started and probed

Odoo + PostgreSQL + nginx with TLS. Run on Odoo 19.0 and 20.0 with postgres:16 and nginx:stable: all three
services healthy, `/web/login` 200 over HTTPS, port 80 redirects to HTTPS, `/websocket` upgrades (101), HSTS and
nosniff headers present, the database manager disabled.

Layout:

```
docker-compose.yml
config/odoo.conf          # mounted read-only at /etc/odoo
nginx/odoo.conf           # mounted as the nginx site
certs/fullchain.pem       # TLS certificate and key (certbot on the host, or your CA)
certs/privkey.pem
secrets/db_password       # one line; chmod 700 secrets, chmod 644 secrets/db_password
addons/                   # your modules, mounted read-only
```

## docker-compose.yml

```yaml
name: odoo-prod

x-logging: &logging
  driver: json-file
  options:
    max-size: "20m"
    max-file: "5"

services:
  db:
    image: postgres:16
    restart: unless-stopped
    environment:
      POSTGRES_USER: odoo
      POSTGRES_DB: postgres
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]
    volumes:
      - pgdata:/var/lib/postgresql/data
    shm_size: 256mb
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U odoo -d postgres"]
      interval: 10s
      timeout: 5s
      retries: 5
    logging: *logging

  odoo:
    image: odoo:19.0   # or 17.0 / 18.0 / 20.0
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    environment:
      HOST: db
      USER: odoo
      PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]
    volumes:
      - odoo-data:/var/lib/odoo
      - ./config:/etc/odoo:ro
      - ./addons:/mnt/extra-addons:ro
    healthcheck:
      test: ["CMD", "curl", "-fs", "http://localhost:8069/web/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 60s
    logging: *logging

  nginx:
    image: nginx:stable
    restart: unless-stopped
    depends_on:
      odoo:
        condition: service_healthy
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/odoo.conf:/etc/nginx/conf.d/default.conf:ro
      - ./certs:/etc/nginx/certs:ro
    healthcheck:
      test: ["CMD", "nginx", "-t"]
      interval: 60s
    logging: *logging

secrets:
  db_password:
    file: ./secrets/db_password

volumes:
  pgdata:
  odoo-data:
```

Notes:

- Only nginx publishes ports. Odoo and PostgreSQL are reachable only inside the compose network, so Docker's
  port publishing cannot bypass the host firewall for them.
- PostgreSQL 18 images keep data in `/var/lib/postgresql/18/docker`: with `postgres:18` mount the volume at
  `/var/lib/postgresql` (the 18 image refuses to start with a volume at `/var/lib/postgresql/data`).
- The Odoo image reads the database password from `PASSWORD_FILE`; the postgres image from
  `POSTGRES_PASSWORD_FILE`. Compose copies a file secret into the container when the container is created, with
  the host file's owner and mode: Odoo runs as uid 100, so the file must be world-readable (protect the folder
  instead), and after changing the file or its mode, recreate the containers (`up -d --force-recreate`).
- `POSTGRES_USER` must not be `postgres`: Odoo refuses to run with the `postgres` database user.
- Pin the image tags you tested; upgrade them deliberately (pull, test on a copy, then restart).

## config/odoo.conf

```ini
[options]
addons_path = /mnt/extra-addons
data_dir = /var/lib/odoo
; master password: replace with a long random value (Odoo stores a hash after the first change in the UI)
admin_passwd = CHANGE_ME_long_random_master_password
; inside Docker Odoo must listen on all container interfaces (the port is not published; 20.0 defaults
; to 127.0.0.1, which the proxy container cannot reach)
http_interface = 0.0.0.0
proxy_mode = True
list_db = False
; one database per instance; or dbfilter = ^%d$ with one host name per database
db_name = prod
dbfilter = ^prod$
; workers: about 2 x CPU cores + 1, bounded by RAM (each worker up to limit_memory_hard)
workers = 3
max_cron_threads = 1
limit_memory_soft = 2147483648
limit_memory_hard = 2684354560
limit_time_cpu = 600
limit_time_real = 1200
limit_request = 65536
db_maxconn = 16
log_level = info
```

- `http_interface = 0.0.0.0` is required on Odoo 20 behind a proxy container (20 listens on 127.0.0.1 by
  default; 17-19 listen on all interfaces).
- Size `workers`, the memory limits and `db_maxconn` with the odoo-server-audit skill (its `config_audit.py`
  reads this file).
- An empty `addons/` folder logs "invalid addons directory '/mnt/extra-addons', skipped"; it goes away with the
  first module in it.

## nginx/odoo.conf

```nginx
upstream odoo {
    server odoo:8069;
}
upstream odoochat {
    server odoo:8072;
}
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    server_name _;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    http2 on;
    server_name _;

    ssl_certificate     /etc/nginx/certs/fullchain.pem;
    ssl_certificate_key /etc/nginx/certs/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    client_max_body_size 200m;
    proxy_read_timeout 720s;
    proxy_connect_timeout 720s;
    proxy_send_timeout 720s;

    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;

    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;

    location /websocket {
        proxy_pass http://odoochat;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location / {
        proxy_pass http://odoo;
        proxy_redirect off;
    }

    location ~* /web/(static|image)/ {
        proxy_pass http://odoo;
        proxy_cache_valid 200 60m;
        expires 24h;
        add_header Cache-Control "public";
    }

    gzip on;
    gzip_types text/css text/plain application/json application/javascript text/javascript image/svg+xml;
}
```

- `/websocket` goes to port 8072 (the gevent server that runs when `workers > 0`); without this route the
  web client's live updates (chat, notifications) fail.
- Behind another TLS terminator (a cloud load balancer, Traefik), keep the same headers and the websocket route.

## First start

```bash
docker compose up -d
docker compose ps                          # all healthy
docker compose logs -f odoo                # "HTTP service (werkzeug) running", no ERROR lines
curl -sI https://<host>/web/login          # 200, Strict-Transport-Security present
```

With `db_name` set, Odoo creates and initialises that database on the first start. Install your modules with
`docker compose run --rm odoo odoo -d prod -i <modules> --stop-after-init` (the image entrypoint adds the
database connection), then `docker compose restart odoo`.
