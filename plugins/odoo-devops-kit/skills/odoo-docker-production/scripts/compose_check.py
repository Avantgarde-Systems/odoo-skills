#!/usr/bin/env python3
"""Check a docker compose deployment of Odoo 17-20 for production problems (standard library only).

Usage:
    compose_check.py [-f docker-compose.yml ...] [--project-dir DIR]   # runs `docker compose config` itself
    compose_check.py --json-file config.json                         # output of `docker compose config --format json`

It reads the resolved configuration but never prints environment values (they often hold passwords). It finds
the Odoo and PostgreSQL services by image or build, checks ports, volumes, images, restart, health checks, logs,
users, database credentials and the mounted odoo.conf (when it is a readable bind mount).
Part of odoo-devops-kit by Avantgarde Systems (MIT).
"""
import argparse
import configparser
import json
import os
import re
import subprocess
import sys

WEAK = {"odoo", "postgres", "password", "admin", "changeme", "secret", "123456", "odoo123"}
findings = []


def flag(level, service, text):
    findings.append((level, service, text))


def image_of(svc):
    return (svc.get("image") or "").lower()


def tag_of(image):
    if "@sha256:" in image:
        return "digest"
    last = image.rsplit("/", 1)[-1]
    return last.split(":", 1)[1] if ":" in last else ""


def is_odoo(name, svc):
    img = image_of(svc)
    cmd = " ".join(svc.get("command") or []) if isinstance(svc.get("command"), list) else str(svc.get("command") or "")
    return bool(re.search(r"(^|/)odoo(:|$)", img) or "odoo" in name.lower() and "build" in svc
                or re.search(r"\bodoo(-bin)?\b", cmd))


def is_pg(svc):
    return bool(re.search(r"(^|/)(postgres|postgis/postgis|bitnami/postgresql)(:|$)", image_of(svc)))


def is_proxy(svc):
    return bool(re.search(r"(nginx|traefik|caddy|haproxy|nginx-proxy|swag)", image_of(svc)))


def public_ports(svc):
    out = []
    for p in svc.get("ports") or []:
        if isinstance(p, dict):
            host_ip = p.get("host_ip") or ""
            out.append((str(p.get("target")), str(p.get("published") or ""), host_ip))
    return out


def env_of(svc):
    env = svc.get("environment") or {}
    if isinstance(env, list):
        env = dict(e.split("=", 1) if "=" in e else (e, "") for e in env)
    return env


def mounts(svc):
    out = []
    for v in svc.get("volumes") or []:
        if isinstance(v, dict):
            out.append(v)
    return out


def check_ports(name, svc, role):
    for target, published, host_ip in public_ports(svc):
        if not published:
            continue
        exposed = host_ip in ("", "0.0.0.0", "::")
        if role == "odoo" and target in ("8069", "8072", "8071"):
            if exposed:
                flag("HIGH", name, f"port {target} published on all interfaces ({published}): plain HTTP reachable "
                     "from outside, and Docker's published ports bypass ufw/firewalld rules. Publish as "
                     f"127.0.0.1:{published}:{target} behind the proxy, or use no published port with the proxy "
                     "in the same compose network")
        if role == "db" and target == "5432":
            flag("HIGH" if exposed else "LOW", name,
                 "PostgreSQL port published on all interfaces: the database is reachable from outside" if exposed
                 else "PostgreSQL port published on localhost: fine for local tools, not needed for Odoo")


