"""Check a copied Odoo 17-20 database for anything that could still reach the outside world or production.

Run inside `odoo shell` on the COPY:
    odoo shell -d staging --no-http < staging_check.py

Prints findings as "LEVEL area: message" (HIGH, MEDIUM, INFO), then "N high, N medium". It only reads; secret values
are never printed, only the names of the settings and fields that hold one. Part of odoo-devops-kit by Avantgarde
Systems (MIT).
"""
import re

SECRET = re.compile(r"(pass(word|wd)?|secret|token|api_?key|apikey|private_?key|client_?secret|access_?key|"
                    r"webhook|endpoint|bucket|refresh)", re.I)
CRED = re.compile(r"(pass(word|wd)?|secret|token|api_?key|apikey|private_?key|access_?key|refresh)", re.I)
URLISH = re.compile(r"(^|_)(url|host|server|endpoint|domain|uri)($|_)", re.I)
CORE_PATH = re.compile(r"/odoo/addons/|/odoo/odoo/addons/|/(site|dist)-packages/odoo/")
out = []


def add(level, area, msg):
    out.append((level, area, msg))


def param(key, default=""):
    # get_param is gone in Odoo 20 (get_str/get_int/get_bool there); a search works on 17-20
    rec = env["ir.config_parameter"].sudo().search([("key", "=", key)], limit=1)
    return rec.value if rec else default


def has(model):
    return model in env.registry


