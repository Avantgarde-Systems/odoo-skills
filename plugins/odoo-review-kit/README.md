# Odoo Review Kit

Agentic skills for Claude Code and OpenAI Codex that check Odoo addon work before it is merged.

- `odoo-branch-review`: compares the commits of your branch with its base (main, master or an Odoo version branch
  such as 19.0), finds the changed modules, reviews the diff with Odoo-specific checks (access rights, `sudo()`,
  SQL, routes, computed fields, upgrades, version differences), runs the modules' tests, writes and runs temporary
  tests for changed code that has none, removes them again and reports findings with proposed fixes. It commits,
  pushes and merges nothing.

- `odoo-security-audit`: maps a module's attack surface, reviews it, proves risky items with temporary exploit
  tests on a local test database (internal user, portal user, anonymous visitor) and reports findings by
  severity with fixes.

- `odoo-upgrade-check`: installs the old version of a module on a throwaway database with realistic data,
  updates it to the new code and compares the data before and after (lost records, dropped fields, required
  columns left empty, unknown selection values).

Install in Claude Code:

```
/plugin install odoo-review-kit --marketplace Avantgarde-Systems/odoo-skills
```

Then ask "review my branch" or run `/odoo-branch-review 19.0`. For Codex and other agents see
https://github.com/Avantgarde-Systems/odoo-skills.

The skill reads your git repository and runs your project's own test command. Its helper script
(`scripts/branch_scope.py`) only reads git. Nothing is collected or sent anywhere.

Made by Avantgarde Systems (https://avantgarde.systems). Our Odoo addons:
https://apps.odoo.com/apps/modules/browse?author=Avantgarde%20Systems. MIT licence. Odoo is a trademark of
Odoo S.A.; this project is not affiliated with or endorsed by Odoo S.A.
