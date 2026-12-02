"""Word export (python-docx). Real Word styles, so the consultant can keep editing the file."""
from io import BytesIO

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .common import ExportContext, clean, paragraphs, segments

INK, STEEL, FLAG, FAIL = RGBColor(0x1B, 0x1F, 0x24), RGBColor(0x5B, 0x65, 0x70), RGBColor(0x8A, 0x5A, 0x00), RGBColor(0xA3, 0x2A, 0x1F)


def _field(paragraph, code: str) -> None:
    """A Word field such as the page number. Each part gets its own styled run, in this order:
    begin, code, separate, shown text, end."""
    def part(child):
        run = paragraph.add_run()
        run._r.append(child)
        run.font.size, run.font.color.rgb = Pt(8), STEEL
    def fld(kind):
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        return el
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {code} "
    shown = OxmlElement("w:t")
    shown.text = "1"
    for child in (fld("begin"), instr, fld("separate"), shown, fld("end")):
        part(child)


def _shade(cell, fill: str) -> None:
    pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def _repeat_header(row) -> None:
    pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    pr.append(el)


def _style(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size, normal.font.color.rgb = "Calibri", Pt(11), INK
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after, normal.paragraph_format.line_spacing = Pt(6), 1.2
    for name, size, before in (("Title", 22, 0), ("Heading 1", 14, 18), ("Heading 2", 12, 12)):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold, s.font.color.rgb = "Calibri", Pt(size), True, INK
        s.element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        s.element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(before), Pt(6)
        s.paragraph_format.keep_with_next = True
    ppr = doc.styles["Title"].element.get_or_add_pPr()
    for border in ppr.findall(qn("w:pBdr")):
        ppr.remove(border)


def _rich(paragraph, text: str, size: float | None = None) -> None:
    """Adds text to a paragraph with open placeholders highlighted. Single line breaks are kept."""
    for piece, is_ph in segments(clean(text)):
        lines = piece.split("\n")
        for i, line in enumerate(lines):
            run = paragraph.add_run(line)
            if size:
                run.font.size = Pt(size)
            if is_ph:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
            if i < len(lines) - 1:
                run.add_break()


def _body(doc: Document, text: str) -> None:
    for label, body in paragraphs(text):
        if label:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(label)
            r.bold, r.font.size, r.font.color.rgb = True, Pt(9), STEEL
        _rich(doc.add_paragraph(), body)


def _table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float], right_from: int = 99,
           bold_last: bool = False, size: float = 9) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style, table.alignment, table.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for i, h in enumerate(headers):
        c = table.rows[0].cells[i]
        c.width = Cm(widths[i])
        c.paragraphs[0].paragraph_format.space_after = Pt(2)
        r = c.paragraphs[0].add_run(h)
        r.bold, r.font.size = True, Pt(size)
        if i >= right_from:
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        c.paragraphs[0].paragraph_format.keep_with_next = True
    _repeat_header(table.rows[0])
    keep_together = len(rows) <= 8
    for n, row in enumerate(rows):
        new_row = table.add_row()
        cant = OxmlElement("w:cantSplit")
        cant.set(qn("w:val"), "true")
        new_row._tr.get_or_add_trPr().append(cant)
        cells = new_row.cells
        for i, value in enumerate(row):
            cells[i].width = Cm(widths[i])
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            _rich(p, value, size=size)
            if i >= right_from:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if bold_last and n == len(rows) - 1:
                for r in p.runs:
                    r.bold = True
            if keep_together and n < len(rows) - 1:
                p.paragraph_format.keep_with_next = True


