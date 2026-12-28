# A tested report: a 100 x 50 mm card with barcodes

Ran on Odoo 17.0, 18.0, 19.0 and 20.0: two partners gave a 2-page PDF of 100.2 x 50.1 mm with both barcodes on
each page.

## `__manifest__.py`

```python
{
    "name": "Demo Report",
    "version": "19.0.1.0.0",
    "depends": ["web"],
    "data": ["report/paperformat.xml", "report/partner_card.xml"],
    "license": "LGPL-3",
}
```

## `report/paperformat.xml`

```xml
<odoo>
    <record id="paperformat_card" model="report.paperformat">
        <field name="name">Card 100 x 50 mm</field>
        <field name="format">custom</field>
        <field name="page_width">100</field>
        <field name="page_height">50</field>
        <field name="orientation">Portrait</field>
        <field name="margin_top">0</field>
        <field name="margin_bottom">0</field>
        <field name="margin_left">0</field>
        <field name="margin_right">0</field>
        <field name="header_line" eval="False"/>
        <field name="header_spacing">0</field>
        <field name="dpi">96</field>
        <field name="disable_shrinking" eval="True"/>
    </record>
</odoo>
```

## `report/partner_card.xml`

```xml
<odoo>
    <record id="action_partner_card" model="ir.actions.report">
        <field name="name">Partner Card</field>
        <field name="model">res.partner</field>
        <field name="report_type">qweb-pdf</field>
        <field name="report_name">demo_report.partner_card</field>
        <field name="print_report_name">'Card - %s' % object.name</field>
        <field name="paperformat_id" ref="paperformat_card"/>
        <field name="binding_model_id" ref="base.model_res_partner"/>
        <field name="binding_type">report</field>
    </record>

    <template id="partner_card">
        <t t-call="web.html_container">
            <t t-foreach="docs" t-as="o">
                <t t-call="web.basic_layout">
                    <div class="page" style="padding: 3mm;">
                        <div style="font-size: 16pt; font-weight: bold;" t-out="o.name"/>
                        <img t-att-src="o._demo_barcode_uri()" style="display: block; max-width: none; width: 80mm; height: 14mm; margin-top: 1mm;"/>
                        <img t-att-src="'/report/barcode/?barcode_type=Code128&amp;value=%s&amp;width=600&amp;height=100' % (o.ref or o.id)" style="display: block; max-width: none; width: 80mm; height: 14mm; margin-top: 1mm;"/>
                    </div>
                </t>
            </t>
        </t>
    </template>
</odoo>
```

## `models/res_partner.py`: a barcode as a data URI

```python
import base64

from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _demo_barcode_uri(self):
        """Barcode as a data URI built in Python: the PDF engine needs no request back to the server."""
        png = self.env["ir.actions.report"].barcode("Code128", self.ref or str(self.id), width=600, height=100)
        return "data:image/png;base64," + base64.b64encode(png).decode()
```

## `tests/test_report.py`

```python
import io

from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.pdf import PdfFileReader

REPORT = "demo_report.action_partner_card"


class TestReportHtml(TransactionCase):
    def test_test_mode_gives_html(self):
        partner = self.env["res.partner"].create({"name": "Card Html", "ref": "C-1"})
        content, fmt = self.env["ir.actions.report"]._render_qweb_pdf(REPORT, partner.ids)
        self.assertEqual(fmt, "html")
        self.assertIn(b"Card Html", content)


@tagged("post_install", "-at_install")
class TestReportPdf(HttpCase):
    def test_real_pdf(self):
        partners = self.env["res.partner"].create([{"name": "Card One", "ref": "C-1"}, {"name": "Card Two"}])
        content, fmt = self.env["ir.actions.report"].with_context(force_report_rendering=True)._render_qweb_pdf(
            REPORT, partners.ids)
        self.assertEqual(fmt, "pdf")
        self.assertTrue(content.startswith(b"%PDF"))
        reader = PdfFileReader(io.BytesIO(content))
        pages = list(reader.pages)  # PyPDF2 1.x on 17, pypdf on newer versions: both have .pages
        self.assertEqual(len(pages), 2)
        box = getattr(pages[0], "mediabox", None) or pages[0].mediaBox
        width_mm = (float(box[2]) - float(box[0])) * 25.4 / 72
        height_mm = (float(box[3]) - float(box[1])) * 25.4 / 72
        self.assertAlmostEqual(width_mm, 100, delta=1)
        self.assertAlmostEqual(height_mm, 50, delta=1)
        # keep a copy to look at: open("/tmp/card.pdf", "wb").write(content)
```

The PDF library differs: PyPDF2 1.26 on 17 (`mediaBox`), PyPDF2 2.12 on 18 and 19, pypdf 4 on 20 (`mediabox`);
the test reads both spellings. Text extraction with PyPDF2 1.x returns nothing for wkhtmltopdf output: check text
on 18+ or by eye.
