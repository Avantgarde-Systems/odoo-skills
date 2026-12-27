# Traps that show up while porting (all versions)

- **Methods on `_inherit = "base"` are global.** Every model gets them, so a generic name such as `_allowed` in two
  addons collides and one silently overrides the other. Prefix them with your addon (`_myaddon_field_ok`).
- **Group record rules are OR-ed.** A restrictive rule for a group is overridden by any other rule that gives the
  same users more (for example Sales' "all orders"). Rules that must restrict everybody have to be global (17-19
  `ir.rule` without groups, 20 `ir.access` without a group) with a domain that exempts managers:
  `[(1, '=', 1)] if user.has_group('my_addon.group_manager') else [...]`.
- **Grouped list views in 19 ignore `active_test` from the action context.** To show archived records too, add a
  filter `('active', 'in', (True, False))`.
- **Many2many to `ir.actions.actions` fails**: the action tables inherit `ir_actions` in Postgres, so the foreign keys
  break. Store references in your own model instead.
- **Changing data from `odoo shell` does not clear the caches of a running server** (menus, access). Check through
  HTTP or restart the server.
- **wkhtmltopdf inside a container cannot reach the host port**: PDFs render without styles. Set the system
  parameter `report.url` (for example `http://localhost:8069`).
- **Hosts share cookies across ports**: two Odoo servers on `localhost:8069` and `localhost:8070` overwrite each
  other's session. Use different host names (`localhost` and `127.0.0.1`).
- **A running cron cannot write its own `active` field** ("being executed" error). Keep the cron active and make it
  do nothing when there is no work.
- **Superuser calls skip your checks on purpose**: crons, portal signatures and online payments run as superuser;
  do not block them in approval or restriction logic unless you mean it.
- **Odoo Online cannot install Python modules**: only Odoo.sh and on-premise run custom addons.
