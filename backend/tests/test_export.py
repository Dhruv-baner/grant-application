import json
import re
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from pypdf import PdfReader

from app.export import export_filename

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


def intake(name="musterfeld"):
    return json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))


def create(client, name="musterfeld", **changes):
    data = intake(name)
    body = {"intake": {**data["intake"], **changes}, "confirm_low_eligibility": data["confirm_low_eligibility"]}
    r = client.post("/api/enquiries", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def get(client, eid, fmt, **params):
    return client.get(f"/api/enquiries/{eid}/export", params={"format": fmt, **params})


def docx_text(content: bytes) -> str:
    doc = Document(BytesIO(content))
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        parts += [c.text for row in t.rows for c in row.cells]
    for s in doc.sections:
        parts += [p.text for p in s.header.paragraphs] + [p.text for p in s.footer.paragraphs]
    return "\n".join(parts)


def pdf_pages(content: bytes) -> list[str]:
    return [re.sub(r"\s+", " ", p.extract_text()) for p in PdfReader(BytesIO(content)).pages]


# --- file names -----------------------------------------------------------------------------------

@pytest.mark.parametrize("company,version,fmt,review,expected", [
    ("Musterfeld Sensorik GmbH", 1, "docx", False, "BSFZ-draft_Musterfeld-Sensorik-GmbH_v1.docx"),
    ("Müller & Söhne GmbH", 3, "pdf", True, "BSFZ-draft_Mueller-Soehne-GmbH_v3_review-copy.pdf"),
    ("Straße 12 / \"Test\"", 2, "pdf", False, "BSFZ-draft_Strasse-12-Test_v2.pdf"),
    ("../../etc/passwd", 1, "docx", False, "BSFZ-draft_etc-passwd_v1.docx"),
    ("!!!", 1, "pdf", False, "BSFZ-draft_enquiry_v1.pdf"),
    ("株式会社", 1, "pdf", False, "BSFZ-draft_enquiry_v1.pdf"),
])
def test_file_names_are_plain_ascii_and_safe(company, version, fmt, review, expected):
    assert export_filename(company, version, fmt, review) == expected


def test_very_long_company_names_are_cut():
    assert len(export_filename("A" * 500, 1, "pdf")) < 90


# --- Word -----------------------------------------------------------------------------------------

def test_word_export_contains_the_draft_and_the_engines_numbers(client):
    eid = create(client)
    r = get(client, eid, "docx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert r.headers["content-disposition"] == 'attachment; filename="BSFZ-draft_Musterfeld-Sensorik-GmbH_v1.docx"'
    assert r.content[:2] == b"PK"
    text = docx_text(r.content)
    for expected in ("Battery-powered early-warning sensor for pump bearing damage", "Project summary",
                     "Statement of technical uncertainty", "Qualifying R&D activities",
                     "€335,000.00", "€117,250.00", "€35,000.00", "Credit at 35%",
                     "Nobody knows yet whether the early signal of damage"):
        assert expected in text, expected


def test_word_export_highlights_open_placeholders(client):
    doc = Document(BytesIO(get(client, create(client), "docx").content))
    marked = [r.text for p in doc.paragraphs for r in p.runs if r.font.highlight_color == WD_COLOR_INDEX.YELLOW]
    assert any(t.startswith("[Consultant to confirm: contractor name") for t in marked)


def test_word_uses_real_heading_styles_so_the_consultant_can_keep_editing(client):
    doc = Document(BytesIO(get(client, create(client), "docx").content))
    styles = {p.style.name for p in doc.paragraphs}
    assert {"Title", "Heading 1", "List Bullet"} <= styles
    assert doc.core_properties.title.startswith("Battery-powered")


def test_word_cost_table_has_a_row_per_year_plus_total(client):
    eid = create(client, "recycling_de")
    doc = Document(BytesIO(get(client, eid, "docx").content))
    rows = [[c.text for c in r.cells] for r in doc.tables[0].rows]
    assert [r[0] for r in rows] == ["Year", "2025", "2026", "Total"]
    assert rows[-1][-1] == "€160,475.00"


# --- PDF ------------------------------------------------------------------------------------------

def test_pdf_export_contains_the_draft_and_the_engines_numbers(client):
    eid = create(client)
    r = get(client, eid, "pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"
    assert r.headers["content-disposition"].endswith('_v1.pdf"')
    text = " ".join(pdf_pages(r.content))
    for expected in ("Battery-powered early-warning sensor", "€335,000.00", "€117,250.00", "Credit at 35%",
                     "[Consultant to confirm: contractor name"):
        assert expected in text, expected


def test_german_letters_and_the_euro_sign_survive(client):
    eid = create(client, "recycling_de")
    text = " ".join(pdf_pages(get(client, eid, "pdf").content))
    for expected in ("Verbundkunststoffe", "Prüfstand", "Fasern zu beschädigen", "ungewiss", "€160,475.00"):
        assert expected in text, expected
    word = docx_text(get(client, eid, "docx").content)
    assert "Prüfstand" in word and "beschädigen" in word


def test_multi_year_claim_lists_every_year(client):
    text = " ".join(pdf_pages(get(client, create(client, "recycling_de"), "pdf").content))
    for expected in ("2025", "2026", "€194,000.00", "€264,500.00", "€67,900.00", "€92,575.00"):
        assert expected in text


def test_a_long_draft_runs_over_several_pages_with_the_mark_on_every_page(client):
    eid = create(client)
    long = "\n\n".join(f"Paragraph {i}. " + "The test rig measures vibration under load. " * 30 for i in range(5))
    client.put(f"/api/enquiries/{eid}/draft", json={"sections": {
        "summary": {"text": long}, "uncertainty": {"text": long}, "activities": {"text": long}}})
    pages = pdf_pages(get(client, eid, "pdf").content)
    assert len(pages) >= 4
    assert all("DRAFT, not yet reviewed" in p for p in pages)
    assert all(f"Page {n}" in p for n, p in enumerate(pages, 1))
    assert "€117,250.00" in " ".join(pages)                   # the table still arrives after the long text


def test_awkward_company_names_do_not_break_either_format(client):
    eid = create(client, company_name='Müller & Söhne <Test> "Quote" GmbH', problem="A < B & C > D")
    pdf, word = get(client, eid, "pdf"), get(client, eid, "docx")
    assert pdf.status_code == word.status_code == 200
    assert 'filename="BSFZ-draft_Mueller-Soehne-Test-Quote-GmbH_v1.pdf"' in pdf.headers["content-disposition"]
    assert "Müller & Söhne <Test>" in " ".join(pdf_pages(pdf.content))
    assert "A < B & C > D" in docx_text(word.content)


def test_characters_that_are_illegal_in_files_are_dropped_not_fatal(client):
    eid = create(client)
    client.put(f"/api/enquiries/{eid}/draft", json={"sections": {"summary": {"text": "Before\x0b after\x00 end\x1f."}}})
    for fmt in ("docx", "pdf"):
        r = get(client, eid, fmt)
        assert r.status_code == 200
    assert "Before after end." in docx_text(get(client, eid, "docx").content)


# --- the DRAFT mark and the review copy ----------------------------------------------------------------

def test_unreviewed_drafts_are_marked_and_reviewed_ones_are_not(client):
    eid = create(client)
    assert "DRAFT, not yet reviewed" in docx_text(get(client, eid, "docx").content)
    assert "DRAFT, not yet reviewed" in pdf_pages(get(client, eid, "pdf").content)[0]
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    assert "DRAFT" not in docx_text(get(client, eid, "docx").content)
    assert "DRAFT" not in " ".join(pdf_pages(get(client, eid, "pdf").content))
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "sent"})
    assert "DRAFT" not in docx_text(get(client, eid, "docx").content)


def test_an_old_version_is_always_marked_as_draft(client):
    eid = create(client)
    client.put(f"/api/enquiries/{eid}/draft", json={"title": "Second title"})
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    assert "DRAFT" not in docx_text(get(client, eid, "docx").content)                       # latest, reviewed
    assert "DRAFT, not yet reviewed" in docx_text(get(client, eid, "docx", version=1).content)   # old version


def test_clean_export_has_no_internal_notes(client):
    eid = create(client, "website_redesign")
    for text in (docx_text(get(client, eid, "docx").content), " ".join(pdf_pages(get(client, eid, "pdf").content))):
        assert "Review notes" not in text and "Before you send" not in text and "Ask the client" not in text
        assert "R&D check" not in text and "Section ratings" not in text


def test_review_copy_has_ratings_checks_and_evidence_and_says_so_on_every_page(client):
    eid = create(client, "website_redesign")
    word = docx_text(get(client, eid, "docx", review_notes=True).content)
    pdf = pdf_pages(get(client, eid, "pdf", review_notes=True).content)
    for text in (word, " ".join(pdf)):
        for expected in ("Review notes (internal)", "Section ratings", "Weak", "Before you send", "Warning:", "redesign",
                         "Ask the client:", "Routine-work wording found"):
            assert expected in text, expected
    assert "REVIEW COPY" in word
    assert all("REVIEW COPY" in p for p in pdf)
    assert 'review-copy' in get(client, eid, "pdf", review_notes=True).headers["content-disposition"]


def test_review_copy_stays_marked_even_after_review(client):
    eid = create(client)
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    assert "REVIEW COPY" in docx_text(get(client, eid, "docx", review_notes=True).content)


def test_review_copy_quotes_each_sentence_once(client):
    text = " ".join(pdf_pages(get(client, create(client), "pdf", review_notes=True).content))
    assert text.count("Three signal-processing methods are being tested on a test rig.") == 2   # once in the draft, once as evidence


# --- versions, errors and the audit trail ------------------------------------------------------------------

def test_exporting_an_old_version_gives_that_versions_text(client):
    eid = create(client)
    client.put(f"/api/enquiries/{eid}/draft", json={"sections": {"summary": {"text": "Rewritten summary text."}}})
    new, old = docx_text(get(client, eid, "docx").content), get(client, eid, "docx", version=1)
    assert "Rewritten summary text." in new
    assert "Rewritten summary text." not in docx_text(old.content)
    assert old.headers["content-disposition"].endswith('_v1.docx"')
    assert get(client, eid, "docx").headers["content-disposition"].endswith('_v2.docx"')


def test_exports_match_the_numbers_on_screen(client):
    eid = create(client, "recycling_de")
    detail = client.get(f"/api/enquiries/{eid}").json()["draft"]["costs"]
    text = " ".join(pdf_pages(get(client, eid, "pdf").content))
    for line in detail["lines"]:
        for key in ("personnel", "eligible", "credit"):
            assert f"€{float(line[key]):,.2f}" in text
    assert f"€{float(detail['total_credit']):,.2f}" in text


@pytest.mark.parametrize("url,status", [
    ("/api/enquiries/999/export?format=pdf", 404),
    ("/api/enquiries/1/export?format=pdf&version=9", 404),
    ("/api/enquiries/1/export?format=rtf", 422),
    ("/api/enquiries/1/export", 422),
    ("/api/enquiries/1/export?format=pdf&version=0", 422),
    ("/api/enquiries/1/export?format=pdf&review_notes=maybe", 422),
    ("/api/enquiries/abc/export?format=pdf", 422),
])
def test_bad_requests_get_clear_errors(client, url, status):
    create(client)
    assert client.get(url).status_code == status


def test_every_export_is_written_to_the_audit_trail(client):
    eid = create(client)
    get(client, eid, "docx")
    get(client, eid, "pdf", review_notes=True)
    trail = client.get(f"/api/enquiries/{eid}/audit").json()
    exports = [a for a in trail if a["action"] == "exported"]
    assert [a["detail"] for a in exports] == [
        {"format": "docx", "version": 1, "review_notes": False}, {"format": "pdf", "version": 1, "review_notes": True}]


def test_failed_exports_are_not_logged_and_say_what_to_do(client, monkeypatch):
    import app.api.export as api_export

    def boom(_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(api_export, "build_pdf", boom)
    eid = create(client)
    r = get(client, eid, "pdf")
    assert r.status_code == 500 and "copy the text from the screen" in r.json()["detail"]
    assert not [a for a in client.get(f"/api/enquiries/{eid}/audit").json() if a["action"] == "exported"]


def test_sent_enquiries_can_still_be_downloaded(client):
    eid = create(client)
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "sent"})
    assert get(client, eid, "pdf").status_code == 200


