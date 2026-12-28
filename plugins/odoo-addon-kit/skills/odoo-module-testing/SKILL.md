---
name: odoo-module-testing
description: Test Odoo addons on several Odoo versions (17.0-20.0) with Docker or Podman - fresh database per run, parallel versions, template databases for dependencies - and write Odoo tests that pass reliably (TransactionCase, HttpCase, PDF reports, outgoing HTTP, mail). Use when the user wants to run or write tests for a custom Odoo module, set up a local multi-version Odoo environment, or debug tests that pass on one Odoo version and fail on another.
---

# Testing Odoo addons on several versions

## Environment

`scripts/docker-compose.yml` starts Postgres and the official Odoo 17, 18, 19 and 20 images, each with its own
addons folder (`./addons-17` ... `./addons-20`, for example git worktrees of your version branches) and its own
port. Each server sees only databases named `test<version>*` (`--db-filter`), so one Postgres serves all four.

## Running tests

`scripts/test.sh <module[,module]> [versions]` runs the tests of the given modules on every version in parallel:

```bash
cp scripts/test.sh scripts/docker-compose.yml ~/odoo-dev/ && cd ~/odoo-dev
./test.sh my_module "17 18 19 20"
EXTRA=sale_management,stock ./test.sh my_module 19     # install apps first, without testing them
ADDONS=/mnt/ai,/mnt/tools ./test.sh my_module           # other addons paths inside the containers
```

What it does, and why:

- **A fresh database per run**, dropped afterwards: no state leaks between runs or versions.
- **Dependencies once, in a template database** (`EXTRA` apps per version, rebuilt when the image changes), copied
  with `createdb -T`: installing Sales or Inventory takes minutes, copying takes seconds.
- **Only your modules' tests run** (`--test-tags /my_module`), with crons off (`--max-cron-threads=0`).
- **A run that executed no test fails.** A typo in a test tag or a missing `tests/__init__.py` import otherwise
  looks like success.
- **On 17 it checks the JS module header** (`/** @odoo-module **/`): without it Odoo 17 shows a blank web client
  while every Python test passes.
- It prints only warnings, errors and the test summary of each version; full logs stay in a temp folder.

## Writing tests that hold

- Use `TransactionCase` for model logic, `HttpCase` for controllers, tours and anything that renders a PDF
  (wkhtmltopdf needs the HTTP server).
- **PDF reports without styles or images**: wkhtmltopdf inside the container cannot reach the published port. Set
  the system parameter `report.url` to `http://localhost:8069` in the test database.
- **Any logged ERROR fails the test run**, even when your assertions pass. Expected errors need
  `with self.assertLogs(...)` or `mute_logger`.
- **Outgoing HTTP**: mock `requests` (or your client class) in unit tests. 19+ block real outgoing requests from
  `HttpCase`; an end-to-end test against the test server itself has to allow them explicitly.
- **Mail**: `MailCommon` and `mock_mail_gateway` capture the SMTP envelope and headers, so tests can assert the real
  recipients, Cc/Bcc and headers instead of `mail.mail` records.
- **Patching classes in a test** (methods or attributes added at runtime) must be undone in `addCleanup`: Odoo 18
  fails the run when a test leaves class attributes behind.
- A failed `env.cr.execute()` inside a test is not rolled back for you (no savepoint): wrap it in
  `with self.env.cr.savepoint():`.
- Cached values (`ormcache`, config parameters) can survive between tests on 17-19; clear them when a test changes
  them.
- 17/18 `HttpCase` keeps the old session cookie after the session id is rotated (login); set the new one by hand.
- On 20 some fields became computed (`res.partner.is_company`): tests that write them need other fixtures.

## After the tests

Open every screen of the module once per version in a browser and watch the console. Python tests do not load the
web client, so a broken view, a missing JS header (17) or an Owl 3 rename (20) is only visible there. JS unit tests
and tours need Chrome and `websocket-client` in the image, or Odoo skips them silently: see the odoo-frontend skill.
