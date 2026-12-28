# Odoo skills for Claude Code and Codex

Plugins that teach Claude Code and OpenAI Codex how to build, check and ship Odoo addons that work on
**Odoo 17, 18, 19 and 20**.

| Plugin | What it does |
|---|---|
| **Odoo Addon Kit** (`odoo-addon-kit`) | knowledge: port between versions, test on every version, publish on the Odoo Apps store |
| **Odoo Review Kit** (`odoo-review-kit`) | agentic: branch review with temporary tests, security audit with exploit tests, update check against existing data |
| **Odoo DevOps Kit** (`odoo-devops-kit`) | servers: production audit, log triage by cause, safe staging copies, backup restore drills |
| **Odoo AI Kit** (`odoo-ai-kit`) | data: connect the agent to a live Odoo safely and query it |

## Odoo Addon Kit

Everything here comes from building and publishing about 75 addons on all four versions. Each note was hit in real
code and checked against the Odoo source; none is copied from release notes or guessed.

| Skill | Use it when |
|---|---|
| `odoo-version-porting` | porting or backporting a module between 17, 18, 19 and 20, or keeping one module working on several |
| `odoo-module-testing` | running tests on several Odoo versions with Docker/Podman, writing tests that hold on every version |
| `odoo-app-store` | publishing on apps.odoo.com: manifest keys, branches, a store page that survives the sanitizer, updates |
| `odoo-port-module` | agentic: ports a module to another version itself, runs the tests there and fixes until green |
| `odoo-translations` | translating a module: strings that really get exported (Python, JS, XML, data), the .pot export per version, .po files checked for placeholders, tags and headers, loading and refreshing translations |
| `odoo-performance` | a list, report, import or cron is slow: measure (request log, profiler, `assertQueryCount`, EXPLAIN), find N+1 loops, Python filtering, missing indexes and bad computes, fix and prove the gain with numbers |
| `odoo-frontend` | writing or porting a widget, a JS patch or other web client code: Owl 2 (17-19) vs Owl 3 (20), QUnit/Hoot unit tests and tours that really run in a headless Chrome |
| `odoo-pdf-reports` | a printed report or label: paper formats in mm, layouts, barcodes, PDFs without styles behind a proxy (`report.url`), Odoo 20's PDF engines, tests that check the real PDF |
| `odoo-test-writer` | agentic: a module needs tests or you doubt the ones it has: map what it does, write the missing tests, then mutation-test them (one small bug at a time) and close every gap that survives |
| `odoo-integrations` | Odoo and another system: call Odoo from outside (XML-RPC, JSON-RPC, JSON-2 with API keys), receive signed webhooks in a controller, send calls out through a queue with retries, and test all of it without the other system |
| `odoo-store-page-check` | before pushing a store branch: manifests, version bumps against the published branch, icons, images and the description page against the store's rules (links, scripts, sanitized CSS, ASCII) |

