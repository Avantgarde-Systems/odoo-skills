#!/usr/bin/env python3
"""Audit an Odoo server configuration file (odoo.conf) for production use.

Usage: config_audit.py <odoo.conf> [--cpus N] [--ram-gb N] [--behind-proxy yes|no]

Prints findings as "LEVEL key: message" (HIGH, MEDIUM, LOW, INFO) and a suggested [options] block for the
performance settings. It reads the file only; passwords are never printed. Defaults are those of Odoo 17-20.
Part of odoo-devops-kit by Avantgarde Systems (MIT).
"""
import argparse
import configparser
import os

DEFAULTS = {"workers": 0, "max_cron_threads": 2, "limit_memory_soft": 2048 * 1024 ** 2,
            "limit_memory_hard": 2560 * 1024 ** 2, "limit_time_cpu": 60, "limit_time_real": 120,
            "db_maxconn": 64, "list_db": True, "proxy_mode": False, "log_level": "info"}


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("conf")
    ap.add_argument("--cpus", type=int, default=os.cpu_count())
    ap.add_argument("--ram-gb", type=float)
    ap.add_argument("--behind-proxy", choices=("yes", "no"))
    a = ap.parse_args()
    cp = configparser.RawConfigParser()
    cp.read(a.conf)
    o = dict(cp["options"]) if cp.has_section("options") else {}
    get = lambda k: o.get(k, DEFAULTS.get(k))
    out = []
    add = lambda level, key, msg: out.append((level, key, msg))

    # database manager and master password
    if truthy(get("list_db")):
        add("HIGH", "list_db", "the database manager (/web/database/manager: create, duplicate, drop, backup, "
            "restore) and the database list are reachable; set list_db = False on production")
    pw = o.get("admin_passwd")
    if not pw:
        add("HIGH", "admin_passwd", "no master password set: Odoo uses 'admin'; anyone reaching the database "
            "manager can drop or download your databases")
    elif pw.strip() in ("admin", "odoo", "password", "123456"):
        add("HIGH", "admin_passwd", "trivial master password")
    elif not pw.startswith("$pbkdf2"):
        add("MEDIUM", "admin_passwd", "master password stored in clear text; set it once from the database "
            "manager (or with odoo's crypt context) so a hash is stored")
    if not o.get("dbfilter") and not o.get("db_name"):
        add("MEDIUM", "dbfilter", "no dbfilter and no db_name: every database on the PostgreSQL server is offered; "
            "set dbfilter = ^%d$ (by domain) or ^yourdb$")
    # proxy and network
    behind = a.behind_proxy
    if behind == "yes" and not truthy(get("proxy_mode")):
        add("HIGH", "proxy_mode", "behind a reverse proxy without proxy_mode = True: wrong client IPs (logs, rate "
            "limits, login lockout) and http links instead of https")
    if behind == "yes" and o.get("http_interface", "") not in ("127.0.0.1", "localhost", "::1"):
        add("MEDIUM", "http_interface", "behind a proxy, bind Odoo to 127.0.0.1 so port 8069 is not reachable "
            "directly; in Docker keep 0.0.0.0 inside the container and publish 127.0.0.1:8069:8069 instead "
            "(Docker-published ports bypass ufw)")
    if behind == "no":
        add("HIGH", "proxy", "no reverse proxy: Odoo should not face the internet directly (no TLS, no request "
            "limits); put nginx/Caddy/Traefik in front with HTTPS")
    # database connection
    if o.get("db_password") in ("odoo", "admin", "postgres"):
        add("HIGH", "db_password", "default PostgreSQL password")
    if o.get("db_user") in ("postgres",):
        add("HIGH", "db_user", "Odoo connects as the PostgreSQL superuser; use a dedicated role without superuser")
    host = o.get("db_host", "")
    if host and host not in ("localhost", "127.0.0.1", "False", "db") and o.get("db_sslmode", "prefer") in ("disable", "allow", "prefer"):
        add("MEDIUM", "db_sslmode", f"remote database host {host} without db_sslmode = require/verify-full")
    # workers and limits
    workers = int(get("workers"))
    cpus = a.cpus or 1
    if workers == 0:
        add("HIGH", "workers", "workers = 0 (threaded mode): one process, no memory/time limits, no "
            "real multiprocessing; use workers for production")
    rec_workers = cpus * 2 + 1
    if a.ram_gb:
        # about 1 worker per 150 MB for light use and 1 per 1 GB of a heavy one; keep 20 % free
        by_ram = int(a.ram_gb * 0.8 * 1024 / ((0.8 * 150) + (0.2 * 1024)))
        rec_workers = max(2, min(rec_workers, by_ram))
    if workers and abs(workers - rec_workers) > max(2, rec_workers // 2):
        add("LOW", "workers", f"workers = {workers}; for {cpus} CPUs"
            f"{f' and {a.ram_gb:g} GB RAM' if a.ram_gb else ''} about {rec_workers} is the usual starting point")
    cron = int(get("max_cron_threads"))
    if cron > 2 and workers:
        add("LOW", "max_cron_threads", f"{cron} cron workers; 1-2 are enough unless crons queue up")
    soft, hard = int(get("limit_memory_soft")), int(get("limit_memory_hard"))
    if soft >= hard:
        add("MEDIUM", "limit_memory_soft", "limit_memory_soft must be lower than limit_memory_hard")
    if a.ram_gb and workers and hard * (workers + cron) > a.ram_gb * 1024 ** 3 * 1.5:
        add("LOW", "limit_memory_hard", "workers x limit_memory_hard is far above the RAM; a load peak can swap")
    if int(get("limit_time_real")) > 600:
        add("LOW", "limit_time_real", "long real-time limit: stuck requests hold workers for a long time")
    maxconn = int(get("db_maxconn"))
    if workers and maxconn * (workers + cron) > 400:
        add("LOW", "db_maxconn", f"db_maxconn {maxconn} x {workers + cron} processes can exceed PostgreSQL "
            "max_connections (default 100); lower db_maxconn (for example 16-32) or raise max_connections")
    # misc
    if o.get("log_level", "info") in ("debug", "debug_sql", "debug_rpc", "debug_rpc_answer"):
        add("MEDIUM", "log_level", "debug logging on production: slow and may log personal data")
    if not o.get("logfile") and not truthy(o.get("syslog", "False")):
        add("INFO", "logfile", "logs go to stdout: fine under systemd/docker, make sure they are kept and rotated")
    if truthy(o.get("with_demo", "False")):
        add("MEDIUM", "with_demo", "with_demo = True: new databases get demo data (19-20)")
    elif "without_demo" not in o and "with_demo" not in o:
        add("INFO", "without_demo", "on 17-18 a new database created here loads demo data unless "
            "without_demo = all (19-20 load none by default)")
    if o.get("dev_mode") or o.get("dev"):
        add("HIGH", "dev_mode", "developer mode options (--dev) on production: auto-reload, qweb debug, slower")
    if not o.get("data_dir"):
        add("INFO", "data_dir", "data_dir not set: filestore under the user's home; back it up with the database")
    if o.get("smtp_server") and not truthy(o.get("smtp_ssl", "False")) and o.get("smtp_port") not in ("465", "587"):
        add("LOW", "smtp", "SMTP without TLS")

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
    for level, key, msg in sorted(out, key=lambda x: order[x[0]]):
        print(f"{level:6} {key}: {msg}")
    print(f"\n{sum(1 for x in out if x[0] == 'HIGH')} high, {sum(1 for x in out if x[0] == 'MEDIUM')} medium, "
          f"{sum(1 for x in out if x[0] == 'LOW')} low")
    print("\nSuggested performance block (check against your load):")
    # workers + cron + gevent process, each up to db_maxconn; keep ~10 PostgreSQL slots for admin and backups
    maxconn_rec = max(8, min(32, 90 // (rec_workers + 2)))
    print(f"workers = {rec_workers}\nmax_cron_threads = 1\nlimit_memory_soft = {2048 * 1024 ** 2}\n"
          f"limit_memory_hard = {2560 * 1024 ** 2}\nlimit_time_cpu = 60\nlimit_time_real = 120\n"
          f"db_maxconn = {maxconn_rec}   # x {rec_workers + 2} processes stays under max_connections = 100\n"
          f"proxy_mode = True\nlist_db = False\n"
          f"http_interface = 127.0.0.1   # bare metal only; in Docker publish 127.0.0.1:8069 instead")


if __name__ == "__main__":
    main()