def check_common(name, svc):
    restart = svc.get("restart") or (svc.get("deploy") or {}).get("restart_policy", {}).get("condition")
    if not restart or restart == "no":
        flag("MEDIUM", name, "no restart policy: the service stays down after a crash or a host reboot "
             "(restart: unless-stopped)")
    tag = tag_of(image_of(svc))
    if svc.get("image") and not svc.get("build"):
        if tag in ("", "latest"):
            flag("MEDIUM", name, f"image {svc['image']} is not pinned: a pull can jump versions; pin a tag such as "
                 "odoo:19.0 / postgres:16, or a digest")
    logging = svc.get("logging") or {}
    if (logging.get("driver") in (None, "json-file", "local")) and not (logging.get("options") or {}).get("max-size") \
            and logging.get("driver") != "local":
        flag("LOW", name, "logs not rotated (json-file without max-size): the disk fills over months; "
             "add logging options max-size/max-file or set it in /etc/docker/daemon.json")
    if not svc.get("healthcheck") or svc["healthcheck"].get("disable"):
        flag("LOW", name, "no healthcheck: depends_on cannot wait for it and monitors see only 'running'")


def odoo_conf(svc, project_dir):
    for m in mounts(svc):
        if m.get("type") == "bind" and (m.get("target") or "").startswith("/etc/odoo"):
            src = m.get("source") or ""
            path = src if src.endswith(".conf") else os.path.join(src, "odoo.conf")
            if not os.path.isabs(path):
                path = os.path.join(project_dir, path)
            if os.path.isfile(path):
                cp = configparser.ConfigParser(interpolation=None)
                try:
                    cp.read(path)
                    return path, dict(cp["options"]) if cp.has_section("options") else {}
                except configparser.Error:
                    return path, None
            return path, None
    return None, None


