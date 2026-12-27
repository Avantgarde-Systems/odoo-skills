# Manifest for a store module

```python
{
    "name": "Copy Guard: Safe Test Copies of Production",
    "summary": "A restored copy of production holds its e-mails and pauses scheduled actions",
    "version": "19.0.1.0.0",
    "category": "Productivity",
    "author": "Your Company",
    "website": "https://example.com/modules/copy-guard",
    "support": "support@example.com",
    "license": "OPL-1",           # paid; free modules usually LGPL-3
    "price": 29.0,                # paid modules only
    "currency": "EUR",            # paid modules only
    "depends": ["mail"],
    "data": [
        "security/ir.model.access.csv",   # 20.0: security/ir.access.csv
        "views/settings_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "live_test_url": "https://demo.example.com/try/copy-guard",   # optional: Live Preview button
    "installable": True,
    "application": False,
}
```

Notes:

- `name`: the store title. A short product name plus the words buyers type into the store search
  ("Accounting Reports for Community: P&L, Balance Sheet") finds more buyers than a clever name alone.
- `version` starts with the Odoo series of the branch; bump it for every change that must reach the store.
- `website`: the store links your author name to it. A page per module beats a generic home page.
- `live_test_url`: only for modules whose effect is visible in the demo. A Live Preview that shows nothing of the
  module loses the buyer.
- Bridge modules (`auto_install: True` glue between two of your modules) are listed separately by the store;
  give them a description too, pointing to the main module.
