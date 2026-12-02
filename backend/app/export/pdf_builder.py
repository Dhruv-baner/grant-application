"""PDF export (ReportLab). Pure Python and installs with pip alone, unlike HTML-to-PDF tools that need system libraries.
Fonts are bundled so German letters and the euro sign always print."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .common import ExportContext, clean, paragraphs, segments

FONTS = Path(__file__).with_name("fonts")
INK, STEEL, FLAG, FAIL, RULE = (colors.HexColor(c) for c in ("#1B1F24", "#5B6570", "#8A5A00", "#A32A1F", "#DCE0E5"))
_registered = False


def _register() -> None:
    global _registered
    if _registered:
        return
    for name, file in (("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold")
    _registered = True


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(textColor=INK, fontName="Sans")
    return {
        "title": ParagraphStyle("title", fontName="Sans-Bold", fontSize=17, leading=22, textColor=INK, spaceAfter=3),
        "sub": ParagraphStyle("sub", fontName="Sans", fontSize=8.5, leading=11, textColor=STEEL, spaceAfter=6),
        "h1": ParagraphStyle("h1", fontName="Sans-Bold", fontSize=12, leading=15, textColor=INK, spaceBefore=16, spaceAfter=6, keepWithNext=1),
        "h2": ParagraphStyle("h2", fontName="Sans-Bold", fontSize=10, leading=13, textColor=INK, spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "label": ParagraphStyle("label", fontName="Sans-Bold", fontSize=7.5, leading=10, textColor=STEEL, spaceBefore=6, keepWithNext=1),
        "body": ParagraphStyle("body", fontSize=9.5, leading=14.5, spaceAfter=5, **base),
        "small": ParagraphStyle("small", fontName="Sans", fontSize=8.5, leading=12, textColor=STEEL, spaceAfter=4),
        "warn": ParagraphStyle("warn", fontName="Sans-Bold", fontSize=9, leading=13, textColor=FAIL, spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName="Sans", fontSize=8, leading=10, textColor=INK),
        "cellr": ParagraphStyle("cellr", fontName="Sans", fontSize=8, leading=10, textColor=INK, alignment=TA_RIGHT),
        "head": ParagraphStyle("head", fontName="Sans-Bold", fontSize=7.5, leading=9.5, textColor=INK),
        "headr": ParagraphStyle("headr", fontName="Sans-Bold", fontSize=7.5, leading=9.5, textColor=INK, alignment=TA_RIGHT),
    }


def _markup(text: str) -> str:
    """Escapes the text for ReportLab and highlights open placeholders."""
    out = []
    for piece, is_ph in segments(clean(text)):
        safe = escape(piece).replace("\n", "<br/>")
        out.append(f'<font color="#1B1F24" backColor="#FBF0CF">{safe}</font>' if is_ph else safe)
    return "".join(out)


def _bullets(items: list[str], style: ParagraphStyle) -> ListFlowable:
    return ListFlowable([ListItem(Paragraph(_markup(i), style), leftIndent=14) for i in items],
                        bulletType="bullet", start="•", leftIndent=14, bulletFontName="Sans", bulletFontSize=9)


def _body(story: list, st: dict, text: str) -> None:
    for label, body in paragraphs(text):
        if label:
            story.append(Paragraph(escape(label), st["label"]))
        story.append(Paragraph(_markup(body), st["body"]))


def _cost_table(st: dict, costs, ctx: ExportContext) -> Table:
    m = ctx.money
    head = [ctx.t(k) for k in ("year", "personnel", "contractors", "counted", "depreciation", "eligible")] + [ctx.t("credit", rate=ctx.rate_text(costs.rate))]
    rows = [[Paragraph(h, st["head"] if i == 0 else st["headr"]) for i, h in enumerate(head)]]
    for l in costs.lines:
        year = f"{l.year}" + (f" ({ctx.t('capped')})" if l.cap_applied else "")
        vals = [year, m(l.personnel), m(l.contractors), m(l.contractors_eligible), m(l.depreciation), m(l.eligible), m(l.credit)]
        rows.append([Paragraph(v, st["cell"] if i == 0 else st["cellr"]) for i, v in enumerate(vals)])
    bold_r = ParagraphStyle("b", parent=st["cellr"], fontName="Sans-Bold")
    rows.append([Paragraph(ctx.t("total"), ParagraphStyle("t", parent=st["cell"], fontName="Sans-Bold"))] + [""] * 4 +
                [Paragraph(m(costs.total_eligible), bold_r), Paragraph(m(costs.total_credit), bold_r)])
    t = Table(rows, colWidths=[22 * mm, 24 * mm, 24 * mm, 24 * mm, 24 * mm, 26 * mm, 26 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, RULE), ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _review(story: list, st: dict, ctx: ExportContext) -> None:
    rv = ctx.review()
    story.append(PageBreak())
    story.append(Paragraph("Review notes (internal)", st["h1"]))
    story.append(Paragraph("These notes are for the consultant. Remove this part before anything goes to the client.", st["small"]))

    story.append(Paragraph("Section ratings", st["h2"]))
    rows = [[Paragraph(h, st["head"]) for h in ("Section", "Rating", "Why")]]
    rows += [[Paragraph(_markup(a), st["cell"]), Paragraph(_markup(b), st["cell"]), Paragraph(_markup(c), st["cell"])] for a, b, c in rv["ratings"]]
    t = Table(rows, colWidths=[44 * mm, 24 * mm, 102 * mm], repeatRows=1)
    t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(t)

    story.append(Paragraph("Before you send", st["h2"]))
    for w in rv["warnings"]:
        story.append(Paragraph("Warning: " + escape(clean(w)), st["warn"]))
    for c in rv["checks"]:
        story.append(Paragraph('<font name="Sans">☐</font>  ' + _markup(c), st["body"]))
    if rv["info"]:
        story.append(Paragraph("Good to know", st["h2"]))
        story.append(_bullets(rv["info"], st["small"]))

    story.append(Paragraph("R&amp;D check", st["h2"]))
    story.append(Paragraph(_markup(rv["headline"]), st["body"]))
    if rv["gate"]:
        story.append(Paragraph(escape(clean(rv["gate"])), st["warn"]))
    for label, status, evidence, question in rv["criteria"]:
        story.append(Paragraph(f"<b>{escape(label)}: {status}</b>", st["body"]))
        if evidence:
            story.append(_bullets(evidence, st["small"]))
        if question:
            story.append(Paragraph("Ask the client: " + _markup(question), st["small"]))
    if rv["routine"]:
        story.append(Paragraph("Routine-work wording found", st["warn"]))
        story.append(_bullets(rv["routine"], st["small"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(_markup(rv["caveat"]), st["small"]))


def build_pdf(ctx: ExportContext) -> bytes:
    _register()
    st, d = _styles(), ctx.draft
    story: list = [Paragraph(_markup(d.title), st["title"]), Paragraph(escape(ctx.subtitle), st["sub"])]

    for s in d.sections:
        story.append(Paragraph(escape(clean(s.heading)), st["h1"]))
        _body(story, st, s.text)
        if s.bullets:
            story.append(_bullets(s.bullets, st["body"]))

    # the whole cost section (heading, text, table, note) stays on one page, whatever the language or length
    block: list = [Paragraph(escape(clean(d.costs.heading)), st["h1"])]
    _body(block, st, d.costs.text)
    block += [Spacer(1, 4), _cost_table(st, d.costs, ctx), Spacer(1, 4), Paragraph(ctx.t("note"), st["small"])]
    story.append(KeepTogether(block))

    if ctx.include_review:
        _review(story, st, ctx)

    def decorate(canvas, doc):
        w, h = A4
        canvas.saveState()
        if ctx.mark:
            canvas.setFillColor(FAIL)
            canvas.setFont("Sans-Bold", 8.5)
            canvas.drawCentredString(w / 2, h - 12 * mm, ctx.mark)
        canvas.setFillColor(STEEL)
        canvas.setFont("Sans", 7.5)
        canvas.drawString(20 * mm, 11 * mm, ctx.footer)
        canvas.drawRightString(w - 20 * mm, 11 * mm, f"{ctx.t('page')} {doc.page}")
        canvas.restoreState()

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
                      title=clean(d.title), author="Grant application assistant", subject="BSFZ application draft"
                      ).build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
