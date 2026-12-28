#!/usr/bin/env python3
"""Describe a PDF made by Odoo: page count, page size in mm, images and text per page.

Usage: python3 pdf_info.py report.pdf [--text]

Needs pypdf or PyPDF2 (both ship in the official Odoo images: run it inside the Odoo container if the host
has neither). Use it to check a report's paper format and that every page has its content.
"""
import sys


OLD_PYPDF2 = False


def open_reader(path):
    global OLD_PYPDF2
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # PyPDF2 >= 2
        except ImportError:
            try:
                from PyPDF2 import PdfFileReader as PdfReader  # PyPDF2 1.x (Odoo 17 image)
                OLD_PYPDF2 = True
            except ImportError:
                return None
    return PdfReader(path)


def box_mm(page):
    box = getattr(page, "mediabox", None) or page.mediaBox
    left, bottom, right, top = (float(v) for v in (box[0], box[1], box[2], box[3]))
    return (right - left) * 25.4 / 72, (top - bottom) * 25.4 / 72


def page_text(page):
    extract = getattr(page, "extract_text", None) or page.extractText
    try:
        return extract() or ""
    except Exception as exc:  # broken fonts must not stop the report
        return f"<text not readable: {exc}>"


def image_count(page):
    try:
        resources = page["/Resources"]
        xobjects = resources.get("/XObject") if resources else None
        if not xobjects:
            return 0
        xobjects = xobjects.get_object() if hasattr(xobjects, "get_object") else xobjects.getObject()
        count = 0
        for ref in xobjects.values():
            obj = ref.get_object() if hasattr(ref, "get_object") else ref.getObject()
            if obj.get("/Subtype") == "/Image":
                count += 1
        return count
    except Exception:
        return -1


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    path, show_text = argv[0], "--text" in argv
    with open(path, "rb") as handle:
        if not handle.read(5).startswith(b"%PDF"):
            print(f"{path}: not a PDF (an HTML report rendered in test mode starts with '<')")
            return 1
    reader = open_reader(path)
    if reader is None:
        print("needs pypdf or PyPDF2: pip install pypdf, or run this script inside the Odoo container")
        return 2
    pages = list(reader.pages)
    sizes = [box_mm(p) for p in pages]
    print(f"{path}: {len(pages)} page(s)")
    for number, (page, (width, height)) in enumerate(zip(pages, sizes), 1):
        text = page_text(page)
        words = len(text.split())
        print(f"  page {number}: {width:.1f} x {height:.1f} mm, images {image_count(page)}, words {words}")
        if show_text:
            for line in text.splitlines():
                if line.strip():
                    print(f"    | {line}")
    if OLD_PYPDF2:
        print("  note: PyPDF2 1.x reads no text from wkhtmltopdf fonts: 0 words does not mean an empty page")
    if len({(round(w), round(h)) for w, h in sizes}) > 1:
        print("  note: pages have different sizes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
