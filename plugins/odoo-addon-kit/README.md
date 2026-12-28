# Odoo Addon Kit

Skills for Claude Code and OpenAI Codex that help build Odoo addons for Odoo 17, 18, 19 and 20:

- `odoo-version-porting`: port or backport a module between 17, 18, 19 and 20, with the concrete API differences
  (access rights in `ir.access`, typed system parameters, Owl 3, moved imports, the Odoo 17 JS header and more).
- `odoo-module-testing`: run a module's tests on several Odoo versions in parallel with Docker or Podman, each on a
  fresh database, and write tests that hold on every version.
- `odoo-port-module`: agentic port of a module to another Odoo version: copy, scan for what to change, adapt,
  install and run the tests on the target version, fix and rerun until green.
- `odoo-translations`: make strings translatable in Python, JavaScript, XML and data, export the .pot per version,
  check .po files (placeholders, HTML, plural forms, headers) and load or refresh translations.
- `odoo-performance`: measure slow screens, reports and crons, find N+1 loops, Python-side filtering, missing
  indexes and bad computes, fix them and prove the gain with query counts and timings.
- `odoo-store-page-check`: check a whole store branch before pushing it: manifests, version bumps against the
  published branch, icons and the description page against the store's rules.
- `odoo-frontend`: write, port and test web client code on 17-20: Owl 2 vs Owl 3 (20), field widgets, patches,
  QUnit (17) and Hoot (18-20) unit tests and tours, run headless in Docker with Chrome so that they really run.
- `odoo-pdf-reports`: build and test QWeb PDF reports and labels: paper formats in mm, layouts, barcodes, the
  wkhtmltopdf setup behind a proxy (`report.url`, workers), Odoo 20's PDF engines, and tests on the real PDF.
- `odoo-test-writer`: agentic: list what a module does that its tests never touch, write the missing tests, run
  them, then put small bugs into the code one at a time (mutation testing) and close every gap that survives.
- `odoo-integrations`: call Odoo from outside (XML-RPC, JSON-RPC, JSON-2), receive signed webhooks, send
  calls out through a queue with retries, and test it all without the other system.
- `odoo-app-store`: publish on the Odoo Apps store: manifest keys, one branch per version, a store page that
  survives the store's HTML sanitizer, images, prices and updates.

Install in Claude Code:

```
/plugin install odoo-addon-kit --marketplace Avantgarde-Systems/odoo-skills
```

For Codex and other agents see https://github.com/Avantgarde-Systems/odoo-skills.

The skills are Markdown plus small scripts: `odoo-module-testing/scripts/test.sh` runs only when called and only
talks to your local containers; the Python helpers only read files. No data is collected and nothing is sent anywhere.

Made by Avantgarde Systems (https://avantgarde.systems). Our Odoo addons:
https://apps.odoo.com/apps/modules/browse?author=Avantgarde%20Systems. MIT licence. Odoo is a trademark of
Odoo S.A.; this project is not affiliated with or endorsed by Odoo S.A.
