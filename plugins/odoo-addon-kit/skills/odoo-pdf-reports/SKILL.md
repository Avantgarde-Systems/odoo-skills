---
name: odoo-pdf-reports
description: Build, fix and test QWeb PDF reports and labels on Odoo 17-20 - report actions, paper formats in millimetres, layouts, barcodes and QR codes, the wkhtmltopdf setup (report.url, workers) and Odoo 20's switchable PDF engines - and check the real PDF in tests (page count, page size, images). Use when the user adds or changes a printed report, label or document in an Odoo addon, gets a PDF without styles, with wrong margins or sizes, missing barcodes or images, a report that hangs in tests, or asks to test a report.
argument-hint: "[module path or report to build]"
---

# Odoo PDF reports (17-20)

A report is an `ir.actions.report` record, a QWeb template and a paper format. Odoo turns the template into HTML
and a PDF engine (wkhtmltopdf by default) prints that HTML, fetching CSS and images back from the Odoo server.
Most report bugs come from that second step, so always look at the real PDF, not only at the HTML.

## 1. Build the report

Copy the pattern in `references/report-example.md` (tested on 17, 18, 19 and 20):

- The module depends on `web` (the layouts `web.html_container`, `web.basic_layout`, `web.external_layout` live
  there). With only `base`, rendering fails: `External ID not found in the system: web.basic_layout`.
- `web.external_layout`: company header and footer, for documents. `web.basic_layout`: nothing around the body,
  for labels, cards and anything with exact sizes.
- Exact sizes: a `report.paperformat` with `format` custom, `page_width`/`page_height` in mm, margins 0,
  `header_spacing` 0, `dpi` 96 and `disable_shrinking` True gives a page of the stated size (100 x 50 mm came out
  100.2 x 50.1 mm on every version). The report body has Bootstrap's `container` class: its side padding moves
  content by a few mm; override it in the template when positions matter.
- Barcodes: `<img t-att-src="'/report/barcode/?barcode_type=Code128&amp;value=%s&amp;width=600&amp;height=100' % o.ref"/>`
  (the PDF engine fetches it from the server), or a data URI built in Python from
  `env["ir.actions.report"].barcode(type, value, width=600, height=100, quiet=False)` (no request back). The image
  keeps a quiet zone unless `quiet=False`, so the bars do not fill its width.
- `image_data_uri(...)` in templates takes base64 on 17-19 but raw bytes on 20. Build data URIs in Python
  (`"data:image/png;base64," + base64.b64encode(png).decode()`) to stay version-independent.

## 2. Make sure the PDF engine can reach Odoo

wkhtmltopdf loads `/web/assets/...` CSS and URL images from `report.url`, else from `web.base.url`. When that
address does not resolve from the Odoo machine (a public URL behind a proxy, a Docker setup), the PDF is still
produced, without styles and URL images, and the log shows only a WARNING:
`wkhtmltopdf: Exit with code 1 due to network error: HostNotFoundError`. Fix: system parameter
`report.url` = an address Odoo itself can reach, e.g. `http://127.0.0.1:8069` or `http://odoo:8069`. Tested on
19 and 20: the same report went from 1 image to 2 and from 5.4 KB to 7.5 KB.

If `dbfilter` uses `%d` or `%h`, a request to `127.0.0.1` matches no database (log: "dbfilter rejects it; logging
session out", then 404). Then let the public name resolve to Odoo itself (Docker: `extra_hosts:
["erp.example.com:127.0.0.1"]`) and set `report.url` = `http://erp.example.com:8069`.

With `workers = 1` Odoo refuses wkhtmltopdf ("You need to start Odoo with at least two workers to print a pdf
version of the reports"): the only worker would wait for itself. Use 0 (threaded) or 2 and more. Seen in a test
setup behind a proxy: with 1 worker the print request hung on 17 and returned 422 on 20.

## 3. Odoo 20: PDF engines are modules

20 moved wkhtmltopdf into `base_report_wkhtmltox` (auto-installed; it sets the system parameter
`report.pdf_engine_default` to `wkhtmltopdf`) and adds `base_report_paper_muncher` (Odoo's own engine, optional,
needs the `paper-muncher` binary 0.6 or newer). A report with `report_type` `qweb-pdf` uses the default engine;
`qweb-pdf-wkhtmltopdf` or `qweb-pdf-paper-muncher` pins one. Also on 20: no `report_file` field on
`ir.actions.report`, and system parameters are read with `get_str` instead of `get_param`.

## 4. Test the real PDF

In tests Odoo returns HTML from `_render_qweb_pdf` (format `"html"`) unless the context has
`force_report_rendering=True`. Real PDFs need an `HttpCase` (tagged `post_install`, `-at_install`): forcing the
PDF in a `TransactionCase` hung for more than 5 minutes on 18, 19 and 20 (it worked on 17 only). The test in
`references/report-example.md` checks the page count, the page size in mm and the images.

Look at the result yourself too:

```bash
python3 scripts/pdf_info.py report.pdf --text     # pages, size in mm, images and text per page
pdftoppm -r 100 -png report.pdf page              # poppler-utils: render pages to PNG and look at them
```

(`scripts/` is this skill's folder; `pdf_info.py` needs pypdf or PyPDF2, one of them is in every official Odoo image.)
