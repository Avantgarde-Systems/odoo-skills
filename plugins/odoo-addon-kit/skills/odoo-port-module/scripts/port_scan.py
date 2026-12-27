#!/usr/bin/env python3
"""List the places in an Odoo module that need attention when porting it to another Odoo version (17-20).

Usage: port_scan.py <module_dir> <target_version>      e.g. port_scan.py ./my_module 20

The source version is read from the manifest. Prints "file:line: hint" lines grouped by topic, then a summary.
It reads files only. The hints are leads, not proof: confirm each against the Odoo source of the target version.
Part of odoo-addon-kit by Avantgarde Systems (MIT).
"""
import ast
import os
import re
import sys

# (topic, regex, file kind, applies(source, target), hint)
RULES = [
    # 19 -> 20
    ("access", r"ir\.model\.access|model\.access\.csv|<record[^>]+model=\"ir\.rule\"", "any", lambda s, t: t >= 20,
     "20 replaced ir.model.access and ir.rule by ir.access (security/ir.access.csv); run odoo-bin upgrade_code"),
    ("params", r"\b(get_param|set_param)\(", "py", lambda s, t: t >= 20,
     "20 removed get_param/set_param: use get_str/get_int/get_bool and set_str/..."),
    ("icons", r'icon="fa-', "xml", lambda s, t: t >= 20, "20 view buttons use Material Symbols names (fa-check -> check)"),
    ("owl", r"\bt-esc\b", "xml", lambda s, t: t >= 20, "Owl 3 (20) removed t-esc: use t-out"),
    ("owl", r"\buseState\b", "js", lambda s, t: t >= 20, "Owl 3 (20): useState became proxy"),
    ("owl", r"standardActionServiceProps", "js", lambda s, t: t >= 20,
     "20: props = useProps(standardActionServiceProps) instead of static props"),
    ("owl", r"actions/action_service", "js", lambda s, t: t >= 20, "20: @web/webclient/actions/action_plugin"),
    ("imports", r"from odoo\.http import .*(content_disposition|serialize_exception)", "py", lambda s, t: t >= 20,
     "20 moved content_disposition to odoo.http.stream and serialize_exception to odoo.http.dispatcher"),
    ("imports", r"from odoo\.tools import .*escape_psql", "py", lambda s, t: t >= 20,
     "20: import escape_psql from odoo.tools.sql"),
    ("imports", r"\bdb_list\b|\bdump_db\b", "py", lambda s, t: t >= 20,
     "20: db_list/db_filter on odoo.http.router; dump via odoo.modules.db.dump"),
    ("orm", r"_table_query", "py", lambda s, t: t >= 20, "20 removed Model._table_query"),
    ("orm", r"SELF_(READABLE|WRITEABLE)_FIELDS", "py", lambda s, t: t >= 20,
     "20: field attribute user_writeable=True instead of SELF_*_FIELDS"),
    ("orm", r"def _check_access\b", "py", lambda s, t: t >= 20,
     "20: check_access is final and skips _check_access; override _access_domain"),
    ("orm", r"_select_additional_fields|def _group_by\b", "py", lambda s, t: t >= 20,
     "20 SQL reports: _select_dict/_select_list (TableSQL)"),
    ("orm", r"msg_vals", "py", lambda s, t: t >= 20, "20: _notify_thread no longer passes msg_vals"),
    ("orm", r"def _file_(write|read)\b", "py", lambda s, t: t >= 20 or s >= 20,
     "_file_write/_file_read signatures differ between 17-19 and 20"),
    ("binary", r"base64\.b64decode|\.datas\b", "py", lambda s, t: t >= 20,
     "20: binary fields take base64 str and return BinaryValue (.content)"),
    ("routes", r"auth=['\"](none|public)['\"]", "py", lambda s, t: t >= 18,
     "18+: auth='none' routes default to a read-only cursor; add readonly=False if the route writes"),
    # 20 -> 19 and below
    ("access", r"ir\.access\.csv|model_id/id,group_id/id,operation", "any", lambda s, t: s >= 20 and t <= 19,
     "19 and below use ir.model.access.csv + ir.rule records"),
    ("params", r"\b(get_str|get_int|get_bool|set_str|set_int|set_bool)\(", "py", lambda s, t: s >= 20 and t <= 19,
     "19 and below: ir.config_parameter.get_param/set_param"),
    ("icons", r'icon="(?!fa-)[a-z_]+"', "xml", lambda s, t: s >= 20 and t <= 19, "19 and below: Font Awesome icons"),
    ("owl", r"\bproxy\(|\buseProps\b|action_plugin", "js", lambda s, t: s >= 20 and t <= 19,
     "Owl 2 (19 and below): useState, static props, actions/action_service"),
    ("imports", r"odoo\.http\.(stream|dispatcher|router)", "py", lambda s, t: s >= 20 and t <= 19,
     "19 and below: import from odoo.http"),
    ("orm", r"user_writeable|_access_domain|_select_dict|_select_list", "py", lambda s, t: s >= 20 and t <= 19,
     "20-only API"),
    # 19 -> 18 and below
    ("orm", r"\bDomain\b", "py", lambda s, t: s >= 19 and t <= 18,
     "18 and below: no odoo.fields.Domain; list domains with odoo.osv.expression"),
    ("orm", r"models\.Constraint|models\.Index", "py", lambda s, t: s >= 19 and t <= 18, "18 and below: _sql_constraints"),
    ("groups", r"\b(all_)?group_ids\b", "any", lambda s, t: s >= 19 and t <= 18,
     "18 and below: users have groups_id (groups have users)"),
    ("groups", r"privilege_id|res\.groups\.privilege", "any", lambda s, t: s >= 19 and t <= 18,
     "18 and below: no privileges; give groups a category_id"),
    ("uom", r"_has_common_reference", "py", lambda s, t: s >= 19 and t <= 18,
     "18 and below: compare UoM category_id"),
    ("stock", r"['\"]stock\.package['\"]", "any", lambda s, t: s >= 19 and t <= 18, "18 and below: stock.quant.package"),
    ("edi", r"_get_edi_decoder", "py", lambda s, t: s >= 19 and t <= 18, "18: _get_order_edi_decoder on sale.order"),
    ("orm", r"def name_search\(self, name.*domain", "py", lambda s, t: s >= 19 and t <= 18,
     "17/18: name_search(name, args, operator, limit)"),
    # 18 -> 19 and above
    ("groups", r"\bgroups_id\b", "any", lambda s, t: s <= 18 and t >= 19,
     "19+: res.users group_ids / all_group_ids (ir.rule keeps 'groups'); rule domains user.group_ids"),
    ("groups", r"<record[^>]+model=\"res\.groups\"", "xml", lambda s, t: s <= 18 and t >= 19,
     "19+: give every group a privilege_id or it shows only in developer mode"),
    ("stock", r"stock\.quant\.package", "any", lambda s, t: s <= 18 and t >= 19, "19+: stock.package"),
    ("uom", r"uom.*category_id|category_id.*uom", "py", lambda s, t: s <= 18 and t >= 19,
     "19 removed UoM categories: use _has_common_reference"),
    # -> 17
    ("views", r"<list\b|view_mode['\"]?[^\n]*\blist\b", "any", lambda s, t: s >= 18 and t <= 17,
     "17: <tree> and view mode tree"),
    ("views", r"<chatter\b", "xml", lambda s, t: s >= 18 and t <= 17, "17: oe_chatter div with the three fields"),
    ("python", r"\benv\._\(", "py", lambda s, t: s >= 18 and t <= 17, "17: no env._; use _() from odoo"),
    ("python", r"\.(check_access|has_access)\(", "py", lambda s, t: s >= 18 and t <= 17,
     "17: check_access_rights + check_access_rule"),
    ("python", r"execute_query\(", "py", lambda s, t: s >= 18 and t <= 17, "17: flush + cr.execute + fetchall"),
    ("python", r"\bhas_groups\(", "py", lambda s, t: s >= 18 and t <= 17, "17: user_has_groups"),
    ("python", r"setup_other_company", "py", lambda s, t: s >= 18 and t <= 17, "17 tests: setup_company_data"),
    ("python", r"\bopenpyxl\b", "py", lambda s, t: t <= 17, "17 image has no openpyxl"),
    ("js", r"@web/core/user", "js", lambda s, t: s >= 18 and t <= 17,
     "17: no @web/core/user (session / company service)"),
    ("urls", r"/odoo/|['\"]path['\"]\s*:|name=\"path\"", "any", lambda s, t: s >= 18 and t <= 17,
     "17: no /odoo/<model>/<id> URLs and no action path; use /web#id=..&model=..&view_type=form"),
    # 17 -> 18 and above
    ("views", r"<tree\b|view_mode['\"]?[^\n]*\btree\b", "any", lambda s, t: s <= 17 and t >= 18, "18+: <list>"),
    ("python", r"user_has_groups\(", "py", lambda s, t: s <= 17 and t >= 18, "18+: self.env.user.has_groups"),
    ("python", r"check_access_rights\(|check_access_rule\(", "py", lambda s, t: s <= 17 and t >= 18,
     "18+: check_access / has_access"),
]

