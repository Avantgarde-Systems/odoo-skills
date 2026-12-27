---
name: odoo-upgrade-check
description: Check that updating an Odoo module from its previous version (base branch, tag or published version) to the new code keeps existing data - install the old version on a fresh test database, fill it with realistic records, snapshot them, run the module update (-u) with the new code, snapshot again and compare, plus the update log and the tests on the upgraded database. Use when the user changed fields, models, data files or migrations of a module that is already installed somewhere, asks whether an update is safe, or before releasing a new version.
argument-hint: "<module> [old ref, e.g. 19.0 or v1.2.0]"
---

# Check a module update against existing data

Tests run on fresh databases, so they never see what an update does to data created by the previous version:
fields renamed without a migration, new required fields on existing rows, `noupdate` records that keep old
values, constraints that old rows violate. This skill checks exactly that, on a throwaway database.

## 1. Old and new

- New: the working tree (or `HEAD`).
- Old: the ref the user gave; otherwise the base branch (`git merge-base` with `main` / the version branch) or the
  latest tag. Tell the user which ref you use.
- Show the user what changed in the module between them (`git diff --stat <old> -- <module>`), and point out
  changes that touch data: fields added/removed/renamed/retyped, `required`, `_sql_constraints` /
  `models.Constraint`, `ir.model.data` records, `noupdate`, `migrations/` scripts, `depends`.

## 2. Prepare the old copy without touching the repository

```bash
mkdir -p /tmp/upgrade-old && git archive <old> <module> | tar -x -C /tmp/upgrade-old
```

Put it on an addons path the Odoo container can read: mount it for the run
(`docker compose run -v /tmp/upgrade-old:/mnt/old ...`) or copy it next to the mounted addons under another
top folder. The old and new copies must never both be on the addons path of the same run.

Use the project's Odoo setup (compose file, image of the right version). Without a way to run Odoo, stop and say
so.

## 3. Install the old version and create data

Fresh database named for the project's db filter (for example `test19_upgrade`), old copy first on the
`--addons-path`:

```bash
odoo -d <db> -i <module> --addons-path=/mnt/old,<other addons>,<odoo addons> --stop-after-init --without-demo=False
```

Then create realistic records through `odoo shell` (same addons path): every model of the module, every state of
its workflows, relations to core records, optional fields both filled and empty, archived records, several
companies if the module is company-aware. Call the module's own methods (buttons) rather than writing fields
directly, so the data looks like real use. Commit at the end (`env.cr.commit()`).

## 4. Snapshot, update, snapshot

```bash
MODULE=<module> odoo shell -d <db> --no-http --addons-path=<old path first> < scripts/snapshot.py > before.log
odoo -d <db> -u <module> --addons-path=<new path first> --stop-after-init > update.log 2>&1
MODULE=<module> odoo shell -d <db> --no-http --addons-path=<new path first> < scripts/snapshot.py > after.log
python3 scripts/snapshot.py compare before.log after.log
```

(`scripts/` is this skill's folder; run the shell commands inside the Odoo container. In zsh, wrap a
`docker compose run ... -v old:/mnt/old` prefix in a shell function, not a variable: zsh does not split variables
into words.) `--addons-path` is required
for `odoo shell` too: without it the module's code is not loaded and the snapshot is empty.

`compare` prints **problems** (records lost, fields gone that held values, values that became empty, required
columns left NULL, selection values the new code no longer knows) and **notes** (changes that may be intended). Also read `update.log` for `ERROR`, `WARNING`, tracebacks and "Some modules are not
loaded".

Finally run the module's tests on the upgraded database (`-u <module> --test-tags /<module>`): they catch code
that assumes data only a fresh install creates.

## 5. Report

- Verdict: safe to release / needs a migration / blocked.
- Each problem: what was lost or broken, the record and field, the commit that caused it, and the fix (usually a
  migration script `migrations/<new version>/pre-migrate.py` or `post-migrate.py`, a default for a new required
  field, or `noupdate` handling). Offer to write the migration and rerun this check to prove it.
- The update log warnings and test results.

Drop the test database and `/tmp/upgrade-old` at the end, and confirm the repository is unchanged (`git status`).