def run():
    ICP = env["ir.config_parameter"].sudo()
    if param("database.is_neutralized") in ("True", "true", "1"):
        add("INFO", "neutralize", "database.is_neutralized is set (Odoo's own neutralization ran)")
    else:
        add("HIGH", "neutralize", "not neutralized: run `odoo neutralize -d <db>` (or copy with `odoo db duplicate -n`)")

    crons = env["ir.cron"].sudo().with_context(active_test=False).search([("active", "=", True)])
    crons = crons.filtered(lambda c: c.get_external_id().get(c.id) != "base.autovacuum_job")
    if crons:
        add("HIGH", "crons", f"{len(crons)} active scheduled actions besides autovacuum: "
            + ", ".join(crons.mapped("name")[:10]))

    servers = env["ir.mail_server"].sudo().search([("active", "=", True)])
    live = servers.filtered(lambda s: s.smtp_host not in ("invalid", "localhost", "127.0.0.1", "mailpit", "mailhog"))
    if live:
        add("HIGH", "mail", f"active outgoing mail server(s) that can deliver: {', '.join(live.mapped('name'))}")
    elif not servers:
        add("MEDIUM", "mail", "no active outgoing server: Odoo falls back to the smtp_server of the config file "
            "or command line; make sure the staging config has none, or add a catch-all like mailpit")
    if has("fetchmail.server"):
        Fetch = env["fetchmail.server"].sudo()
        inc = Fetch.search([("active", "=", True)] + ([("state", "=", "done")] if "state" in Fetch._fields else []))
        kept = Fetch.with_context(active_test=False).search([("active", "=", False), ("password", "!=", False)]) \
            if "password" in Fetch._fields else Fetch.browse()
        if kept:
            add("MEDIUM", "mail", f"archived incoming mail server(s) still hold a password: "
                f"{', '.join(kept.mapped('name'))}; clear the login and password on the copy")
        if inc:
            add("HIGH", "mail", f"incoming mail server(s) still confirmed: {', '.join(inc.mapped('name'))}: "
                "staging would take mails out of the production mailbox")

    if has("payment.provider"):
        PP = env["payment.provider"].sudo()
        # 17-19: state 'enabled'; 20: is_live
        pp = PP.search([("is_live", "=", True)] if "is_live" in PP._fields else [("state", "=", "enabled")])
        if pp:
            add("HIGH", "payments", f"payment providers in production mode: {', '.join(pp.mapped('name'))}")

    acts = env["ir.actions.server"].sudo().search([])
    hooks = acts.filtered(lambda a: a.state == "webhook" and (a.webhook_url or "").startswith("http")) \
        if "webhook_url" in acts._fields else acts.browse()
    if hooks:
        add("HIGH", "webhooks", f"server actions still posting to a URL: {', '.join(hooks.mapped('name')[:10])}")
    if has("base.automation"):
        auto = env["base.automation"].sudo().search([("active", "=", True)])
        if auto:
            add("INFO", "automations", f"{len(auto)} active automation rules (they run on user actions; check "
                "any that send mail, SMS or webhooks)")

    base = param("web.base.url")
    frozen = param("web.base.url.freeze") in ("True", "true", "1")
    if frozen and base:
        add("INFO", "urls", f"web.base.url = {base} (frozen): check that this is the staging address")
    else:
        add("MEDIUM", "urls", f"web.base.url = {base}, not frozen: set it to the staging address and "
            "web.base.url.freeze = True, or links in mails and reports point to production")
    params = ICP.search([])
    secret_params = [p.key for p in params if CRED.search(p.key) and p.value and ".invalid" not in p.value
                     and p.value.strip() not in ("True", "False", "true", "false", "0", "1")
                     and p.key not in ("database.secret", "database.uuid", "database.create_date")]
    if secret_params:
        add("MEDIUM", "settings", "settings that hold credentials (values not shown): " + ", ".join(secret_params[:20]))
    url_params = [f"{p.key}={p.value[:60]}" for p in params if URLISH.search(p.key.split(".")[-1]) and p.value
                  and p.value.startswith("http") and ".invalid" not in p.value and p.key != "web.base.url"]
    if url_params:
        add("INFO", "settings", "URLs in settings: " + "; ".join(url_params[:15]))
    if param("database.enterprise_code"):
        add("INFO", "subscription", "enterprise code present; Odoo gives copies a new database.uuid, so the copy "
            "does not take the production subscription slot. Expiry warnings on staging are expected")

    # credentials kept in records of custom modules and of standard ones neutralize does not clean
    from odoo.modules.module import get_module_path
    custom_mods = {m.name for m in env["ir.module.module"].sudo().search([("state", "=", "installed")])
                   if not CORE_PATH.search(get_module_path(m.name, display_warning=False) or "")}
    rows = []
    for f in env["ir.model.fields"].sudo().search([("ttype", "in", ("char", "text")), ("store", "=", True)]):
        if not (SECRET.search(f.name) or URLISH.search(f.name)) or f.model not in env.registry:
            continue
        Model = env[f.model].sudo().with_context(active_test=False)
        if Model._abstract or Model._transient or f.name not in Model._fields:
            continue
        mods = set((f.modules or "").replace(" ", "").split(","))
        if not mods & custom_mods:
            continue
        n = Model.search_count([(f.name, "not in", (False, ""))])
        if n:
            rows.append(f"{f.model}.{f.name} ({n})")
    if rows:
        add("HIGH", "custom modules", "credential or URL fields with values in custom modules (tokens, API keys, "
            "bucket or server addresses: staging may write to the same services): " + ", ".join(rows[:25]))

    att = param("ir_attachment.location", "file")
    if att != "file":
        add("HIGH", "files", f"ir_attachment.location = {att}: attachments live in an external storage; point the "
            "copy to its own storage or it will write to (and garbage-collect) production files")
    if has("queue.job"):
        pending = env["queue.job"].sudo().search_count([("state", "in", ("pending", "enqueued", "started"))])
        if pending:
            add("HIGH", "queue", f"{pending} queue jobs waiting: a staging job runner would execute them")
    users = env["res.users"].sudo().search_count([("share", "=", False)])
    add("INFO", "users", f"{users} internal users can log in with their production passwords; consider resetting "
        "them or limiting access to the staging URL")


run()
order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
print("<<<STAGING_CHECK")
for level, area, msg in sorted(out, key=lambda x: order[x[0]]):
    print(f"{level:6} {area}: {msg}")
print(f"{sum(1 for x in out if x[0] == 'HIGH')} high, {sum(1 for x in out if x[0] == 'MEDIUM')} medium")
print("STAGING_CHECK>>>")
