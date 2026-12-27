---
name: odoo-version-porting
description: Port an Odoo addon between Odoo 17.0, 18.0, 19.0 and 20.0 (either direction), or keep one addon working on several of these versions. Use when the user asks to port, migrate or backport a custom module, when a module fails to install or behaves differently on another Odoo version, or when writing code that must run on more than one of 17-20.
---

# Porting Odoo addons between 17.0, 18.0, 19.0 and 20.0

These notes come from porting about 75 addons to all four versions and testing each on every version. Every item
was hit in real code; none is a guess from release notes. Still check the source of the exact Odoo version you
target when something does not match: point releases move things too.

## Workflow

1. **Pick one source version** and edit only that copy (19.0 works well: closest to 20, and 17/18 are reached by
   going down). Keep one git worktree per version branch (`17.0`, `18.0`, ...), so every copy can be tested at once.
2. **Copy, then adapt** the target copy. Script the mechanical part (manifest version prefix, security file names,
   icon names, moved imports): see `references/odoo-20.md` for a working list. Never let the script overwrite files
   that differ by design per version: `security/`, `i18n/` and screenshots.
3. **Share Python code where you can.** Detect the version at runtime instead of keeping four forks:
   ```python
   from odoo.release import version_info
   ODOO = version_info[0]          # 17, 18, 19 or 20
   ```
   Put small shims in a `compat.py` (domain helpers, access checks, parameter access) and import them everywhere.
   Views, security files and JavaScript usually do need per-version copies.
4. **Run the tests on every version**, each on a fresh database (see the `odoo-module-testing` skill).
5. **Open the module's screens once per version in a browser.** Python tests do not load the web client: a JS file
   that breaks the whole client on one version passes every Python test.
6. **Bump the manifest version** on each branch you changed (`<odoo>.<major>.<minor>.<patch>`).

## Where the differences are

Read only the reference you need:

- `references/odoo-20.md`: 19 -> 20 (access rights model `ir.access`, typed system parameters, Owl 3, moved Python
  names, Material Symbols icons, binary values, many renamed hooks).
- `references/odoo-18-19.md`: 18 <-> 19 (Domain, Constraint, user groups fields, group privileges, UoM, routes).
- `references/odoo-17.md`: 17 on top of 18 (JS module header, `<tree>`, chatter, `env._`, access checks, URLs).
- `references/common-traps.md`: traps that are not version differences but show up while porting.

## Quick checks before you call a port done

- Install on a fresh database without warnings in the log, tests green.
- 20: no `ir.model.access.csv` / `ir.rule` left; every group has a privilege; no `get_param` / `set_param`.
- 17: every file in `static/src/**/*.js` starts with `/** @odoo-module **/`; views use `<tree>`.
- All screens opened once in the browser on that version, browser console without errors.
