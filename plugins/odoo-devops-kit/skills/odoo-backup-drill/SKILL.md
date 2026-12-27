---
name: odoo-backup-drill
description: Prove that Odoo 17-20 backups can actually be restored - find the latest backup (Odoo zip, pg_dump plus filestore, or a backup module's output), restore it into a throwaway neutralized database away from production, then check that it opens, that the filestore came back (no missing attachment files), how old the data is, and that record counts match production; measure the restore time and report recovery point and recovery time. Use when the user asks whether their Odoo backups work, wants a restore test or disaster-recovery drill, sets up backups, or must restore after an incident.
argument-hint: "[backup file or folder]"
---

# Backup restore drill

A backup is proven only by a restore. Common silent failures: the dump has no filestore (every attachment, image
and PDF lost), the dump is cut off by a full disk, backups stopped weeks ago, the restore needs a PostgreSQL or
Odoo version nobody has any more, or nobody knows the steps.

Never restore over an existing database and never into production. Use a scratch server or container stack, or
at least a new database name with its own filestore.

## 1. Find the backup and what it contains

- Where backups go and which one is the latest (`ls -lt`, the backup module's records, the storage bucket).
  Its age is the worst-case data loss (**recovery point**).
- Its format:
  - Odoo zip (database manager, `odoo db dump`, most backup modules): `dump.sql`, `filestore/`, `manifest.json`.
    `unzip -l` shows whether the filestore is inside; `manifest.json` names the Odoo version and modules.
  - `pg_dump` custom format (`pg_restore -l file | head`) plus a separate filestore archive.
  - A plain SQL file: `tail -5` must end with the dump's completion lines, not mid-statement.
- Size against earlier backups: a sudden drop is a warning. So is a change of format (zip one week, bare
  `pg_dump` the next means the filestore stopped being saved).
- The file's name and date against its content: after the restore, the newest record must match the date the
  file claims. A mismatch means the file was overwritten or renamed and the older point in time is gone.
- Checksum if the backup tool stores one.

## 2. Restore into a throwaway database

Same Odoo major version as the backup (`manifest.json` `version_info`), a PostgreSQL major version that version
accepts (19 needs 13+, 20 needs 16+), and the custom addons of the same version on the addons path.
Time the whole restore: it is the main part of the **recovery time**.

```bash
# Odoo zip: database + filestore, neutralized (mail, crons, payments, webhooks off).
# `odoo db load` accepts only zips; restore pg_dump files with pg_restore as below.
time odoo db -c <config> load -n drill_restore /backups/prod_2026-12-27.zip

# pg_dump custom format plus a filestore archive
createdb -O odoo drill_restore
time pg_restore --no-owner -d drill_restore /backups/prod.dump
mkdir -p <data_dir>/filestore/drill_restore && tar -xzf /backups/filestore.tgz -C <data_dir>/filestore/drill_restore
odoo neutralize -c <config> -d drill_restore
```

With the official Docker image, its entrypoint appends `--db_host ... --db_password ...` after your arguments,
which the `db` subcommand rejects. Bypass it and give the connection before the subcommand:
`docker compose run --rm --entrypoint odoo odoo db -c /etc/odoo/odoo.conf --db_host db --db_user odoo
--db_password <password> load -n drill_restore /backups/prod.zip`.

Check where the filestore archive's paths start (`tar -tzf | head`) so that the files land in
`<data_dir>/filestore/drill_restore/<2 hex chars>/<hash>`. Run the restore with a config that has no delivering
SMTP server and its own `data_dir`.

## 3. Verify

```bash
odoo shell -c <config> -d drill_restore --no-http < scripts/restore_verify.py > restored.log
# optional reference, read-only, on production at about the same time:
odoo shell -c <prod config> -d prod --no-http < scripts/restore_verify.py > prod.log
python3 scripts/restore_verify.py report restored.log prod.log
```

(`scripts/` is this skill's folder.) It reports module states (nothing pending), the filestore (present, files
missing), the newest records (the point in time the backup restores to) and record counts of the main models next
to the reference.

Then start Odoo on the restored database (a scratch port, not public) and log in: open a recent invoice PDF, a
product image and a document from Discuss or Documents. A database that loads but shows broken images has lost its
filestore.

## 4. Report and clean up

- Verdict: restorable or not, in one line.
- Recovery point: the backup's age and the newest record in it. Recovery time: restore duration plus the steps
  around it (download, Odoo start).
- Problems found, each with the fix (for example "the backup job dumps without the filestore: switch to the zip
  format", "backups stopped on 12 December: the cron is disabled", "the restore needs PostgreSQL 16").
- The exact restore steps that worked, so they can go into the team's runbook.
- Advice where it applies: copies outside the server and provider (3-2-1), retention (daily, weekly, monthly),
  encryption of off-site copies, alerting when backups stop, and repeating this drill monthly or after upgrades.

Drop the drill database and its filestore at the end (`odoo db -c <config> drop drill_restore`) unless the user
wants to keep it, and say so.
