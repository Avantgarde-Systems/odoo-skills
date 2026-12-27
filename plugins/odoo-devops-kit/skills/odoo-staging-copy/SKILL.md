---
name: odoo-staging-copy
description: Make a safe staging or test copy of a production Odoo 17-20 database - copy the database and its filestore with Odoo's own commands, neutralize it (mail, crons, payments, webhooks), then check and fix what neutralization does not cover (custom modules' API keys and endpoints, external file storage, queue jobs, base URL, incoming mail, users), and prove nothing on the copy can reach customers or production services. Use when the user wants a staging, test, training or debug copy of production, to restore a backup somewhere else, or asks whether a copy is safe to use.
argument-hint: "<source database> [target name]"
---

# Make a safe staging copy

A careless copy sends real e-mails to customers, charges cards, runs production crons twice, posts to webhooks and
writes into production's S3 bucket. Odoo's neutralization covers the standard modules; custom modules are on you.

## 1. Plan with the user

- Source database and where the copy goes (the same PostgreSQL server or another one), and its name (for example
  `prod_staging`). Ask before touching anything on the production server.
- On the same server, `odoo db duplicate` **terminates every connection to the source database** before it copies
  (PostgreSQL needs that for `CREATE DATABASE ... TEMPLATE`): users of production lose their requests. Do it in a
  quiet hour or use dump and load instead. A dump does not interrupt anyone.
- Disk: the copy needs as much space as the database plus the filestore.
- Does the copy need personal data at all? If not, plan an anonymization step (step 4).

## 2. Copy and neutralize

Use the Odoo command line of the same version (inside the container: `odoo ...`; source installs: `odoo-bin ...`),
with the same `-c` config so it finds the database server and the `data_dir`:

```bash
# same server: copy database + filestore, neutralize the copy
odoo db -c /etc/odoo/odoo.conf duplicate -n prod prod_staging

# other server: dump (zip with filestore) on production, load and neutralize on staging
odoo db -c /etc/odoo/odoo.conf dump prod /backups/prod.zip
odoo db -c /etc/odoo/staging.conf load -n prod_staging /backups/prod.zip

# an existing copy that was not neutralized
odoo neutralize -c /etc/odoo/staging.conf -d prod_staging
```

With the official Docker image, its entrypoint appends `--db_host ... --db_password ...` after your arguments,
which the `db` subcommand rejects. Bypass it and give the connection before the subcommand:
`docker compose run --rm --entrypoint odoo odoo db -c /etc/odoo/odoo.conf --db_host db --db_user odoo
--db_password <password> duplicate -n prod prod_staging`.

`-n` runs every installed module's `data/neutralize.sql`: mail servers off (credentials dropped on recent builds)
plus a dummy one, crons off except autovacuum, webhooks cut, payment providers to test or disabled, IAP, OAuth,
calendar sync, e-invoicing and other connectors reset, and the `database.is_neutralized` flag that shows a banner.
`load` without `--move` and `duplicate` give the copy a new `database.uuid`.

The staging server's config must not have an `smtp_server` that delivers (or point it to a catch-all such as
Mailpit), must have its own `data_dir`, and must only see the staging database (`dbfilter = ^prod_staging$`,
`list_db = False`): an Odoo service that can open both databases lets anyone pick production from the staging URL.

## 3. Check what is left

```bash
odoo shell -c /etc/odoo/staging.conf -d prod_staging --no-http < scripts/staging_check.py
```

(`scripts/` is this skill's folder.) It reads only and lists by level: neutralization flag, active crons, mail
servers that can deliver, incoming mail servers, live payment providers, webhooks in server actions, settings with credentials (names only), URLs in settings, **credential and URL fields in custom modules
that hold values**, external attachment storage, queue jobs, the base URL and the number of users.

Fix each HIGH and MEDIUM item with the user, in the copy only:

- custom modules' tokens, keys and endpoints: clear them or point them at sandboxes (`UPDATE <table> SET <col> =
  NULL` or through the UI), and switch their crons off;
- external storage (`ir_attachment.location` or a custom storage module): point it to a separate bucket or move the
  copy to local files before anything writes;
- incoming mail servers: neutralization only archives them and keeps host, login and password; clear those too;
- `web.base.url` to the staging URL and `web.base.url.freeze` = `True`;
- queue jobs: cancel them (`queue.job` state `cancelled`) before a job runner starts;
- users: reset passwords or restrict access (proxy auth, VPN) if production passwords must not work on staging.

Run the check again until no HIGH is left. Show the user the final output.

## 4. Optional: remove personal data

For copies shared with developers or vendors: anonymize names, e-mails, phones, addresses and free text of
partners, users, employees and messages, keeping internal users' logins usable. Odoo's own `odoo obfuscate`
(17+) encrypts chosen fields with a password and can undo it; it is not anonymization. Verify the result with a
few `SELECT`s on `res_partner`, `mail_message` and `hr_employee`.

## 5. Report

Source, copy name, method (duplicate or dump/load), what neutralization did, what you changed after the check,
the final check output, and what the user should still know (for example "the copy keeps production passwords").
Never start a server on the copy with the production config file.