The agent picks a skill by itself when your request matches it; you can also name it ("use odoo-version-porting
to port this module to 20").

## Install

**Claude Code**: inside a session, one step:

```
/plugin install odoo-addon-kit --marketplace Avantgarde-Systems/odoo-skills
```

or from the shell:

```bash
claude plugin marketplace add Avantgarde-Systems/odoo-skills
claude plugin install odoo-addon-kit@avantgarde-systems
```

**OpenAI Codex**

```bash
codex plugin marketplace add Avantgarde-Systems/odoo-skills
codex plugin add odoo-addon-kit@avantgarde-systems
```

(or open `/plugins` inside `codex` and install it from the Avantgarde Systems marketplace).

**Any other agent that reads `SKILL.md`**: copy the folders under `plugins/odoo-addon-kit/skills/` into its skills
folder.

## Odoo Review Kit

`odoo-branch-review` does what a careful senior Odoo developer does before a merge:

1. finds the base of your branch (main, master or the Odoo version branch such as `19.0`) and the changed modules;
2. reviews the diff with Odoo-specific checks: access rights of new models and wizards, `sudo()`, SQL built from
   strings, public routes, computed fields, upgrades of existing data, version differences, manifest and data files;
3. runs the tests of the changed modules with your project's own test command;
4. writes temporary tests for changed behaviour that has none (edge cases, a normal user's access, the claims of
   your commit messages), runs them and removes them again;
5. reports a verdict, blockers with `file:line` and concrete failing inputs, and proposed fixes. It applies
   nothing, commits nothing and pushes nothing without you.

Run it with "review my branch" or `/odoo-branch-review 19.0` in Claude Code.

`odoo-security-audit` audits a whole module like an attacker with an account: it maps the attack surface (models
and access lines, record rules, routes, methods any logged-in user can call over RPC, secrets, `sudo()`, raw SQL,
eval, outgoing requests, raw HTML), reviews each item, proves the risky ones with temporary exploit tests as an
internal user, a portal user and an anonymous visitor on a local test database, and reports findings by severity
with fixes. Run it with "security audit of my_module".

`odoo-upgrade-check` installs the previous version of a module on a throwaway database, fills it with realistic
records, updates it to your new code and compares the data before and after: lost records, fields dropped by a
rename, required columns left empty, selection values the new code no longer knows. Fresh-install tests never see
these. Run it with "is it safe to update my_module from 19.0 to my branch?".

```
/plugin install odoo-review-kit --marketplace Avantgarde-Systems/odoo-skills
codex plugin add odoo-review-kit@avantgarde-systems      # Codex, after adding the marketplace
```

## Odoo DevOps Kit

| Skill | Use it when |
|---|---|
| `odoo-server-audit` | checking or hardening a production server: `odoo.conf` (workers, limits, database manager, master password, dbfilter, proxy mode), what the server shows over HTTP, the reverse proxy and websocket, PostgreSQL, backups, the host |
| `odoo-log-triage` | Odoo is slow, crashing or failing crons: groups the log's errors by cause with the custom-code frame, finds worker kills, database locks and the slowest requests, explains and ranks the fixes |
| `odoo-staging-copy` | making a staging or test copy of production: copies database and filestore with Odoo's own commands, neutralizes it, then finds what neutralization misses (custom modules' API keys and endpoints, external file storage, inboxes, queue jobs, base URL) and fixes it on the copy |
| `odoo-backup-drill` | proving backups restore: restores the latest backup into a throwaway neutralized database, checks the filestore, data age and record counts against production, measures the restore time and reports recovery point and time |
| `odoo-db-health` | is the database healthy: pending modules, size, dead rows, unused and missing indexes, attachments, mail queue, overdue and failing crons, housekeeping tables, long transactions (read-only, through psql) |
| `odoo-docker-production` | build or review a docker compose deployment: published ports, filestore and database volumes, PostgreSQL 18's data path, secrets, health checks, Odoo 20's http_interface, with a stack (Odoo, PostgreSQL, nginx with TLS) that was started and probed |

```
/plugin install odoo-devops-kit --marketplace Avantgarde-Systems/odoo-skills
codex plugin add odoo-devops-kit@avantgarde-systems      # Codex, after adding the marketplace
```

The DevOps skills read and report first, and change a server only after you agree to each change.

## Odoo AI Kit

| Skill | Use it when |
|---|---|
| `odoo-ai-connect` | the agent should read or (with your approval) change data in a live Odoo: sets up a least-privilege user and API key (read-only key on 20) kept out of chat and git, then queries through JSON-2 (19-20) or JSON-RPC (17-18) with a read-only-by-default client |

```
/plugin install odoo-ai-kit --marketplace Avantgarde-Systems/odoo-skills
codex plugin add odoo-ai-kit@avantgarde-systems      # Codex, after adding the marketplace
```

## What is inside

