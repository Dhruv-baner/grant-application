"""Turns an uploaded file into plain text. No AI here: a file is parsed, never obeyed.

Supported: .txt .md .csv .eml .pdf (with a text layer) .docx. A scanned PDF has no text layer and is refused, because there is no OCR."""
import re
import zipfile
from email import message_from_bytes, policy
from io import BytesIO
from pathlib import PurePath

MAX_BYTES = 4_000_000          # Vercel rejects larger request bodies (about 4.5 MB) before the app sees them
MAX_CHARS = 30_000
MAX_PDF_PAGES = 40
MAX_UNZIPPED = 25_000_000      # a .docx is a zip file: refuse one that would unpack into something huge
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class DocumentError(ValueError):
    """Something a person can fix. The message is safe to show."""


def _tidy(text: str) -> str:
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _plain(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _eml(data: bytes) -> str:
    msg = message_from_bytes(data, policy=policy.default)
    head = "\n".join(f"{h}: {msg[h]}" for h in ("From", "To", "Subject", "Date") if msg[h])
    body = msg.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body and body.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", text))
    return f"{head}\n\n{text}"


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("This PDF is password protected. Save an unprotected copy and try again.")
        pages = [(p.extract_text() or "") for p in reader.pages[:MAX_PDF_PAGES]]
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError, NotImplementedError):
        raise DocumentError("This PDF could not be read. It may be damaged. Try saving it again, or paste the text instead.")
    text = "\n\n".join(pages)
    if len(re.sub(r"\s", "", text)) < 20:
        raise DocumentError("This PDF has no text in it, so it is probably a scan. Paste the text instead, or use a text version.")
    return text


def _docx(data: bytes) -> str:
    from docx import Document

    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise DocumentError("This Word file unpacks to an unusually large size, so it was refused.")
        doc = Document(BytesIO(data))
    except DocumentError:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        raise DocumentError("This Word file could not be read. Is it a real .docx? Older .doc files are not supported.")
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        parts += [" | ".join(c.text for c in row.cells) for row in table.rows]
    return "\n".join(parts)


KINDS = {".txt": "text", ".md": "text", ".csv": "text", ".eml": "email", ".pdf": "pdf", ".docx": "word"}


def extract_text(filename: str, data: bytes) -> tuple[str, str, bool]:
    """Returns (text, kind, was_cut_short)."""
    name = PurePath(filename or "").name
    ext = PurePath(name).suffix.lower()
    if ext not in KINDS:
        raise DocumentError("That file type is not supported. Use .pdf, .docx, .txt, .md or .eml, or paste the text.")
    if not data:
        raise DocumentError("That file is empty.")
    if len(data) > MAX_BYTES:
        raise DocumentError(f"That file is larger than {MAX_BYTES // 1_000_000} MB. Paste the relevant text instead.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise DocumentError("That file says it is a PDF but does not look like one.")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise DocumentError("That file says it is a Word document but does not look like one.")
    text = {".pdf": _pdf, ".docx": _docx, ".eml": _eml}.get(ext, _plain)(data)
    text = _tidy(text)
    if len(text) < 10:
        raise DocumentError("There is no readable text in that file.")
    return text[:MAX_CHARS], KINDS[ext], len(text) > MAX_CHARS


def clean_pasted(text: str) -> tuple[str, bool]:
    text = _tidy(text or "")
    if len(text) < 10:
        raise DocumentError("Paste the client's email or notes first. There is not enough text to read.")
    return text[:MAX_CHARS], len(text) > MAX_CHARS