KINDS = {".py": "py", ".xml": "xml", ".js": "js", ".csv": "csv"}


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    module, target = sys.argv[1].rstrip("/"), int(sys.argv[2])
    manifest = ast.literal_eval(open(os.path.join(module, "__manifest__.py")).read())
    source = int(manifest["version"].split(".")[0])
    print(f"module {os.path.basename(module)}: Odoo {source} -> {target}")
    if source == target:
        sys.exit("source and target are the same version")
    hits = {}
    for root, dirs, files in os.walk(module):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "i18n", ".git")]
        for name in files:
            kind = KINDS.get(os.path.splitext(name)[1])
            if not kind:
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, module)
            text = open(path, encoding="utf-8", errors="replace").read()
            if kind == "js" and "/static/src/" in "/" + rel.replace(os.sep, "/") and target <= 17 \
                    and "@odoo-module" not in text[:300]:
                hits.setdefault("js", []).append(f"{rel}:1: 17 needs /** @odoo-module **/ as the first line")
            for lineno, line in enumerate(text.splitlines(), 1):
                for topic, rx, fkind, applies, hint in RULES:
                    if fkind not in ("any", kind) or not applies(source, target):
                        continue
                    if re.search(rx, line):
                        hits.setdefault(topic, []).append(f"{rel}:{lineno}: {hint} | {line.strip()[:100]}")
    for f in manifest.get("data", []):
        if target >= 20 and f.endswith("ir.model.access.csv"):
            hits.setdefault("manifest", []).append(f"__manifest__.py: data lists {f}; 20 loads security/ir.access.csv")
    hits.setdefault("manifest", []).append(
        f"__manifest__.py: set version to {target}.0.x.y.z (now {manifest['version']})")
    total = 0
    for topic in sorted(hits):
        print(f"\n## {topic}")
        for h in hits[topic]:
            print(h)
            total += 1
    print(f"\n{total} places to check. Version notes: ../odoo-version-porting/references/")


if __name__ == "__main__":
    main()
