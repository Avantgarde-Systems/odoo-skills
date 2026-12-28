---
name: odoo-test-writer
description: Write the tests an Odoo 17-20 module is missing and prove they catch bugs - list what the module does (overrides, constraints, computes, onchanges, buttons, crons, routes) and which of it the tests never touch, write TransactionCase/Form/HttpCase tests for it, run them on every version, then run mutation testing (small bugs put into the code one at a time) and fix every gap a surviving mutant shows. Use when the user asks to add tests to a module, to raise coverage, to check whether existing tests are any good, or before porting or refactoring an untested module.
argument-hint: "<module path> [test command]"
---

# Odoo test writer

Tests that pass are only worth something if they fail when the code is wrong. Find what to test, write the
tests, then break the code on purpose and see whether they notice.

## 1. Map the module

```bash
python3 scripts/test_targets.py <module path>
```

(`scripts/` is this skill's folder.) It lists, with `file:line`, the overrides of Odoo methods (create, write,
unlink, action_confirm...), constraints, compute methods with the fields they compute, onchanges, buttons,
crons and HTTP routes, and marks with `!` those the tests never mention. Also read the manifest summary, the
README or store page: every promise there is a test case.

Priorities: overrides of core methods (they change Odoo's own flows), access rules and anything with money,
dates, quantities or states; then constraints and computes; buttons, crons and routes; onchanges last.

## 2. Write the tests

One `tests/test_<topic>.py` per area, listed in `tests/__init__.py`. Patterns, all importable from
`odoo.tests` on 17, 18, 19 and 20:

- `TransactionCase` with records made in `setUpClass`: each test runs in a savepoint that is rolled back.
- `Form(record_or_model)` to go through onchanges and defaults the way the UI does (needs the `web` module
  installed: on 17 a module depending only on `base` gets "onchange() is implemented in module 'web'").
- `new_test_user(self.env, login="u1", groups="base.group_user,sales_team.group_sale_salesman")` and
  `record.with_user(user)` to test access; `assertRaises(AccessError)` for what a user must not do.
- `assertRaises(ValidationError)` / `UserError` for constraints and refused actions.
- Dates: `freeze_time` from `odoo.tests` (18+) or `from freezegun import freeze_time` (17; freezegun is in
  every official image).
- `HttpCase` (tagged `post_install`, `-at_install`) for routes (`self.url_open`), PDFs and the browser.
- Assert the result the user sees (amounts, states, created records), not internal calls.

`references/patterns.md` has a full example module test with each pattern. Version traps (cookies on 17/18,
computed fields on 20, mail in tests) are in the odoo-module-testing skill.

## 3. Run them on every version

Use the module's usual test command, e.g.
`docker compose run --rm odoo19 odoo -d test19 -u my_module --test-tags /my_module --stop-after-init`,
and read the result line: `0 failed, 0 error(s) of N tests`. Check that your new tests are in it (`Starting
TestX.test_y` lines): a test file missing from `tests/__init__.py` does not run and does not fail.

## 4. Break the code on purpose

```bash
python3 scripts/mutate.py <module path> --list                 # where it can put a bug
python3 scripts/mutate.py <module path> --max 30 --run "<test command>"
```

It runs the tests once unchanged (must be green), then once per mutant: one spot changed (`==` to `!=`,
`<` to `>=`, `and` to `or`, `True` to `False`, `not x` to `x`, `+` to `-`, `n` to `n + 1`). Every file is
restored after each run, also on Ctrl+C; work on a clean git tree and check `git status` after. Each run is a
full Odoo test run, so budget about a minute per mutant.

For every mutant that survived, decide:
- a real gap -> add or sharpen a test so that this mutant fails, and run that mutant again;
- harmless (a log message, a limit nobody can reach, code equivalent after the change) -> note why.

Report: targets covered, mutants caught of run, and the survivors you accepted with the reason.
