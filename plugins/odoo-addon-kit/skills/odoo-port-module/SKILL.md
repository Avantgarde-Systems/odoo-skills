---
name: odoo-port-module
description: Port an Odoo module to another Odoo version (17.0, 18.0, 19.0 or 20.0) end to end - copy it to the target branch or folder, adapt the code with a version scan and the version notes, install it and run its tests on the target version, and fix and rerun until it is green. Use when the user asks to port, migrate, upgrade or backport a module to another Odoo version and wants it done, not only advice.
argument-hint: "<module> <target version, e.g. 20>"
---

# Port a module to another Odoo version, until its tests pass

You do the port yourself and keep going until the module installs and its tests pass on the target version, or
until you hit something only the user can decide. Work only in the target copy; never change the source module.

## 1. Set up the target

- Read the source manifest: the version prefix is the source Odoo version.
- Find where the target copy goes, in this order: a folder the user named; a git worktree or checkout of the target
  branch (`git worktree list`, branches `<target>.0`); otherwise ask. Do not create branches or worktrees without
  the user's OK.
- Find how this project runs tests on the target version (test script, Makefile, compose file, CI config). Without
  a way to run the target Odoo, port by reading only and say clearly at the end that nothing was run.
- If the target copy already exists, compare first: it may hold version-specific fixes that a plain copy would lose.

## 2. Copy

Copy the module, without `__pycache__`. Keep the target's own `security/` and `i18n/` files if they exist (these
usually differ per version on purpose); otherwise copy them and convert. Set the manifest `version` prefix to the
target (`19.0.1.2.0` -> `20.0.1.2.0`).

## 3. Scan and adapt

```bash
python3 <this skill's folder>/scripts/port_scan.py <target copy of the module> <target version>
```

It lists `file:line` places that usually need a change for this direction, grouped by topic, with a hint each. For
every hit read the matching notes in the `odoo-version-porting` skill of this plugin
(`../odoo-version-porting/references/odoo-20.md`, `odoo-18-19.md`, `odoo-17.md`, `common-traps.md`) and change the
code. The scan finds patterns, not meaning: also read the module's models, views and JS once with the target
version in mind, and check every core method you override against the target's Odoo source (signature, name,
whether it still exists). Odoo's source is in the target container
(`/usr/lib/python3/dist-packages/odoo` in the official images): grep it instead of guessing.

When one file can serve several versions with a small runtime switch
(`from odoo.release import version_info`), prefer that to a fork, but keep views, security and JS per version.

## 4. Install and test, then loop

Run the module's tests on the target version on a fresh database. Then repeat:

1. read the first error (install error, traceback, failing test, warning about missing access rules or unknown
   fields);
2. find its cause in the target Odoo source;
3. fix the target copy;
4. run again.

Stop after about 10 rounds without progress and report what blocks. Never weaken or delete a test to make it pass;
a test that relied on a behaviour the target version changed gets rewritten to test the same intent, and you say so.

Also check what tests do not cover:
- warnings in the install log (deprecated APIs, missing access rules, unknown fields in views);
- 17: every `static/src/**/*.js` starts with `/** @odoo-module **/`;
- the web client: if you have a browser tool, open the module's menus on the target server and watch the console;
  otherwise list the screens the user must open once.

## 5. Report

- What changed in the target copy, grouped (access rights, API changes, views, JS, tests), with the reason for each
  non-obvious change.
- Test result on the target version (and the install log: clean or which warnings remain).
- What you could not verify (UI, integrations with outside services, data migration from an older install) and
  the manual checks left.

Do not commit unless the user asked; then commit only the target copy, with a message like
"<module>: port to <target>.0".
