# Odoo AI Kit

Skills for Claude Code and OpenAI Codex that let an agent work with a live Odoo 17-20 database safely.

- `odoo-ai-connect`: sets up a dedicated least-privilege Odoo user and API key (a read-only key on Odoo 20) kept
  out of chat and git, then queries Odoo through its external API (JSON-2 on 19-20, JSON-RPC on 17-18) with a
  small client that only reads unless a write is approved: find models and fields, count, search, group and sum.

Install in Claude Code:

```
/plugin install odoo-ai-kit --marketplace Avantgarde-Systems/odoo-skills
```

Then put your connection in a git-ignored `.env.odoo` and ask "who are our top customers this year?". For Codex
and other agents see https://github.com/Avantgarde-Systems/odoo-skills.

The client (`scripts/odoo_rpc.py`, Python standard library only) talks only to the Odoo URL in your env file and
never prints the key. Nothing is collected or sent anywhere else.

Made by Avantgarde Systems (https://avantgarde.systems). Our Odoo addons:
https://apps.odoo.com/apps/modules/browse?author=Avantgarde%20Systems. MIT licence. Odoo is a trademark of
Odoo S.A.; this project is not affiliated with or endorsed by Odoo S.A.