def _review(doc: Document, ctx: ExportContext) -> None:
    rv = ctx.review()
    heading = doc.add_heading("Review notes (internal)", level=1)
    heading.paragraph_format.page_break_before = True          # a separate break paragraph can leave a blank page behind
    p = doc.add_paragraph()
    _rich(p, "These notes are for the consultant. Remove this part before anything goes to the client.")

    doc.add_heading("Section ratings", level=2)
    _table(doc, ["Section", "Rating", "Why"], [[h, r, why] for h, r, why in rv["ratings"]], [4.6, 2.6, 9.4], size=9)

    doc.add_heading("Before you send", level=2)
    for w in rv["warnings"]:
        r = doc.add_paragraph().add_run("Warning: " + clean(w))
        r.bold, r.font.color.rgb = True, FAIL
    for c in rv["checks"]:
        _rich(doc.add_paragraph(), "☐  " + c)
    if rv["info"]:
        doc.add_heading("Good to know", level=2)
        for i in rv["info"]:
            _rich(doc.add_paragraph(style="List Bullet"), i)

    doc.add_heading("R&D check", level=2)
    _rich(doc.add_paragraph(), rv["headline"])
    if rv["gate"]:
        r = doc.add_paragraph().add_run(clean(rv["gate"]))
        r.bold, r.font.color.rgb = True, FLAG
    for label, status, evidence, question in rv["criteria"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after, p.paragraph_format.keep_with_next = Pt(2), True
        r = p.add_run(f"{label}: {status}")
        r.bold = True
        for e in evidence:
            _rich(doc.add_paragraph(style="List Bullet"), e, size=10)
        if question:
            _rich(doc.add_paragraph(), "Ask the client: " + question, size=10)
    if rv["routine"]:
        p = doc.add_paragraph()
        r = p.add_run("Routine-work wording found")
        r.bold, r.font.color.rgb = True, FAIL
        for line in rv["routine"]:
            _rich(doc.add_paragraph(style="List Bullet"), line, size=10)
    _rich(doc.add_paragraph(), rv["caveat"], size=9)


def build_docx(ctx: ExportContext) -> bytes:
    doc = Document()
    _style(doc)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.4), Cm(2.0)

    if ctx.mark:
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = hp.add_run(ctx.mark)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9), FAIL
    fp = sec.footer.paragraphs[0]
    r = fp.add_run(ctx.footer + f"    {ctx.t('page')} ")
    r.font.size, r.font.color.rgb = Pt(8), STEEL
    _field(fp, "PAGE")

    d = ctx.draft
    title = doc.add_paragraph(style="Title")
    _rich(title, d.title)
    sub = doc.add_paragraph()
    r = sub.add_run(ctx.subtitle)
    r.font.size, r.font.color.rgb = Pt(10), STEEL

    for s in d.sections:
        doc.add_heading(clean(s.heading), level=1)
        _body(doc, s.text)
        for b in s.bullets:
            _rich(doc.add_paragraph(style="List Bullet"), b)

    c = d.costs
    doc.add_heading(clean(c.heading), level=1)
    _body(doc, c.text)
    m = ctx.money
    rows = [[str(l.year) + (f" ({ctx.t('capped')})" if l.cap_applied else ""), m(l.personnel), m(l.contractors),
             m(l.contractors_eligible), m(l.depreciation), m(l.eligible), m(l.credit)] for l in c.lines]
    rows.append([ctx.t("total"), "", "", "", "", m(c.total_eligible), m(c.total_credit)])
    _table(doc, [ctx.t(k) for k in ("year", "personnel", "contractors", "counted", "depreciation", "eligible")]
           + [ctx.t("credit", rate=ctx.rate_text(c.rate))],
           rows, [1.9, 2.4, 2.4, 2.4, 2.4, 2.5, 2.6], right_from=1, bold_last=True, size=8.5)
    note = doc.add_paragraph()
    _rich(note, ctx.t("note"), size=9)

    if ctx.include_review:
        _review(doc, ctx)

    props = doc.core_properties
    props.title, props.author, props.subject = clean(d.title), "Grant application assistant", "BSFZ application draft"
    props.comments = f"Enquiry {ctx.enquiry_id}, version {ctx.version}"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