def test_the_download_is_never_cached(client):
    assert get(client, create(client), "pdf").headers["cache-control"] == "no-store"


def body_only(page: str) -> str:
    """A page's text without the mark at the top and the footer, so an empty page cannot hide behind them."""
    page = re.sub(r"Musterfeld Sensorik GmbH, Enquiry \d+, version \d+, \d{2} \w{3} \d{4}\s*(Page|Seite) \d+", "", page)
    return page.replace("REVIEW COPY with internal notes. Not for the client.", "").replace("DRAFT, not yet reviewed", "").strip()


def _word_to_pdf_pages(content: bytes) -> list[str]:
    """Renders the Word file with LibreOffice when it is installed, and returns each page's text."""
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "f.docx").write_bytes(content)
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(Path(tmp) / "f.docx")],
                       check=True, capture_output=True, timeout=120)
        return [re.sub(r"\s+", " ", p.extract_text()) for p in PdfReader(str(Path(tmp) / "f.pdf")).pages]


def test_no_page_of_a_word_file_is_blank(client):
    eid = create(client)
    for notes in (False, True):
        for page in _word_to_pdf_pages(get(client, eid, "docx", review_notes=notes).content):
            assert len(body_only(page)) > 40, f"blank page: {page[:100]!r}"


def test_no_page_of_a_pdf_file_is_blank(client):
    eid = create(client)
    for notes in (False, True):
        for page in pdf_pages(get(client, eid, "pdf", review_notes=notes).content):
            assert len(body_only(page)) > 40, f"blank page: {page[:100]!r}"
