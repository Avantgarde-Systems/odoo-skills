# Odoo 17.0 (on top of the 18 notes)

Port 18 -> 17 by copying the 18 copy, not the 19 one: most of `odoo-18-19.md` applies to 17 as well.

## The one that breaks everything

- **Every JavaScript file must start with `/** @odoo-module **/`.** Without it Odoo 17 loads the file as a plain
  script and the whole web client stays blank, for every user, while all Python tests pass. Check it in CI:
  ```bash
  for f in $(find "$MODULE/static/src" -name '*.js'); do
    head -c 300 "$f" | grep -q "@odoo-module" || echo "missing @odoo-module header: $f"
  done
  ```

## Views

- `<tree>` instead of `<list>`, view mode `tree`.
- No `<chatter/>`: use the `oe_chatter` div with `message_follower_ids`, `activity_ids` and `message_ids`.
- Actions have no `path`, records have no `/odoo/<model>/<id>` address: build links as
  `/web#id=<id>&model=<model>&view_type=form`.

## Python

- No `env._`: use `_()` from `odoo`. It finds the language in the local variable `self` or `context` of the calling
  function, so call it where one of them exists.
- No `check_access` / `has_access`: use `check_access_rights(operation)` + `check_access_rule(operation)`, and
  `_filter_access_rules` to filter. A `compat.py` wrapper keeps one call site.
- Record filters on 17-19 can hook `ir.rule._compute_domain`.
- No `env.execute_query`: flush, `cr.execute`, `fetchall`.
- No `res.users.has_groups`: `self.user_has_groups("base.group_system,...")`.
- `ir.cron._callback` is called on an empty recordset with the job id as the last argument.
- Import overrides that need record extraction: 17 also needs `_extract_records`.
- Shipped libraries differ: no `openpyxl` (read xlsx with `zipfile` in tests; `xlsxwriter` exists); `cryptography`
  is 3.4.8 in the official image, so avoid newer APIs.

## JavaScript

- No `@web/core/user`: read the user from `session`; active companies from
  `useService("company").activeCompanyIds`.
- `useSetupAction` lives in `@web/webclient/actions/action_hook`.

## Tests

- `setup_company_data(name, ...)` instead of `setup_other_company(name=...)`.
- `HttpCase` keeps the old session cookie after a session rotation: set the new cookie yourself in the test.
