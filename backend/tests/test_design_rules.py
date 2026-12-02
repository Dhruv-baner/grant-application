"""The look is a rule set, so it is checked like one. These fail if a tell of generated design sneaks back into any text
a person reads on screen or in a downloaded file."""
import pathlib
import re

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
FILES = [p for p in APP.rglob("*") if p.suffix in {".py", ".yaml"}]


def test_no_dashes_or_middle_dots_anywhere_in_the_backend():
    bad = {"\u2014": "em dash", "\u2013": "en dash", "\u00b7": "middle dot"}
    hits = [(p.name, n, name) for p in FILES for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            for ch, name in bad.items() if ch in line]
    assert hits == []


def test_no_italics_in_either_download():
    for p in (APP / "export").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert "italic=True" not in text and "run.italic" not in text and "Italic" not in text, p.name


def test_the_downloads_use_one_typeface_and_the_web_palette():
    pdf = (APP / "export" / "pdf_builder.py").read_text(encoding="utf-8")
    registered = re.findall(r'\("(Sans[^"]*)", "(DejaVu[^"]*\.ttf)"\)', pdf)
    assert registered == [("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf")]      # what the code uses, not what lies around
    assert "Serif" not in pdf
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        assert (APP / "export" / "fonts" / name).exists()
    colours = set(re.findall(r"#[0-9A-Fa-f]{6}", pdf))
    assert colours <= {"#1B1F24", "#5B6570", "#8A5A00", "#A32A1F", "#DCE0E5", "#FBF0CF"}, colours