def check_odoo(name, svc, project_dir, db_services, has_proxy, major=None):
    check_ports(name, svc, "odoo")
    check_common(name, svc)
    targets = {m.get("target"): m for m in mounts(svc)}
    data = targets.get("/var/lib/odoo")
    if not data:
        flag("HIGH", name, "/var/lib/odoo (filestore with all attachments, sessions) has no volume of its own: "
             "the image puts it on an anonymous volume, and after `docker compose down` + `up` the new container "
             "gets an empty one; mount a named volume or bind mount there")
    elif data.get("type") == "volume" and not data.get("source"):
        flag("MEDIUM", name, "/var/lib/odoo is an anonymous volume: `docker compose down -v` or a prune deletes "
             "the filestore; give it a name")
    addons = targets.get("/mnt/extra-addons")
    if addons and addons.get("type") == "bind" and not addons.get("read_only"):
        flag("LOW", name, "custom addons mounted read-write: mount them read-only (:ro) in production")
    user = str(svc.get("user") or "")
    if user in ("root", "0", "0:0"):
        flag("MEDIUM", name, "runs as root: Odoo warns it is a security risk; drop the user override")
    env = env_of(svc)
    conf_path, conf = odoo_conf(svc, project_dir)
    if conf_path and conf is None:
        flag("INFO", name, f"odoo.conf mounted from {conf_path} but not readable here: audit it with "
             "odoo-server-audit's config_audit.py")
    elif not conf_path:
        flag("MEDIUM", name, "no odoo.conf mounted at /etc/odoo: the image's default has no admin_passwd, "
             "workers = 0 and list_db on; mount one (see odoo-server-audit for the settings)")
    conf = conf or {}
    db_user = conf.get("db_user") or env.get("USER") or env.get("PGUSER") or "odoo"
    if db_user == "postgres":
        flag("HIGH", name, "database user is 'postgres': Odoo refuses to start with it; create a dedicated user")
    has_pw = bool(conf.get("db_password") or env.get("PASSWORD") or env.get("PASSWORD_FILE") or env.get("PGPASSWORD"))
    if not has_pw:
        flag("MEDIUM", name, "no database password configured for Odoo: the image falls back to 'odoo'")
    elif env.get("PASSWORD") and not env.get("PASSWORD_FILE"):
        flag("LOW", name, "database password in a plain environment variable: it shows in `docker inspect`; "
             "the image also reads PASSWORD_FILE (a compose secret)")
    pw = conf.get("db_password") or env.get("PASSWORD") or ""
    if pw and (pw.lower() in WEAK or len(pw) < 12):
        flag("MEDIUM", name, "database password is weak or a default (value not shown)")
    if conf:
        workers = int(conf.get("workers", "0") or 0)
        if workers == 0:
            flag("MEDIUM", name, "workers = 0 in odoo.conf: one process serves everyone and long requests block "
                 "the others; set workers (see odoo-server-audit)")
        if has_proxy and conf.get("proxy_mode", "False").lower() not in ("true", "1"):
            flag("MEDIUM", name, "a reverse proxy runs in this stack but proxy_mode is off: wrong client IPs and "
                 "http:// links behind HTTPS")
        if major and major >= 20 and conf.get("http_interface", "127.0.0.1") in ("", "127.0.0.1", "localhost"):
            flag("HIGH", name, "Odoo 20 listens on 127.0.0.1 unless http_interface is set: a proxy in another "
                 "container gets 502. Set http_interface = 0.0.0.0 (safe while 8069 is not published publicly)")
        if "change" in (conf.get("admin_passwd") or "").lower():
            flag("HIGH", name, "admin_passwd is still a placeholder: set a long random master password")
        if not conf.get("admin_passwd") or conf.get("admin_passwd") in ("admin", "False"):
            flag("HIGH", name, "admin_passwd (master password) missing or default in odoo.conf: anyone reaching "
                 "the database manager can drop or download databases")
        if conf.get("list_db", "True").lower() not in ("false", "0"):
            flag("LOW", name, "list_db is on: the database manager and selector are reachable; set list_db = False")
        mem = (svc.get("mem_limit") or ((svc.get("deploy") or {}).get("resources") or {}).get("limits", {}).get(
            "memory"))
        hard = int(conf.get("limit_memory_hard", 2560 * 1024 * 1024))
        if mem and workers:
            mem_b = int(mem) if str(mem).isdigit() else None
            crons = int(conf.get("max_cron_threads", "2") or 2)
            if mem_b and (workers + crons + 1) * hard > mem_b * 1.5:
                flag("LOW", name, f"container memory limit {mem_b // 2**20} MB is far below (workers + cron + 1) x "
                     f"limit_memory_hard ({(workers + crons + 1) * hard // 2**20} MB): the kernel OOM killer acts "
                     "before Odoo's own limits")
    if workers_from(conf, svc) and not any("8072" in str(p.get("target")) for p in svc.get("ports") or [] if
                                            isinstance(p, dict)) and not has_proxy:
        flag("INFO", name, "workers > 0: websocket traffic (/websocket) must reach port 8072 (gevent_port); "
             "route it in the proxy")
    if not db_services:
        flag("INFO", name, "no PostgreSQL service in this stack: the database is external; check its backups and "
             "network separately")
    deps = svc.get("depends_on") or {}
    for db in db_services:
        cond = (deps.get(db) or {}).get("condition") if isinstance(deps, dict) else None
        if db not in deps:
            flag("LOW", name, f"does not depend on {db}: on boot Odoo may start before the database")
        elif cond != "service_healthy":
            flag("LOW", name, f"depends_on {db} without condition: service_healthy (needs a pg_isready "
                 "healthcheck on the database)")


def workers_from(conf, svc):
    cmd = svc.get("command") or []
    cmd = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
    m = re.search(r"--workers[= ](\d+)", cmd)
    return int(m.group(1)) if m else int((conf or {}).get("workers", "0") or 0)


