"""Snapshot the data of an Odoo module's models, and compare two snapshots.

Inside `odoo shell` (prints the snapshot as one JSON line between markers):
    MODULE=my_module odoo shell -d <db> --no-http < snapshot.py > before.log

On the host:
    python3 snapshot.py compare before.log after.log

The snapshot holds, for every model the module defines or extends: the record count and, for up to LIMIT records
(env LIMIT, default 200), the values of the stored fields (relations as ids). Part of odoo-review-kit by Avantgarde
Systems (MIT).
"""
import json
import os
import sys

START, END = "<<<SNAPSHOT", "SNAPSHOT>>>"


def take(env, module, limit):
    data = env["ir.model.data"].sudo().search([("module", "=", module), ("model", "=", "ir.model")])
    models = env["ir.model"].sudo().browse(data.mapped("res_id")).mapped("model")
    fields_data = env["ir.model.data"].sudo().search([("module", "=", module), ("model", "=", "ir.model.fields")])
    extended = env["ir.model.fields"].sudo().browse(fields_data.mapped("res_id")).mapped("model")
    out = {}
    for name in sorted(set(models) | set(extended)):
        if name not in env.registry:
            out.setdefault("__not_loaded__", {"count": 0, "fields": [], "rows": {}})["rows"][name] = {}
            continue
        if env[name]._abstract or env[name]._transient:
            continue
        model = env[name].sudo().with_context(active_test=False)
        stored = [f for f, fld in model._fields.items() if fld.store and fld.type not in ("binary",)
                  and f not in ("write_date", "write_uid", "__last_update")]
        if name not in models:   # extended core model: only the module's own fields
            own = set(env["ir.model.fields"].sudo().browse(fields_data.mapped("res_id"))
                      .filtered(lambda f: f.model == name).mapped("name"))
            stored = ["id"] + [f for f in stored if f in own]
        records = model.search([], order="id", limit=limit)
        rows = {}
        for rec in records.read(stored, load=None) if stored else []:
            rows[str(rec["id"])] = {k: (v if not isinstance(v, (list, tuple)) else list(v))
                                    for k, v in rec.items() if k != "id"}
        meta = {}
        for f in stored:
            fld = model._fields.get(f)
            if not fld:
                continue
            meta[f] = {"type": fld.type, "required": bool(fld.required)}
            if fld.required and fld.column_type and f != "id":
                # identifiers come from the ORM (_table, field name), not from input
                env.cr.execute(f'SELECT count(*) FROM "{model._table}" WHERE "{f}" IS NULL')
                meta[f]["nulls"] = env.cr.fetchone()[0]
            if fld.type == "selection":
                try:
                    meta[f]["selection"] = [k for k, _ in fld._description_selection(env)]
                except Exception:
                    pass
        out[name] = {"count": model.search_count([]), "fields": stored, "rows": rows, "meta": meta}
    return out


def compare(before, after):
    problems, notes = [], []
    for snap, label in ((before, "before"), (after, "after")):
        if snap.get("__not_loaded__", {}).get("rows"):
            problems.append(f"snapshot {label}: models in the database but not in the loaded code "
                            f"({', '.join(snap['__not_loaded__']['rows'])}): was --addons-path given?")
    for model, b in before.items():
        if model == "__not_loaded__":
            continue
        a = after.get(model)
        if a is None:
            problems.append(f"{model}: model gone after the upgrade ({b['count']} records before)")
            continue
        if a["count"] < b["count"]:
            problems.append(f"{model}: {b['count'] - a['count']} records lost ({b['count']} -> {a['count']})")
        elif a["count"] > b["count"]:
            notes.append(f"{model}: {a['count'] - b['count']} records added by the upgrade")
        for f in b["fields"]:
            if f not in a["fields"]:
                filled = sum(1 for r in b["rows"].values() if r.get(f) not in (None, False, "", []))
                (problems if filled else notes).append(
                    f"{model}.{f}: field gone after the upgrade ({filled} records had a value)")
        for rid, row in b["rows"].items():
            new = a["rows"].get(rid)
            if new is None:
                continue
            for f, v in row.items():
                if f in new and new[f] != v:
                    kind = problems if v not in (None, False, "", []) and new[f] in (None, False, "", []) else notes
                    kind.append(f"{model}#{rid}.{f}: {v!r} -> {new[f]!r}")
    for model, a in after.items():
        if model == "__not_loaded__":
            continue
        for f, m in a.get("meta", {}).items():
            if m.get("required") and m.get("nulls"):
                problems.append(f"{model}.{f}: required but NULL on {m['nulls']} records after the upgrade "
                                f"(no default or migration; Odoo cannot add NOT NULL)")
            if m.get("selection") is not None:
                bad = sorted({str(row.get(f)) for row in a["rows"].values()
                              if row.get(f) not in (None, False) and row.get(f) not in m["selection"]})
                if bad:
                    problems.append(f"{model}.{f}: values no longer in the selection: {', '.join(bad)} "
                                    f"(allowed: {', '.join(m['selection'])})")
    for model in after:
        if model not in before and model != "__not_loaded__":
            notes.append(f"{model}: new model ({after[model]['count']} records)")
    return problems, notes


def load(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    if START not in text:
        sys.exit(f"{path}: no snapshot found; the end of the output was:\n{text[-1500:]}")
    return json.loads(text.split(START, 1)[1].split(END, 1)[0])


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "compare":
    problems, notes = compare(load(sys.argv[2]), load(sys.argv[3]))
    print(f"{len(problems)} problems")
    for p in problems:
        print("PROBLEM", p)
    print(f"{len(notes)} notes (changes that may be intended)")
    for n in notes[:200]:
        print("NOTE", n)
    sys.exit(1 if problems else 0)
elif "env" in globals():   # odoo shell
    print(START + json.dumps(take(env, os.environ["MODULE"], int(os.environ.get("LIMIT", 200))), default=str) + END)
