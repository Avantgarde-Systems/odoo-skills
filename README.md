# Odoo Addon Kit: skills for Claude Code and Codex

Skills that teach Claude Code and OpenAI Codex how to build Odoo addons that work on **Odoo 17, 18, 19 and 20**:
port them between versions, test them on every version, and publish them on the Odoo Apps store.

Everything here comes from building and publishing about 75 addons on all four versions. Each note was hit in real
code and checked against the Odoo source; none is copied from release notes or guessed.

| Skill | Use it when |
|---|---|
| `odoo-version-porting` | porting or backporting a module between 17, 18, 19 and 20, or keeping one module working on several |
| `odoo-module-testing` | running tests on several Odoo versions with Docker/Podman, writing tests that hold on every version |
| `odoo-app-store` | publishing on apps.odoo.com: manifest keys, branches, a store page that survives the sanitizer, updates |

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

## What is inside

```
plugins/odoo-addon-kit/skills/
  odoo-version-porting/   workflow + references: odoo-20.md, odoo-18-19.md, odoo-17.md, common-traps.md
  odoo-module-testing/    workflow + scripts/test.sh and scripts/docker-compose.yml (Odoo 17-20 + Postgres)
  odoo-app-store/         workflow + references: manifest.md, page-template.md
```

The skills are Markdown only. `scripts/test.sh` runs on your machine when you or the agent call it: it starts the
containers of your own compose file and talks to nothing else. The plugin collects no data and makes no network
calls of its own.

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
