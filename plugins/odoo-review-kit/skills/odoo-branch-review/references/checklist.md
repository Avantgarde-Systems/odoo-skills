# Review checklist for Odoo diffs

Report only what is actually wrong or risky in this diff. Skip items that do not apply.

## Manifest

- `version` bumped when code, data or the store page changed (deployments and the Odoo Apps store rely on it).
- New files listed in `data` (views, security, data XML) in a valid order: security groups before the access CSV,
  views before menus that reference their actions.
- New dependencies in `depends`; no dependency on a module that is not needed (it gets installed for every user).
- External Python packages declared in `external_dependencies` (and really needed).

## Models and fields

- Every new `models.Model` and `models.TransientModel` (wizards too) has access lines (`security/ir.model.access.csv`, on 20.0 `security/ir.access.csv`).
  Without them only the superuser can use it and Odoo logs a warning.
- Computed fields: `@api.depends` lists every field the compute reads (including related paths); stored computes
  without complete depends get stale values. Compute methods assign the field on every record of `self`.
- `required=True` on a new field of an existing model: existing rows need a default or a migration, or the upgrade
  fails.
- Renamed or removed fields: data in the database is lost unless a migration script (`migrations/<version>/`)
  moves it. Views, filters and server actions in other modules may still reference the old name.
- `ondelete` on Many2one: `cascade` deletes more than expected; `restrict` blocks deletions users need.
- Constraints: SQL constraints on existing data fail the upgrade when rows violate them.
- Overrides call `super()` and return its result; `create` handles a list of vals (`@api.model_create_multi`).
- Loops that call `search`, `browse` + field reads or `write` per record: N+1 queries on large data. Prefer
  batch operations, `read_group`/`_read_group`, `mapped`, `filtered`.

## Security

- `sudo()`: only where the user must not need the rights, never around data the user then sees without a check.
  After `sudo()`, filter by company and by what the user may access.
- SQL: parameters through `cr.execute(query, params)` or `SQL(...)`; never `%` or f-strings with user input.
- Routes: `auth="public"`/`"none"` validate every input, check tokens with constant-time comparison
  (`hmac.compare_digest`), store tokens hashed, and set `readonly=False` when they write (18+). `csrf=False` only
  for machine endpoints with their own authentication.
- Record rules: group rules are combined with OR, so a restrictive rule for a group is overridden by any broader
  rule of another group of the same user. Restrictions for everybody need global rules.
- Methods on `_inherit = "base"` exist on every model: generic names collide between modules.
- Secrets (API keys, passwords) in fields restricted to admins (`groups="base.group_system"`), never logged, never
  in `ir.config_parameter` readable by all.
- Outgoing network calls: only to hosts the admin configured, with a timeout.

## Views and web client

- XPath expressions that rely on positions or labels break with other modules or versions; anchor on `name`.
- Odoo 17: every `static/src/**/*.js` starts with `/** @odoo-module **/`; `<tree>` instead of `<list>`.
- Odoo 20: button icons use Material Symbols names, Owl 3 APIs (`t-out`, `proxy`, `useProps`).
- New assets registered in the right bundle (`web.assets_backend`, `web.assets_frontend`, ...).

## Data and translations

- New user-visible strings are translatable (`_()` / `self.env._()` in Python, plain text in XML) and the module's
  `.po` files are updated if the project keeps them current.
- `noupdate="1"` data is not updated on upgrade: changes to it need a migration or a new record.
- Demo data stays in `demo`, not `data`.

## Tests

- The change has tests, or the commit explains why not. Tests use `TransactionCase`/`HttpCase`, do not depend on
  demo data unless the project always installs it, and do not call real external services.
