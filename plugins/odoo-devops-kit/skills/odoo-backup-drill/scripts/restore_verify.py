"""Verify an Odoo 17-20 database restored from a backup, or take the reference numbers from the source.

Inside `odoo shell` (read-only; prints one JSON line between markers):
    odoo shell -d restored --no-http < restore_verify.py > restored.log
    odoo shell -d prod --no-http < restore_verify.py > prod.log          # optional reference, read-only

On the host:
    python3 restore_verify.py report restored.log [prod.log]

The report lists: module states, how fresh the data is (newest records = the backup's point in time), attachments
whose files are missing from the filestore, and record counts compared with the reference. Part of
odoo-devops-kit by Avantgarde Systems (MIT).
"""
import json
import os
import sys

START, END = "<<<RESTORE", "RESTORE>>>"
MODELS = ["res.partner", "res.users", "product.template", "sale.order", "purchase.order", "account.move",
          "account.move.line", "stock.picking", "stock.move", "mrp.production", "project.task", "hr.employee",
          "crm.lead", "mail.message", "ir.attachment", "pos.order"]


def collect(env):
    cr = env.cr
    out = {"db": cr.dbname}
    cr.execute("SELECT pg_database_size(current_database())")
    out["db_bytes"] = cr.fetchone()[0]
    cr.execute("SELECT state, count(*) FROM ir_module_module GROUP BY state")
    out["modules"] = dict(cr.fetchall())
    cr.execute("SELECT name FROM ir_module_module WHERE state IN ('to install', 'to upgrade', 'to remove')")
    out["modules_pending"] = [r[0] for r in cr.fetchall()]
    rec = env["ir.config_parameter"].sudo().search([("key", "=", "database.uuid")], limit=1)
    out["uuid"] = rec.value if rec else None
    counts, newest = {}, {}
    for name in MODELS:
        if name not in env.registry or env[name]._abstract:
            continue
        table = env[name]._table   # comes from the ORM, not from input
        cr.execute(f'SELECT count(*), max(create_date), max(write_date) FROM "{table}"')
        n, c, w = cr.fetchone()
        counts[name] = n
        newest[name] = str(max(d for d in (c, w) if d) if (c or w) else None)
    out["counts"], out["newest"] = counts, newest
    # attachments stored in the filestore whose file is missing
    from odoo.tools import config
    root = config.filestore(cr.dbname)
    cr.execute("SELECT count(*) FROM ir_attachment WHERE store_fname IS NOT NULL")
    stored = cr.fetchone()[0]
    cr.execute("SELECT DISTINCT store_fname FROM ir_attachment WHERE store_fname IS NOT NULL")
    missing = [f for (f,) in cr.fetchall() if not os.path.isfile(os.path.join(root, f))]
    out["filestore"] = {"path": root, "attachments_in_filestore": stored, "files_missing": len(missing),
                        "missing_examples": missing[:5], "exists": os.path.isdir(root)}
    rec = env["ir.config_parameter"].sudo().search([("key", "=", "database.is_neutralized")], limit=1)
    out["neutralized"] = bool(rec and rec.value in ("True", "true", "1"))
    return out


def load(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    if START not in text:
        sys.exit(f"{path}: no result found; the end of the output was:\n{text[-1500:]}")
    return json.loads(text.split(START, 1)[1].split(END, 1)[0])


def report(restored, ref=None):
    bad = []
    r = restored
    print(f"Restored database: {r['db']}  size {r['db_bytes'] / 1024 ** 2:.0f} MB  neutralized: {r['neutralized']}")
    print(f"Modules: {', '.join(f'{k} {v}' for k, v in sorted(r['modules'].items()))}")
    if r["modules_pending"]:
        bad.append(f"modules left in a pending state: {', '.join(r['modules_pending'][:15])}")
    fs = r["filestore"]
    print(f"Filestore: {fs['path']} ({'present' if fs['exists'] else 'MISSING'}), "
          f"{fs['attachments_in_filestore']} attachments, {fs['files_missing']} files missing")
    if not fs["exists"] and fs["attachments_in_filestore"]:
        bad.append("the filestore was not restored: every attachment, image and PDF is gone")
    elif fs["files_missing"]:
        bad.append(f"{fs['files_missing']} attachment files missing, e.g. {', '.join(fs['missing_examples'])}")
    newest = max((v for v in r["newest"].values() if v and v != "None"), default=None)
    print(f"Newest record in the backup: {newest}  (the point in time it restores to)")
    print("\nRecords:")
    for name, n in r["counts"].items():
        line = f"  {name:22} {n:>10}"
        if ref and name in ref["counts"]:
            m = ref["counts"][name]
            diff = n - m
            line += f"   reference {m:>10}   {diff:+d}"
            if m and n < m * 0.98 and m - n > 5:
                bad.append(f"{name}: {m - n} fewer records than the reference ({n} vs {m}); more than the "
                           "activity since the backup explains?")
        line += f"   newest {r['newest'].get(name)}"
        print(line)
    if ref and ref.get("uuid") and ref["uuid"] == r.get("uuid"):
        print("\nNote: same database.uuid as the reference: restored as a moved database (keep it off the "
              "network if the source is still live)")
    print(f"\n{len(bad)} problems")
    for b in bad:
        print("PROBLEM", b)
    return 1 if bad else 0


if __name__ == "__main__" and len(sys.argv) in (3, 4) and sys.argv[1] == "report":
    sys.exit(report(load(sys.argv[2]), load(sys.argv[3]) if len(sys.argv) == 4 else None))
elif "env" in globals():   # odoo shell
    print(START + json.dumps(collect(env), default=str) + END)