```
plugins/odoo-addon-kit/skills/
  odoo-version-porting/   workflow + references: odoo-20.md, odoo-18-19.md, odoo-17.md, common-traps.md
  odoo-module-testing/    workflow + scripts/test.sh and scripts/docker-compose.yml (Odoo 17-20 + Postgres)
  odoo-app-store/         workflow + references: manifest.md, page-template.md
  odoo-port-module/       agentic port loop + scripts/port_scan.py (finds what to change for a direction)
  odoo-translations/      workflow + scripts/po_check.py (.po files against the .pot) + plural forms + pitfalls
  odoo-performance/       workflow + scripts/perf_scan.py (N+1 loops, filtering, indexes, computes) + before/after patterns
  odoo-store-page-check/  workflow + scripts/store_check.py (whole branch, with version bumps against git)
  odoo-test-writer/       workflow + scripts/test_targets.py (what to test, what tests miss) + scripts/mutate.py (mutation testing) + patterns
  odoo-pdf-reports/       workflow + references/report-example.md (tested card report) + scripts/pdf_info.py
  odoo-integrations/      workflow + scripts/odoo_call.py (JSON-2 with JSON-RPC fallback) + references/webhook-example.md (tested module)
  odoo-frontend/          workflow + references: owl-versions.md (one widget on 17/18-19/20), js-tests.md + scripts/Dockerfile.browser
plugins/odoo-review-kit/skills/
  odoo-branch-review/     workflow + scripts/branch_scope.py (reads git only) + review checklist + test guide
  odoo-security-audit/    workflow + scripts/security_scan.py (attack surface map) + attack surface notes + exploit test template
  odoo-upgrade-check/     workflow + scripts/snapshot.py (data snapshot in odoo shell, compare before/after)
plugins/odoo-devops-kit/skills/
  odoo-server-audit/      workflow + scripts/config_audit.py, scripts/http_probe.py + production checklist (nginx, PostgreSQL, Docker, host)
  odoo-log-triage/        workflow + scripts/log_triage.py (groups a log by cause) + error patterns with causes and fixes
  odoo-staging-copy/      workflow + scripts/staging_check.py (what a copy can still reach, read-only in odoo shell)
  odoo-backup-drill/      workflow + scripts/restore_verify.py (filestore, data age and counts of a restored database)
  odoo-db-health/         workflow + scripts/db_health.py (read-only report through psql, never loads Odoo)
  odoo-docker-production/ workflow + scripts/compose_check.py + a tested production stack (compose, odoo.conf, nginx)
plugins/odoo-ai-kit/skills/
  odoo-ai-connect/        workflow + scripts/odoo_rpc.py (read-only-by-default client for Odoo 17-20, standard library only)
```

The skills are Markdown plus a few small scripts. `branch_scope.py`, `port_scan.py`, `po_check.py`,
`perf_scan.py`, `store_check.py`, `security_scan.py`, `config_audit.py` and `log_triage.py` only read files and
git. `http_probe.py` sends ordinary requests only to the server URL you give it, and `odoo_rpc.py` only to the
Odoo in your env file. `db_health.py` runs read-only queries through the psql command you give it, and `compose_check.py` reads
`docker compose config` without printing environment values. The scripts
for `odoo shell` (`snapshot.py`, `staging_check.py`, `restore_verify.py`) run inside your own Odoo.
`scripts/test.sh` starts the containers of your own compose file and talks to nothing else. The plugins collect
no data and make no network calls of their own.

## Examples

- "Port `my_module` from 19.0 to 20.0" - the agent converts the access rights to `ir.access`, replaces
  `get_param`, renames the button icons and the moved imports, then runs the tests on 20.
- "Backport this module to Odoo 17" - it adds the `/** @odoo-module **/` headers, switches `<list>` to `<tree>`,
  replaces `env._` and `check_access`, and opens the screens to check the web client.
- "Why does my store page look broken on apps.odoo.com?" - it checks the HTML against what the store's sanitizer
  removes and the vendor rules on links.

## Contributing

Found a difference between versions that is missing or wrong? Open an issue or a pull request with the Odoo
version, the file in the Odoo source and a short example.

## About

Made by **Avantgarde Systems**. We build Odoo addons for access rights, AI (an MCP connector for Claude and
ChatGPT), labels and printing, e-mail, monitoring and DevOps, all tested on Odoo 17-20:

- Our addons on Odoo Apps: https://apps.odoo.com/apps/modules/browse?author=Avantgarde%20Systems
- Website, guides and live demos: https://avantgarde.systems
- Videos: https://www.youtube.com/@AvantgardeSystems

Licence: MIT. Odoo is a trademark of Odoo S.A.; this project is not affiliated with or endorsed by Odoo S.A.