def check_db(name, svc, odoo_major):
    check_ports(name, svc, "db")
    check_common(name, svc)
    tag = tag_of(image_of(svc))
    m = re.match(r"(\d+)", tag)
    major = int(m.group(1)) if m else None
    targets = {m2.get("target"): m2 for m2 in mounts(svc)}
    env = env_of(svc)
    pgdata = env.get("PGDATA")
    want = pgdata or ("/var/lib/postgresql" if major and major >= 18 else "/var/lib/postgresql/data")
    covered = [t for t in targets if t and (want == t or want.startswith(t.rstrip("/") + "/"))]
    if not covered:
        if major and major >= 18 and "/var/lib/postgresql/data" in targets:
            flag("HIGH", name, "postgres 18+ image with the volume at /var/lib/postgresql/data: the 18 image "
                 "keeps data in /var/lib/postgresql/18/docker and refuses to start with this mount. Mount "
                 "/var/lib/postgresql instead (moving existing data needs pg_upgrade or dump/restore)")
        else:
            flag("HIGH", name, f"the database directory ({want}) has no volume of its own: it sits on an "
                 "anonymous volume and a `down` + `up` starts with an empty database; mount a named volume")
    else:
        vol = targets[covered[0]]
        if vol.get("type") == "volume" and not vol.get("source"):
            flag("MEDIUM", name, "database on an anonymous volume: a prune or `down -v` deletes it; give it a name")
    if major and odoo_major:
        need = {19: 13, 20: 16}.get(odoo_major)
        if need and major < need:
            flag("HIGH", name, f"PostgreSQL {major} is below the minimum for Odoo {odoo_major} ({need})")
    pw = env.get("POSTGRES_PASSWORD") or ""
    if env.get("POSTGRES_HOST_AUTH_METHOD") == "trust":
        flag("HIGH", name, "POSTGRES_HOST_AUTH_METHOD=trust: any container on the network logs in without a password")
    elif not pw and not env.get("POSTGRES_PASSWORD_FILE"):
        flag("MEDIUM", name, "no POSTGRES_PASSWORD or POSTGRES_PASSWORD_FILE")
    elif pw and (pw.lower() in WEAK or len(pw) < 12):
        flag("MEDIUM", name, "POSTGRES_PASSWORD is weak or a default (value not shown)")
    if (env.get("POSTGRES_USER") or "postgres") == "postgres":
        flag("MEDIUM", name, "POSTGRES_USER is postgres: Odoo refuses to connect as 'postgres'; set POSTGRES_USER "
             "(e.g. odoo) or create a separate role for Odoo")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-f", action="append", default=[])
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--json-file")
    a = ap.parse_args()
    if a.json_file:
        cfg = json.load(open(a.json_file))
    else:
        cmd = ["docker", "compose"] + sum((["-f", f] for f in a.f), []) + ["--project-directory", a.project_dir,
                                                                           "config", "--format", "json"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit("docker compose config failed:\n" + r.stderr[-2000:])
        cfg = json.loads(r.stdout)
    project_dir = os.path.abspath(a.project_dir)
    services = cfg.get("services", {})
    odoo = [n for n, s in services.items() if is_odoo(n, s) and not is_pg(s)]
    dbs = [n for n, s in services.items() if is_pg(s)]
    proxy = [n for n, s in services.items() if is_proxy(s)]
    print(f"services: {', '.join(services)}")
    print(f"odoo: {', '.join(odoo) or '-'}   postgres: {', '.join(dbs) or '-'}   proxy: {', '.join(proxy) or '-'}")
    if not odoo:
        sys.exit("no Odoo service found (by image odoo:<tag>, a build named odoo, or an odoo command)")
    majors = [int(m.group(1)) for n in odoo for m in [re.match(r"(\d+)", tag_of(image_of(services[n])))] if m]
    for n in odoo:
        check_odoo(n, services[n], project_dir, dbs, bool(proxy), majors[0] if majors else None)
    for n in dbs:
        check_db(n, services[n], majors[0] if majors else None)
    for n in proxy:
        check_common(n, services[n])
    if not any("backup" in n.lower() or "backup" in image_of(s) for n, s in services.items()):
        flag("INFO", "-", "no backup service in this stack: make sure backups run somewhere and are restore-tested "
             "(see odoo-backup-drill)")
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
    for level, svc, text in sorted(findings, key=lambda f: order[f[0]]):
        print(f"{level:6} [{svc}] {text}")
    print(f"{sum(1 for f in findings if f[0] == 'HIGH')} HIGH, {sum(1 for f in findings if f[0] == 'MEDIUM')} "
          f"MEDIUM, {sum(1 for f in findings if f[0] == 'LOW')} LOW")


if __name__ == "__main__":
    main()
